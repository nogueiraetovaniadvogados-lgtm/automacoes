# -*- coding: utf-8 -*-
"""Integracao com o SYNC (publicacoes, intimacoes e autos digitais). Bearer token.

Liga sozinho quando SYNC_API_TOKEN esta no ambiente ou no config/.env. Base em SYNC_API_BASE
(padrao https://api.sync.atendedireito.app/v1). Uso fora do FastAPI: robos, CLI e conferencias.
O router SISTEMA/backend/app/routers/controladoria.py continua sendo a porta da tela.

LEITURA:
    autos(numero, pagina=1, itens=300)      GET /processos/{n}/autos  -> {capa, total, autos:[...]}
                                            404 "nao sincronizado" -> None
    documentos_com_texto(numero)            itens de autos com tem_markdown (o teor ja baixado)
    documento_texto(doc_id)                 GET /documentos/{id}/markdown -> str (sem o cabecalho)
    documento_arquivo(doc_id)               GET /documentos/{id}/arquivo  -> {url, mime, nome, ...}
    intimacoes(status='todas')              GET /intimacoes (pagina tudo)
    intimacao(intimacao_id)                 GET /intimacoes/{id}  (teor completo do DJEN)
    intimacoes_do_processo(numero)          filtro local por numero (o SYNC guarda ~1 mes)

ACAO QUE CUSTA PLANO:
    sincronizar(numero)                     POST /processos/{n}/sincronizar
  Coloca o processo na fila e passa a monitora-lo: ele CONTA no plano do escritorio (a resposta
  traz `cobranca`). Chame so para processo do escritorio que ainda nao esta no SYNC.

Documento com conteudo_status "indisponivel_origem" (ex.: TST, que exige certificado) nao tem
teor nem arquivo: so o PJe com certificado resolve.
"""
import os
import re
import sys
import time

TIMEOUT = 60


class SyncErro(Exception):
    def __init__(self, status, corpo, caminho):
        self.status, self.corpo = status, corpo
        super().__init__('SYNC %s -> HTTP %s: %s' % (caminho, status, str(corpo)[:300]))


def _token():
    return (os.getenv('SYNC_API_TOKEN') or '').strip()


def ativo():
    return bool(_token())


def _base():
    return (os.getenv('SYNC_API_BASE') or 'https://api.sync.atendedireito.app/v1').rstrip('/')


def _so_digitos(txt):
    return re.sub(r'\D', '', str(txt or ''))


def requisitar(metodo, caminho, params=None, tentativas=3, data=None, files=None, timeout=TIMEOUT):
    import requests
    h = {'Authorization': 'Bearer %s' % _token(), 'Accept': 'application/json'}
    for i in range(tentativas):
        r = requests.request(metodo, _base() + caminho, headers=h, params=params or {}, data=data, files=files,
                             timeout=timeout)
        if r.status_code == 429 and i < tentativas - 1:
            time.sleep(int(r.headers.get('Retry-After') or 0) or 10 * (i + 1))
            continue
        if r.status_code >= 400:
            raise SyncErro(r.status_code, r.text, caminho)
        try:
            return r.json()
        except ValueError:
            return {'markdown': r.text}
    raise SyncErro(429, 'limite de requisicoes', caminho)


# ============================================================
# LEITURA
# ============================================================

def autos(numero, pagina=1, itens=300):
    """Linha do tempo do processo. None se o processo ainda nao foi sincronizado."""
    if not ativo():
        return None
    try:
        return requisitar('GET', '/processos/%s/autos' % numero, {'pagina': pagina, 'itens': itens})
    except SyncErro as e:
        if e.status == 404:
            return None
        raise


def documentos_com_texto(numero):
    a = autos(numero) or {}
    return [x for x in a.get('autos') or [] if x.get('tipo') == 'documento' and x.get('tem_markdown')]


def documento_texto(doc_id):
    """Teor do documento em texto. '' quando o SYNC nao o tem."""
    if not ativo():
        return ''
    md = requisitar('GET', '/documentos/%s/markdown' % doc_id).get('markdown') or ''
    if md.startswith('---'):  # cabecalho YAML (processo, tribunal, tipo_documento...)
        partes = md.split('---', 2)
        md = partes[2] if len(partes) == 3 else md
    return md.strip()


def documento_arquivo(doc_id):
    """{url, mime, nome, expira_em_segundos}: URL assinada (~1h) do original no tribunal."""
    return requisitar('GET', '/documentos/%s/arquivo' % doc_id) if ativo() else {}


def intimacoes(status='todas', max_paginas=50):
    if not ativo():
        return []
    todas = []
    for pag in range(1, max_paginas + 1):
        d = requisitar('GET', '/intimacoes', {'status': status, 'pagina': pag, 'itens': 200}) or {}
        lote = d.get('intimacoes') or []
        todas += lote
        if not lote or len(todas) >= (d.get('total') or 0):
            break
    return todas


def intimacao(intimacao_id):
    return requisitar('GET', '/intimacoes/%d' % int(intimacao_id)) if ativo() else {}


def intimacoes_do_processo(numero, status='todas'):
    """[(data, texto)] das intimacoes que o SYNC ainda guarda; texto completo mesmo se cortado."""
    alvo = _so_digitos(numero)
    out = []
    for it in intimacoes(status):
        if _so_digitos(it.get('processo')) != alvo:
            continue
        txt = it.get('texto') or ''
        if txt.rstrip().endswith(('…', '...')):
            txt = intimacao(it['id']).get('texto') or txt
        out.append((str(it.get('data') or '')[:10], txt))
    return out


# ============================================================
# ACAO QUE CUSTA PLANO
# ============================================================

def sincronizar(numero):
    """Poe o processo na fila do SYNC e liga o monitoramento (conta no plano)."""
    if not ativo():
        raise SyncErro(0, 'SYNC_API_TOKEN nao definido', '/processos/%s/sincronizar' % numero)
    return requisitar('POST', '/processos/%s/sincronizar' % numero)


def ressincronizar(numero):
    """Releitura completa na fonte (processo ja monitorado: nao conta de novo no plano)."""
    return requisitar('POST', '/processos/%s/ressincronizar' % numero)


# ============================================================
# SEGREDO DE JUSTICA
#   Os autos em segredo so abrem quando o tribunal entrega o processo pelo ACESSO DO ADVOGADO
#   (credencial no cofre do SYNC). PJe entra pelo jus.br (A1 + 2FA pdpj, ja cadastrado);
#   eproc (TJRJ, TJRS...) exige o 2FA do proprio eproc daquele tribunal, escopo "eproc-tjxx".
#   Projudi, STJ e eproc nativo TRF2/TRF6 pedem tambem usuario e senha.
# ============================================================

def lacunas_credencial():
    return requisitar('GET', '/documentos/lacunas-credencial')


def credenciais():
    return (requisitar('GET', '/credenciais') or {}).get('credenciais') or []


def processos_em_segredo(tribunal=None):
    """[{numero, tribunal, segredo_sem_acesso}] da carteira; segredo_sem_acesso None = autos abertos."""
    out, pag = [], 1
    while True:
        params = {'pagina': pag, 'itens': 200}
        if tribunal:
            params['tribunal'] = tribunal
        lote = (requisitar('GET', '/processos', params) or {}).get('processos') or []
        out += [{'numero': p['numero'], 'tribunal': p.get('tribunal'), 'segredo_sem_acesso': p.get('segredo_sem_acesso')}
                for p in lote if p.get('segredo_justica')]
        if len(lote) < 200:
            return out
        pag += 1


def cadastrar_2fa(credencial_id, escopo, seed='', qr_png=None, usuario='', senha=''):
    """Cadastra o 2FA de um tribunal na credencial (seed base32 ou print do QR). Cifrado no cofre do SYNC."""
    data = {'escopo': escopo, 'totp_seed': seed or '', 'login_usuario': usuario or '', 'login_senha': senha or ''}
    files = None
    if qr_png:
        files = {'totp_qr': (os.path.basename(qr_png), open(qr_png, 'rb'), 'image/png')}
    try:
        return requisitar('POST', '/credenciais/%d/totp' % int(credencial_id), data=data, files=files, tentativas=1)
    finally:
        if files:
            files['totp_qr'][1].close()


def testar_2fa(credencial_id, escopo):
    """Login de teste no tribunal do escopo (ate ~3 min)."""
    return requisitar('POST', '/credenciais/%d/totp/%s/testar' % (int(credencial_id), escopo), tentativas=1, timeout=240)


def destravar_segredo(tribunal):
    """Manda reler os processos em segredo ainda sem acesso naquele tribunal. Devolve os numeros."""
    feitos = []
    for p in processos_em_segredo(tribunal):
        if p['segredo_sem_acesso']:
            ressincronizar(p['numero'])
            feitos.append(p['numero'])
    return feitos


def _imprimir_segredos():
    for c in credenciais():
        print('credencial %s (%s) validade %s | 2FA: %s | saude: %s'
              % (c['id'], c.get('nome'), c.get('validade'), ', '.join(c.get('tribunais_2fa') or []) or '-',
                 (c.get('saude') or {}).get('status')))
    sem = (lacunas_credencial() or {}).get('segredo_sem_acesso') or {}
    print('\nsegredo sem acesso: %s processos' % sem.get('processos', 0))
    for t in sem.get('tribunais') or []:
        print('  %s (%s): %s processos -> %s, escopo %s' % (t['tribunal'], t.get('sistema'), t['processos'],
                                                           t.get('status'), t.get('escopo')))
    print('\nprocessos em segredo na carteira:')
    for p in processos_em_segredo():
        print('  %-6s %s  %s' % (p['tribunal'], p['numero'], p['segredo_sem_acesso'] or 'autos abertos'))


# ============================================================
# CLI (leitura, salvo "sincronizar", "ressincronizar" e "2fa")
#   python sync_integration.py autos <CNJ>
#   python sync_integration.py doc <documento_id>
#   python sync_integration.py intimacoes <CNJ>
#   python sync_integration.py sincronizar <CNJ>     (conta no plano)
#   python sync_integration.py ressincronizar <CNJ>
#   python sync_integration.py segredos              (diagnostico: o que falta para abrir os autos em segredo)
#   python sync_integration.py 2fa <escopo> [qr.png] (ex.: eproc-tjrj; sem o QR, pede a seed sem mostrar)
#       cadastra o 2FA na credencial, testa o login e manda reler os processos em segredo do tribunal
# ============================================================

if __name__ == '__main__':
    import json
    if not ativo():
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import escritorio_config
        escritorio_config.carregar_env()
    if not ativo():
        sys.exit('SYNC_API_TOKEN nao definido (nem no ambiente nem em config/.env)')
    if sys.argv[1:2] == ['segredos']:
        _imprimir_segredos()
        sys.exit(0)
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    cmd, arg = sys.argv[1], sys.argv[2]
    if cmd == 'autos':
        a = autos(arg)
        if a is None:
            sys.exit('processo nao sincronizado no SYNC; use: sincronizar %s' % arg)
        c = a.get('capa') or {}
        print('%s | %s x %s | %s itens' % (c.get('classe'), c.get('polo_ativo'), c.get('polo_passivo'), a.get('total')))
        for x in a.get('autos') or []:
            if x.get('tipo') != 'documento':  # movimento, audiencia e demais eventos
                print('%s %s %s' % ((x.get('tipo') or '?')[:1].upper(), x['data'][:10],
                                    (x.get('descricao') or x.get('titulo') or '').replace('\n', ' ')[:110]))
            else:
                marca = 'TEXTO' if x.get('tem_markdown') else (x.get('conteudo_status') or '')
                print('D %s [%s] %s %s' % (x['data'][:10], x.get('id'), x.get('nome'), marca))
    elif cmd == 'doc':
        print(documento_texto(arg) or '(sem teor no SYNC)')
    elif cmd == 'intimacoes':
        for data, txt in intimacoes_do_processo(arg):
            print('#', data); print(txt); print()
    elif cmd == 'sincronizar':
        print(json.dumps(sincronizar(arg), ensure_ascii=False, indent=2))
    elif cmd == 'ressincronizar':
        print(json.dumps(ressincronizar(arg), ensure_ascii=False, indent=2))
    elif cmd == '2fa':
        import getpass
        escopo = arg.strip().lower()
        creds = [c for c in credenciais() if not c.get('desligada_em')]
        if len(creds) != 1:
            sys.exit('esperava 1 credencial ativa no SYNC, achei %d' % len(creds))
        cid = creds[0]['id']
        qr = sys.argv[3] if len(sys.argv) > 3 else None
        seed = '' if qr else getpass.getpass('seed 2FA (base32) de %s: ' % escopo).replace(' ', '')
        usuario = senha = ''
        if escopo in ('stj', 'eproc-trf2', 'eproc-trf6') or escopo.startswith('projudi'):
            usuario = input('usuario de login: ')
            senha = getpass.getpass('senha de login: ')
        print(json.dumps(cadastrar_2fa(cid, escopo, seed, qr, usuario, senha), ensure_ascii=False))
        print('testando o login (ate 3 min)...')
        print(json.dumps(testar_2fa(cid, escopo), ensure_ascii=False))
        tribunal = escopo.split('-', 1)[-1].upper()
        print('releitura pedida:', destravar_segredo(tribunal) or 'nenhum processo em segredo sem acesso')
    else:
        sys.exit(__doc__)
