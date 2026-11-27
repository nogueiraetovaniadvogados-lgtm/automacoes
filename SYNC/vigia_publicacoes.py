# -*- coding: utf-8 -*-
"""VIGIA DE PUBLICACOES: nenhuma publicacao pode ficar fora da controladoria (26/11/2026).

O SYNC so le o DJEN pela OAB. Em 26/11/2026 dois casos passaram por fora:
  - MS 1017130-33.2025.5.02.0000 (TRT2/SDI-3): pauta publicada so no DEJT (diario da JT);
  - 4014771-71.2026.8.26.0011 (TJSP): audiencia designada com intimacao pelo PORTAL do tribunal.
Este vigia cruza o SYNC com duas outras fontes e abre card de conferencia para o que faltar.

CAMADA 1 - DJEN oficial x SYNC
  Consulta a API publica do CNJ (comunicaapi.pje.jus.br) pela(s) OAB(s) monitorada(s) no SYNC, dia a
  dia, e aponta cada comunicacao que nao esta no SYNC (mesmo processo e mesma data). Confere tambem a
  saude da fonte do SYNC (ultima varredura da OAB).

CAMADA 2 - movimentos dos autos x SYNC
  O SYNC le os autos dos processos monitorados direto do tribunal. Movimento de pauta, audiencia,
  intimacao/publicacao/portal ou decisao SEM intimacao propria no SYNC vira alerta - pega o que sai no
  DEJT, no portal, em diario local. Cada intimacao cobre uma so publicacao (casamento um-para-um, ver
  _sem_intimacao): outra intimacao do mesmo processo dias depois nao encobre a que faltou.
  Espera 2 dias uteis depois do movimento (tempo de a publicacao chegar ao DJEN) antes de alertar.

Cada achado abre UM card no quadro Controladoria, fase "1. Publicacoes", com o advogado do segmento e a
controller, vencendo no proximo dia util. A tabela vigia_publicacoes impede card repetido.
Nunca conclui nem trata nada: so avisa.

Uso:
  python SYNC/vigia_publicacoes.py               simula (lista os achados, nao cria card)
  python SYNC/vigia_publicacoes.py --aplicar     cria os cards dos achados novos
  python SYNC/vigia_publicacoes.py --dias 15     janela (padrao 10 dias; nunca antes de VIGIA_DESDE)
"""
import argparse
import hashlib
import html
import json
import logging
import os
import re
import secrets
import sqlite3
import sys
import time
import unicodedata
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
BACKEND = RAIZ / 'SISTEMA' / 'backend'
sys.path.insert(0, str(BACKEND))
sys.path.insert(0, str(RAIZ / 'INTEGRACOES'))
sys.path.insert(0, str(Path(__file__).resolve().parent))
os.environ.setdefault('JWT_SECRET', secrets.token_urlsafe(48))
from dotenv import load_dotenv  # noqa: E402
load_dotenv(RAIZ / 'config' / '.env')

logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(message)s')
log = logging.getLogger('vigia_publicacoes')

import sync_integration as S  # noqa: E402
from app.controladoria_motor import feriados as FER  # noqa: E402

DB = BACKEND / 'sistema_esc.db'
DJEN_API = 'https://comunicaapi.pje.jus.br/api/v1/comunicacao'
# corte da migracao (memoria do escritorio): publicacoes ate 22/11/2026 ficaram no ADVBOX
VIGIA_DESDE = os.getenv('VIGIA_DESDE', '2026-11-23')
FONTE_ATRASO_HORAS = 6          # SYNC sem ler a OAB ha mais que isso = alerta
ESPERA_UTEIS = 2                # dias uteis entre o movimento e o alerta (a publicacao chegar ao DJEN)
# Casamento um-para-um movimento x intimacao (ver _sem_intimacao):
PUB_ANTES, PUB_DEPOIS = 3, 1    # intimacao do SYNC em torno da data de disponibilizacao lida no movimento
ATO_ATE_PUB = 7                 # ato seguido de 'disponibilizado/publicado' em ate 7 dias = mesma publicacao
COBERTURA_DEPOIS = 10           # ato sem evento de publicacao: intimacao ate 10 dias depois
_PUB = re.compile(r'disponibiliz|publicad[oa]|publicacao|diario da justica|dj eletronico|djen|dejt')
_PREVISTA = re.compile(r'encaminhad[oa] a publicacao|publicacao prevista|prevista para')

# Movimentos que indicam comunicacao/ato que precisa chegar a controladoria
_SINAL = re.compile(
    r'pauta|audiencia|sessao de julgamento'
    r'|intimacao eletronica|intimacao - portal|portal eletronico|comunicacao eletronica'
    r'|publicad|publicacao|disponibiliza|diario da justica|dj eletronico|djen|dejt'
    r'|sentenca|acordao|julgad|decisao|despacho|homologad|terminativa|transito em julgado'
    r'|ato ordinatorio|citacao|notificacao|intimacao')
# Ruido: nao e ato com comunicacao para nos
_RUIDO = re.compile(
    r'suspensao do prazo|alterada a classe|guia|renajud|sisbajud|bacenjud|link para pagamento'
    r'|decorrido o prazo|conclusos|remetidos os autos|recebidos os autos|juntada a peticao|juntada de peticao'
    r'|encerrada a suspensao|desarquivad|arquivad'
    r'|comunicacao eletronica recebida')     # aviso entre juizos (ex.: recurso de outro processo), nao e intimacao
# "Expedido(a) intimacao a(o) FULANO" sozinho e sinal fraco (pode ser so a outra parte)
_FRACO = re.compile(r'^expedid[oa]\(?a?\)? (?:intimacao|notificacao)\b')
_CLASSES = {'comunicacao', 'decisao', 'audiencia', 'ato_ordinatorio', 'transito', 'outro'}


def _norm(s):
    s = unicodedata.normalize('NFKD', str(s or '')).encode('ascii', 'ignore').decode().lower()
    return re.sub(r'\s+', ' ', s).strip()


def _dig(s):
    return re.sub(r'\D', '', str(s or ''))


def _cnj(d):
    d = _dig(d)
    return '%s-%s.%s.%s.%s.%s' % (d[:7], d[7:9], d[9:13], d[13], d[14:16], d[16:20]) if len(d) == 20 else d


# ------------------------------------------------------------------ banco

def con():
    c = sqlite3.connect(str(DB), timeout=30)
    c.row_factory = sqlite3.Row
    c.execute("""CREATE TABLE IF NOT EXISTS vigia_publicacoes (
                   chave TEXT PRIMARY KEY, camada TEXT, processo TEXT, data TEXT,
                   descricao TEXT, card_id TEXT, em REAL)""")
    c.commit()
    return c


# ------------------------------------------------------------------ dias uteis

def _uteis_entre(d0, d1):
    """Dias uteis depois de d0 ate d1 (inclusive)."""
    n, d = 0, d0
    while d < d1:
        d += timedelta(days=1)
        if FER.eh_dia_util(d, 'SP', ''):
            n += 1
    return n


def _proximo_util(d):
    d += timedelta(days=1)
    while not FER.eh_dia_util(d, 'SP', ''):
        d += timedelta(days=1)
    return d


# ------------------------------------------------------------------ SYNC

def intimacoes_sync():
    """{digitos_do_processo: [datas]} de TODAS as intimacoes que o SYNC guarda (tratadas ou nao)."""
    out = {}
    for i in S.intimacoes('todas'):
        out.setdefault(_dig(i.get('processo')), []).append(str(i.get('data') or '')[:10])
    return out


def oabs_monitoradas():
    """[(numero, uf)] das OABs monitoradas no SYNC (ex.: SP299424 -> ('299424', 'SP'))."""
    out = []
    for m in (S.requisitar('GET', '/monitores') or {}).get('monitores') or []:
        v = str(m.get('valor') or '').upper().replace(' ', '')
        mm = re.match(r'^([A-Z]{2})(\d+[A-Z]?)$', v)
        if m.get('tipo') == 'oab' and m.get('ativo') and mm:
            out.append((mm.group(2), mm.group(1)))
    return out


# ------------------------------------------------------------------ camada 1: DJEN oficial

def djen_do_dia(oab, uf, dia):
    import requests
    itens, pag = [], 1
    while True:
        r = requests.get(DJEN_API, params={'numeroOab': oab, 'ufOab': uf, 'dataDisponibilizacaoInicio': dia,
                                           'dataDisponibilizacaoFim': dia, 'itensPorPagina': 100, 'pagina': pag},
                         timeout=60, headers={'Accept': 'application/json'})
        if r.status_code == 429:
            time.sleep(15)
            continue
        r.raise_for_status()
        j = r.json()
        lote = j.get('items') or []
        itens += lote
        if len(lote) < 100 or len(itens) >= (j.get('count') or 0):
            return itens
        pag += 1


def _texto_html(t):
    t = re.sub(r'<[^>]+>', ' ', str(t or ''))
    return re.sub(r'\s+', ' ', html.unescape(t)).strip()


def camada_djen(dias, sync):
    achados = []
    for oab, uf in oabs_monitoradas():
        for dia in dias:
            try:
                itens = djen_do_dia(oab, uf, dia)
            except Exception as e:
                log.warning('DJEN %s%s %s: %s', uf, oab, dia, e)
                achados.append({'chave': 'djen-erro:%s:%s%s' % (dia, uf, oab), 'camada': 'DJEN', 'processo': '',
                                'data': dia, 'tribunal': '', 'alerta_sistema': True,
                                'descricao': 'Nao consegui consultar o DJEN oficial de %s (OAB %s%s): %s'
                                             % (dia, uf, oab, str(e)[:200])})
                continue
            for it in itens:
                proc = _dig(it.get('numero_processo') or it.get('numeroprocessocommascara'))
                if dia in (sync.get(proc) or []):
                    continue
                achados.append({
                    'chave': 'djen:%s' % it.get('id'), 'camada': 'DJEN', 'processo': _cnj(proc), 'data': dia,
                    'tribunal': it.get('siglaTribunal') or '', 'orgao': it.get('nomeOrgao') or '',
                    'tipo': it.get('tipoComunicacao') or 'Intimação', 'link': it.get('link') or '',
                    'descricao': 'Publicada no DJEN (OAB %s%s) em %s e AUSENTE no SYNC.' % (uf, oab, dia),
                    'texto': _texto_html(it.get('texto'))[:3500]})
    return achados


def saude_fonte():
    """Alerta se o SYNC nao le a OAB no DJEN ha mais de FONTE_ATRASO_HORAS."""
    f = S.requisitar('GET', '/intimacoes/fonte') or {}
    ult = f.get('ultima_varredura_em')
    if not ult:
        return 'SYNC sem monitor de publicacao ativo (ultima_varredura_em vazio)'
    dt = datetime.fromisoformat(ult.replace('Z', '+00:00'))
    horas = (datetime.now(timezone.utc) - dt).total_seconds() / 3600
    if horas > FONTE_ATRASO_HORAS:
        return 'SYNC nao le o DJEN ha %.0f horas (ultima varredura %s)' % (horas, ult)
    return None


# ------------------------------------------------------------------ camada 2: movimentos dos autos

def processos_com_andamento(desde_iso):
    out, pag = [], 1
    while True:
        r = S.requisitar('GET', '/processos', {'itens': 200, 'pagina': pag, 'ordenar': 'parado', 'ordem': 'desc'}) or {}
        lote = r.get('processos') or []
        out += [p for p in lote if (p.get('ultimo_andamento') or '') >= desde_iso]
        if len(lote) < 200 or (lote[-1].get('ultimo_andamento') or '') < desde_iso:
            return out
        pag += 1


def _sinal(mov):
    if mov.get('tipo') != 'movimento' or (mov.get('classe') or '') not in _CLASSES:
        return None
    d = _norm(mov.get('descricao'))
    if not _SINAL.search(d) or _RUIDO.search(d):
        return None
    return 'fraco' if _FRACO.search(d) else 'forte'


def _util_anterior(d):
    d -= timedelta(days=1)
    while not FER.eh_dia_util(d, 'SP', ''):
        d -= timedelta(days=1)
    return d


def _mais_proxima(datas, usadas, ini, fim, alvo):
    """Indice da intimacao livre com data em [ini, fim] mais proxima de alvo (empate: a de depois)."""
    cand = [i for i, x in enumerate(datas) if i not in usadas and ini <= x <= fim]
    return min(cand, key=lambda i: (abs((datas[i] - alvo).days), datas[i] < alvo)) if cand else None


def _sem_intimacao(movs, datas_sync):
    """Movimentos (d, forca, texto, grau) que nao tem intimacao propria no SYNC.

    Cada intimacao do SYNC cobre UMA publicacao/ato (27/11/2026: a intimacao de 27/11 do AREsp da Carla
    encobria os movimentos de 24-26/11, que eram de outra publicacao - a de 25/11).
      1. 'Disponibilizado'/'Publicado' no diario viram eventos de publicacao, agrupados pela data de
         disponibilizacao (a de 'publicado em X' e o dia util anterior a X). Cada evento consome a intimacao
         livre mais proxima de -PUB_ANTES a +PUB_DEPOIS dias da disponibilizacao.
      2. Ato (decisao, pauta, audiencia, intimacao pelo portal...) seguido de evento de publicacao em ate
         ATO_ATE_PUB dias segue a sorte desse evento. Os demais atos se agrupam (ate 2 dias entre um e outro)
         e cada grupo consome uma intimacao livre de -3 dias do primeiro a +COBERTURA_DEPOIS do ultimo.
    """
    datas = sorted(datas_sync)
    usadas = set()
    eventos, vagos, atos = {}, [], []     # eventos: disponibilizacao -> [ini, fim, movimentos]
    for mv in movs:
        n = _norm(mv[2])
        if not _PUB.search(n) or _PREVISTA.search(n):
            atos.append(mv)
            continue
        md = re.search(r'(\d{2})/(\d{2})/(\d{4})', n)
        if 'disponibiliz' in n or md:
            est = date(int(md.group(3)), int(md.group(2)), int(md.group(1))) if md else mv[0]
            if 'disponibiliz' not in n:
                est = _util_anterior(est)          # 'publicado em X' = disponibilizado no dia util anterior
            ev = eventos.setdefault(est, [est - timedelta(days=PUB_ANTES), est + timedelta(days=PUB_DEPOIS), []])
            ev[2].append(mv)
        else:
            vagos.append(mv)                       # 'Publicacao', 'Certidao de publicacao': sem data no texto
    for mv in vagos:
        # pode ser o dia da disponibilizacao (certidao do SAJ) ou o da publicacao (TJRJ): aceita os dois
        ant = _util_anterior(mv[0])
        junto = [e for e in eventos if ant <= e <= mv[0]]
        if junto:
            eventos[junto[0]][2].append(mv)
        else:
            ev = eventos.setdefault(mv[0], [ant - timedelta(days=PUB_ANTES), mv[0] + timedelta(days=PUB_DEPOIS), []])
            ev[0] = min(ev[0], ant - timedelta(days=PUB_ANTES))
            ev[2].append(mv)
    sem = []
    cobertos = {}
    for est in sorted(eventos):
        ini, fim, _ = eventos[est]
        i = _mais_proxima(datas, usadas, ini, fim, est)
        if i is not None:
            usadas.add(i)
        cobertos[est] = i is not None
        if i is None:
            sem += eventos[est][2]
    soltos = []
    for mv in sorted(atos):
        prox = [e for e in sorted(eventos) if mv[0] <= e <= mv[0] + timedelta(days=ATO_ATE_PUB)]
        if prox:
            if not cobertos[prox[0]]:
                sem.append(mv)
        else:
            soltos.append(mv)
    grupos = []
    for mv in soltos:
        if grupos and (mv[0] - grupos[-1][-1][0]).days <= 2:
            grupos[-1].append(mv)
        else:
            grupos.append([mv])
    for g in grupos:
        ini, fim = g[0][0], g[-1][0]
        i = _mais_proxima(datas, usadas, ini - timedelta(days=3), fim + timedelta(days=COBERTURA_DEPOIS), ini)
        if i is not None:
            usadas.add(i)
        else:
            sem += g
    return sem


def camada_movimentos(desde, hoje, sync):
    achados = []
    procs = processos_com_andamento(desde.isoformat())
    log.info('camada 2: %d processo(s) com andamento desde %s', len(procs), desde)
    for p in procs:
        try:
            autos = (S.requisitar('GET', '/processos/%s/autos' % p['numero'], {'itens': 60, 'ordem': 'desc'}) or {})
        except Exception as e:
            log.warning('autos %s: %s', p['numero'], e)
            continue
        datas_sync = [date.fromisoformat(x) for x in (sync.get(_dig(p['numero'])) or []) if x]
        movs = []
        for m in autos.get('autos') or []:
            dm = str(m.get('data') or '')[:10]
            if not dm or dm < desde.isoformat():
                continue
            forca = _sinal(m)
            if forca:
                movs.append((date.fromisoformat(dm), forca, str(m.get('descricao') or '').strip(), m.get('grau') or ''))
        sinais = _sem_intimacao(movs, datas_sync)
        if not sinais or not any(f == 'forte' for _, f, _, _ in sinais):
            continue
        ultimo = max(d for d, _, _, _ in sinais)
        # tempo de a publicacao chegar ao DJEN: conta do movimento forte mais antigo
        primeiro_forte = min(d for d, f, _, _ in sinais if f == 'forte')
        if _uteis_entre(primeiro_forte, hoje) < ESPERA_UTEIS:
            continue
        chave = 'mov:%s:%s' % (_dig(p['numero']), hashlib.sha1('|'.join(sorted(
            '%s %s' % (d, t) for d, _, t, _ in sinais)).encode()).hexdigest()[:12])
        linhas = ['%s  %s%s' % (d.strftime('%d/%m/%Y'), t, (' [%s]' % g) if g else '')
                  for d, _, t, g in sorted(sinais, reverse=True)]
        achados.append({
            'chave': chave, 'camada': 'AUTOS', 'processo': p['numero'], 'data': ultimo.isoformat(),
            'tribunal': p.get('tribunal') or '', 'orgao': p.get('orgao_julgador') or '', 'tipo': 'Movimento nos autos',
            'descricao': 'Movimento nos autos sem intimacao correspondente no SYNC (pode ter saido no DEJT, '
                         'no portal do tribunal ou em diario local).',
            'texto': '\n'.join(linhas)[:3500]})
    return achados


# ------------------------------------------------------------------ card

def abrir_card(a):
    import controladoria_pecas as CP
    I, pid, fases = CP._inf()
    proc = a.get('processo') or ''
    resp, reg = CP._responsavel_do_processo(proc) if proc else (None, None)
    equipe = CP._equipe_do_card(proc, resp) if proc else [CP._usuario(CP._env('CONTROLADORIA_CONTROLLER', 'Evania'))]
    equipe = [u for u in equipe if u]
    origem = {'DJEN': 'publicada no DJEN e ausente no SYNC', 'AUTOS': 'movimento nos autos sem intimação no SYNC',
              'FONTE': 'falha na captura do SYNC'}[a['camada']]
    analise = ('VIGIA DE PUBLICAÇÕES - %s.\n%s\n\nO que fazer: abrir os autos, localizar a publicação/intimação '
               'correspondente, conferir se há prazo e tratá-la como as demais (cadastrar prazo ou dar ciência). '
               'Este card não foi criado a partir do SYNC.' % (origem, a['descricao']))
    dados = {
        'Título': 'VIGIA | %s | Proc. %s | %s' % (origem, proc or '-', a.get('data') or ''),
        'Data': CP._dt(a.get('data')) if a.get('data') else None,
        'Número do Processo': _dig(proc), 'Tipo de Comunicação': a.get('tipo') or 'Intimação',
        'Tribunal': a.get('tribunal') or '', 'Órgão': a.get('orgao') or '',
        'Resumo do texto': a.get('texto') or a['descricao'], 'Link da Publicação': a.get('link') or '',
        'Análise IA': analise,
    }
    if reg and reg.get('record_id'):
        dados['Processo'] = json.dumps({'record_id': reg['record_id'], 'title': reg.get('title')}, ensure_ascii=False)
    extra = {'due_date': CP._dt(_proximo_util(date.today()).isoformat())}
    if equipe:
        extra.update(assignee_ids=equipe, assigned_to=equipe[0])
    titulo = 'CONFERIR publicação fora do SYNC | Proc. %s' % (proc or a['descricao'][:60])
    novo = I.criar_card(pid, titulo[:200], I.montar_valores(pid, {k: v for k, v in dados.items() if v}),
                        fases.get('1. Publicações'), **extra)
    return (novo or {}).get('id')


# ------------------------------------------------------------------ principal

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--aplicar', action='store_true', help='cria os cards (sem isto so simula)')
    ap.add_argument('--dias', type=int, default=10)
    ap.add_argument('--so', choices=['djen', 'autos'], help='roda so uma camada')
    a = ap.parse_args()
    if not S.ativo():
        sys.exit('SYNC_API_TOKEN nao definido')

    hoje = date.today()
    desde = max(hoje - timedelta(days=a.dias), date.fromisoformat(VIGIA_DESDE))
    dias = [(desde + timedelta(days=i)).isoformat() for i in range((hoje - desde).days + 1)]
    log.info('vigia %s | janela %s a %s', 'APLICANDO' if a.aplicar else 'SIMULACAO', desde, hoje)

    sync = intimacoes_sync()
    achados = []
    prob = saude_fonte()
    if prob:
        achados.append({'chave': 'fonte:%s' % hoje, 'camada': 'FONTE', 'processo': '', 'data': hoje.isoformat(),
                        'descricao': prob, 'alerta_sistema': True})
    if a.so in (None, 'djen'):
        achados += camada_djen(dias, sync)
    if a.so in (None, 'autos'):
        achados += camada_movimentos(desde, hoje, sync)

    c = con()
    novos = 0
    for x in achados:
        ja = c.execute('SELECT card_id FROM vigia_publicacoes WHERE chave=?', (x['chave'],)).fetchone()
        estado = 'ja avisado (card %s)' % ja['card_id'] if ja else 'NOVO'
        log.info('[%s] %s %s %s | %s', x['camada'], x.get('processo') or '-', x.get('data'), estado, x['descricao'])
        if x.get('texto'):
            for ln in x['texto'].splitlines()[:8]:
                log.info('        %s', ln[:160])
        if ja or not a.aplicar:
            continue
        if x.get('alerta_sistema') and x['camada'] == 'DJEN':
            continue        # erro de consulta: so log; tenta de novo na proxima rodada
        try:
            card = abrir_card(x)
        except Exception as e:
            log.error('card %s: %s', x['chave'], e)
            continue
        c.execute('INSERT OR REPLACE INTO vigia_publicacoes VALUES (?,?,?,?,?,?,?)',
                  (x['chave'], x['camada'], x.get('processo'), x.get('data'), x['descricao'], card, time.time()))
        c.commit()
        novos += 1
        log.info('        -> card %s', card)
    log.info('resumo: %d achado(s), %d card(s) novo(s)%s', len(achados), novos, '' if a.aplicar else ' (simulacao)')


if __name__ == '__main__':
    main()
