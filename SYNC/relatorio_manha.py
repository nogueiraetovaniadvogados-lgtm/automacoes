# -*- coding: utf-8 -*-
"""RELATORIO DA MANHA DA CONTROLADORIA - corte e envio as 8h (novo modelo, 07/12/2026).

Junta o que chegou desde o relatorio anterior (SYNC, o que a controladoria automatica ja concluiu e o vigia de
publicacoes fora do SYNC), mostra cada publicacao UMA vez com as fontes, em tres blocos (prazo, ato com data,
mero expediente), e manda o link pelo WhatsApp oficial (Cloud API da Meta, modelo relatorio_publicacoes_dia).

A pagina com os botoes Aprovado / Nao aprovado e servida por SYNC/relatorio_pagina.py (porta 8010, tunel).
Prazo para validar: 8h do proximo dia util. Ao gerar o relatorio seguinte, o que ficou sem validacao vira
"aprovado pelo sistema" (segue a sugestao) e as observacoes do Nao aprovado vao para o topo do novo relatorio.

Chaves no config/.env:
  WHATSAPP_CLOUD_TOKEN=            token do usuario do sistema "Controladoria" (Meta)  - obrigatorio para enviar
                                   (o numero fica na WABA 2644188549362332; os modelos tem de estar nela)
  WHATSAPP_PHONE_NUMBER_ID=819440721242676     numero que envia (11 92133-9995)
  RELATORIO_WHATSAPP_DESTINO=5511983208051     quem recebe
  RELATORIO_BASE_URL=              endereco publico da pagina; vazio = le logs/tunel_url.txt (tunel provisorio)

Uso:
  python SYNC/relatorio_manha.py                  gera o relatorio e envia
  python SYNC/relatorio_manha.py --sem-enviar     so gera (mostra o link)
  python SYNC/relatorio_manha.py --reenviar       manda de novo o link do ultimo relatorio
"""
import argparse
import csv
import json
import logging
import os
import re
import secrets
import sqlite3
import sys
from datetime import date, datetime, time as dtime, timedelta, timezone
from pathlib import Path

import requests

RAIZ = Path(__file__).resolve().parents[1]
BACKEND = RAIZ / 'SISTEMA' / 'backend'
sys.path.insert(0, str(BACKEND))
os.environ.setdefault('JWT_SECRET', secrets.token_urlsafe(48))
from dotenv import load_dotenv  # noqa: E402
load_dotenv(RAIZ / 'config' / '.env')

logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(message)s')
log = logging.getLogger('relatorio_manha')

from app.controladoria_motor import feriados as FER  # noqa: E402

PASTA_REL = BACKEND / 'relatorios_controladoria'
PASTA = PASTA_REL / 'manha'
DB = BACKEND / 'sistema_esc.db'
TUNEL_URL = RAIZ / 'logs' / 'tunel_url.txt'
INICIO = datetime(2026, 12, 7)          # corte do novo modelo: publicacoes de 07/12/2026 em diante
GRAPH = 'https://graph.facebook.com/v27.0'
MODELO = 'relatorio_publicacoes_dia'
MODELO_RESERVA = 'relatorio_controladoria'   # utilidade: data, n. de itens, link
_DATA = re.compile(r'AUDIENCIA|PERICIA|PERITO|PAUTA|SESSAO|JULGAMENTO|CEJUSC')


# ------------------------------------------------------------------ datas

def proximo_util(d):
    d += timedelta(days=1)
    while not FER.eh_dia_util(d, 'SP', ''):
        d += timedelta(days=1)
    return d


def uteis_ate(venc):
    """Dias uteis de hoje (exclusive) ate o vencimento (inclusive); 0 = vence hoje ou venceu."""
    hoje, n, d = date.today(), 0, date.today()
    if venc <= hoje:
        return 0
    while d < venc:
        d += timedelta(days=1)
        if FER.eh_dia_util(d, 'SP', ''):
            n += 1
    return n


def _local(iso):
    """ISO com fuso (do SYNC) -> datetime local ingenuo."""
    try:
        d = datetime.fromisoformat(str(iso).replace('Z', '+00:00'))
    except ValueError:
        return None
    return d.astimezone().replace(tzinfo=None) if d.tzinfo else d


def _br(d):
    return datetime.strptime(str(d)[:10], '%Y-%m-%d').strftime('%d/%m/%Y') if d else ''


# ------------------------------------------------------------------ relatorios salvos

def carregar(arq):
    return json.loads(Path(arq).read_text(encoding='utf-8'))


def salvar(rel):
    PASTA.mkdir(parents=True, exist_ok=True)
    arq = PASTA / ('%s.json' % rel['id'])
    tmp = arq.with_suffix('.tmp')
    tmp.write_text(json.dumps(rel, ensure_ascii=False, indent=1), encoding='utf-8')
    os.replace(tmp, arq)


def ultimo():
    arqs = sorted(a for a in PASTA.glob('*.json') if not a.name.startswith('teste')) if PASTA.exists() else []
    return carregar(arqs[-1]) if arqs else None


def ja_relatados():
    ids = set()
    for arq in PASTA.glob('*.json') if PASTA.exists() else []:
        if arq.name.startswith('teste'):
            continue
        for i in carregar(arq).get('itens') or []:
            ids.update(i.get('ids') or [])
    return ids


def por_token(token):
    for arq in sorted(PASTA.glob('*.json'), reverse=True) if PASTA.exists() else []:
        rel = carregar(arq)
        if secrets.compare_digest(rel.get('token', ''), token):
            return rel
    return None


# ------------------------------------------------------------------ coleta

def _csv_mais_recente():
    """Ultima planilha da controladoria automatica: decisao do motor por intimacao (id -> linha)."""
    arqs = sorted(PASTA_REL.glob('controladoria_*.csv'), key=lambda p: p.stat().st_mtime)
    if not arqs:
        return {}
    with open(arqs[-1], encoding='utf-8-sig', newline='') as f:
        return {r['id']: r for r in csv.DictReader(f, delimiter=';')}


def _cache_intimacoes():
    from app.routers import controladoria as C
    return (C.cache_get('intimacoes') or {}).get('intimacoes') or []


def coletar(de, ate):
    itens = {}

    def item(processo, data_pub):
        chave = '%s|%s' % (processo or '?', str(data_pub or '')[:10])
        return itens.setdefault(chave, {'chave': chave, 'processo': processo, 'data': str(data_pub or '')[:10],
                                        'fontes': [], 'ids': []})

    motor = _csv_mais_recente()
    vistos = ja_relatados()
    # 1) SYNC: pendentes que chegaram na janela, mais as publicadas desde o corte que nenhum relatorio mostrou
    #    (o acordao da 1000412-88.2025.5.02.0087 chegou em 04/12, publicado em 07/12, e ficava de fora)
    for it in _cache_intimacoes():
        cap = _local(it.get('capturado_em')) or _local(it.get('data'))
        pub = str(it.get('data_publicacao') or it.get('data') or '')[:10]
        na_janela = bool(cap) and de <= cap < ate
        atrasada = str(it.get('id')) not in vistos and pub >= INICIO.strftime('%Y-%m-%d')
        if not (na_janela or atrasada):
            continue
        m = motor.get(str(it.get('id'))) or {}
        i = item(it.get('processo'), it.get('data'))
        if 'SYNC' not in i['fontes']:
            i['fontes'].append('SYNC')
        i['ids'].append(str(it.get('id')))
        if m.get('titularidade') == 'NOSSO' or not i.get('acao'):     # a copia NOSSA manda na sugestao
            i.update({
                'tribunal': it.get('tribunal'), 'orgao': it.get('orgao'), 'link': it.get('link'),
                'cliente': m.get('cliente') or i.get('cliente'), 'ato': m.get('ato') or it.get('prazo_ato'),
                'trilha': m.get('trilha'), 'titularidade': m.get('titularidade'),
                'vencimento': m.get('vencimento') or it.get('data_fatal'), 'fatal_interno': m.get('fatal_interno'),
                'acao': m.get('acao') or 'HUMANO', 'motivo': m.get('motivo') or 'motor ainda nao rodou',
                'resultado': m.get('resultado') or '', 'contato_cliente': m.get('contato_cliente') or '',
                'resumo': str(it.get('resumo') or it.get('texto') or '')[:600],
            })
    # 2) o que a controladoria automatica ja concluiu/cadastrou na janela (some do cache quando tratada)
    c = sqlite3.connect(str(DB), timeout=30)
    c.row_factory = sqlite3.Row
    try:
        rows = c.execute('SELECT intimacao_id, processo, acao, motivo, detalhe, em FROM controladoria_auto_log '
                         'WHERE aplicado=1 AND em>=? AND em<? ORDER BY em', (de.timestamp(), ate.timestamp())).fetchall()
    except sqlite3.OperationalError:
        rows = []
    ja = {x for i in itens.values() for x in i['ids']}
    for r in rows:
        if str(r['intimacao_id']) in vistos and str(r['intimacao_id']) not in ja:
            continue        # a controladoria automatica repete a conclusao local de copias irmas a cada rodada
        if str(r['intimacao_id']) in ja:
            i = next(i for i in itens.values() if str(r['intimacao_id']) in i['ids'])
            i['resultado'] = r['detalhe'] or i.get('resultado')
            continue
        i = item(r['processo'], datetime.fromtimestamp(r['em']).strftime('%Y-%m-%d'))
        i['ids'].append(str(r['intimacao_id']))
        if 'SYNC' not in i['fontes']:
            i['fontes'].append('SYNC')
        i.setdefault('acao', r['acao'])
        i.setdefault('motivo', r['motivo'])
        i['resultado'] = r['detalhe'] or ''
        ja.add(str(r['intimacao_id']))
    # 3) vigia: movimento com publicacao que o SYNC nao trouxe
    try:
        vig = c.execute('SELECT chave, camada, processo, data, descricao, card_id, em FROM vigia_publicacoes '
                        'WHERE em>=? AND em<?', (de.timestamp(), ate.timestamp())).fetchall()
    except sqlite3.OperationalError:
        vig = []
    c.close()
    for v in vig:
        mesmo = [i for i in itens.values() if i['processo'] and i['processo'] == v['processo']]
        if mesmo:
            if 'vigia' not in mesmo[0]['fontes']:
                mesmo[0]['fontes'].append('vigia')
            continue
        i = item(v['processo'], v['data'])
        i['fontes'].append('vigia')
        i.update({'acao': 'HUMANO', 'ato': 'PUBLICACAO FORA DO SYNC', 'resumo': v['descricao'] or '',
                  'motivo': 'o vigia viu publicacao no processo que o SYNC nao trouxe (%s)' % (v['camada'] or ''),
                  'resultado': 'card %s' % v['card_id'] if v['card_id'] else ''})
    return list(itens.values())


def classificar(i):
    ato = str(i.get('ato') or '').upper()
    venc = i.get('vencimento')
    if _DATA.search(ato) and i.get('acao') != 'CONCLUIR':
        i['bloco'] = 'data'
    elif i.get('acao') in ('CADASTRAR', 'INICIAL') or (venc and i.get('titularidade') == 'NOSSO' and i.get('acao') != 'CONCLUIR'):
        i['bloco'] = 'prazo'
    elif i.get('acao') == 'CONCLUIR':
        i['bloco'] = 'mero'
    else:
        i['bloco'] = 'conferir'
    i['urgente'] = False
    if venc and i['bloco'] in ('prazo', 'data', 'conferir'):
        try:
            i['urgente'] = uteis_ate(datetime.strptime(str(venc)[:10], '%Y-%m-%d').date()) <= 2
        except ValueError:
            pass
    acao, motivo, res = i.get('acao'), i.get('motivo') or '', i.get('resultado') or ''
    if acao == 'CONCLUIR':
        i['sugestao'] = 'Mero expediente: dar ciência e concluir. (%s)' % motivo
    elif acao == 'CADASTRAR':
        i['sugestao'] = 'Cadastrar o prazo (fatal %s, interno %s) e produzir a peça.' % (
            _br(venc), _br(i.get('fatal_interno')))
    elif acao == 'IGNORAR':
        i['sugestao'] = 'Nada a fazer: %s.' % motivo
    elif acao == 'INICIAL' and 'CABE MANIFESTA' in motivo:
        i['sugestao'] = ('Despacho inicial com prazo nosso: CABE MANIFESTAÇÃO até %s (interno %s). A petição está na '
                         'fila da produção; o card vai à Revisão com ela pronta.' % (_br(venc), _br(i.get('fatal_interno'))))
    elif acao == 'INICIAL':
        i['sugestao'] = ('Despacho inicial: nada a fazer pela análise da controladoria; eventual manifestação até %s '
                         '(interno %s). Card em Revisão para o advogado da causa decidir.' % (
                             _br(venc), _br(i.get('fatal_interno'))))
    else:
        i['sugestao'] = 'Precisa de um olhar: %s.' % motivo
    i['ja_feito'] = res if res and not res.startswith(('faria', 'fora do nivel')) else ''
    return i


# ------------------------------------------------------------------ geracao

ORDEM = {'prazo': 0, 'data': 1, 'conferir': 2, 'mero': 3}


def fechar(rel):
    """Relatorio anterior: sem validacao ate o novo relatorio = segue a sugestao."""
    if rel.get('fechado'):
        return []
    agora = datetime.now().isoformat(timespec='seconds')
    obs = []
    for i in rel['itens']:
        d = rel['decisoes'].get(i['chave'])
        if not d:
            rel['decisoes'][i['chave']] = {'decisao': 'sistema', 'obs': '', 'em': agora}
        elif d.get('decisao') == 'nao':
            obs.append({'relatorio': rel['id'], 'processo': i.get('processo'), 'cliente': i.get('cliente'),
                        'sugestao': i.get('sugestao'), 'obs': d.get('obs') or ''})
    rel['fechado'] = agora
    salvar(rel)
    return obs


def gerar():
    agora = datetime.now()
    ant = ultimo()
    de = datetime.fromisoformat(ant['ate']) if ant else INICIO
    obs_ant = fechar(ant) if ant else []
    itens = [classificar(i) for i in coletar(de, agora)]
    itens.sort(key=lambda i: (not i['urgente'], ORDEM[i['bloco']], str(i.get('vencimento') or '9'), i['processo'] or ''))
    limite = datetime.combine(proximo_util(agora.date()), dtime(8, 0))
    rid = agora.strftime('%Y%m%d')
    if (PASTA / ('%s.json' % rid)).exists():
        rid = agora.strftime('%Y%m%d_%H%M')
    rel = {'id': rid, 'token': secrets.token_urlsafe(24), 'gerado_em': agora.isoformat(timespec='seconds'),
           'de': de.isoformat(timespec='seconds'), 'ate': agora.isoformat(timespec='seconds'),
           'limite': limite.isoformat(timespec='minutes'),
           'limite_txt': '8h de %s' % limite.strftime('%d/%m/%Y'),
           'itens': itens, 'decisoes': {}, 'obs_anteriores': obs_ant, 'fechado': None, 'envios': []}
    salvar(rel)
    cont = {}
    for i in itens:
        cont[i['bloco']] = cont.get(i['bloco'], 0) + 1
    log.info('relatorio %s: %d item(ns) %s, %d urgente(s), %d observacao(oes) do anterior', rid, len(itens),
             json.dumps(cont), sum(i['urgente'] for i in itens), len(obs_ant))
    return rel


# ------------------------------------------------------------------ envio

def base_url():
    b = (os.getenv('RELATORIO_BASE_URL') or '').strip()
    if not b and TUNEL_URL.exists():
        b = TUNEL_URL.read_text(encoding='utf-8').strip()
    return b.rstrip('/')


def link(rel):
    b = base_url()
    return '%s/r/%s' % (b, rel['token']) if b else ''


def enviar(rel, destino=None):
    token = (os.getenv('WHATSAPP_CLOUD_TOKEN') or '').strip()
    pnid = (os.getenv('WHATSAPP_PHONE_NUMBER_ID') or '819440721242676').strip()
    destino = destino or (os.getenv('RELATORIO_WHATSAPP_DESTINO') or '5511983208051').strip()
    url = link(rel)
    if not token:
        raise SystemExit('WHATSAPP_CLOUD_TOKEN ausente no config/.env')
    if not url:
        raise SystemExit('sem endereco publico: RELATORIO_BASE_URL vazio e tunel sem URL (logs/tunel_url.txt)')
    # modelo principal (texto ditado pelo Dr. Thiago); a Meta o reclassificou como MARKETING em 08/12/2026, e
    # marketing pode ser segurado pelo limite por pessoa. Recusado -> manda o modelo de UTILIDADE aprovado.
    modelos = [(MODELO, [url, rel['limite_txt']]),
               (MODELO_RESERVA, [datetime.fromisoformat(rel['gerado_em']).strftime('%d/%m/%Y'),
                                 str(len(rel['itens'])), url])]
    # ultima saida: texto livre (so passa com a janela de 24h aberta, i.e. o destino escreveu ao numero nas 24h)
    texto = ('Bom dia, doutor! Chegou a hora de tratar as publicações do dia. Acesse %s. Você tem até %s para '
             'validar; senão, eu vou aprovar tudo sozinho.' % (url, rel['limite_txt']))
    modelos.append(('(texto livre)', texto))
    for nome, params in modelos:
        if nome == '(texto livre)':
            corpo = {'messaging_product': 'whatsapp', 'to': destino, 'type': 'text',
                     'text': {'body': params, 'preview_url': True}}
        else:
            corpo = {'messaging_product': 'whatsapp', 'to': destino, 'type': 'template',
                     'template': {'name': nome, 'language': {'code': 'pt_BR'},
                                  'components': [{'type': 'body', 'parameters': [
                                      {'type': 'text', 'text': x} for x in params]}]}}
        r = requests.post('%s/%s/messages' % (GRAPH, pnid), json=corpo, timeout=30,
                          headers={'Authorization': 'Bearer %s' % token})
        ok = r.status_code == 200
        det = r.json() if r.headers.get('content-type', '').startswith(('application/json', 'text/javascript'))             else {'texto': r.text[:300]}
        rel['envios'].append({'em': datetime.now().isoformat(timespec='seconds'), 'para': destino, 'ok': ok,
                              'modelo': nome, 'link': url, 'resposta': (det.get('messages') or det.get('error') or det)})
        salvar(rel)
        if ok:
            break
        log.warning('modelo %s recusado (HTTP %s): %s', nome, r.status_code, json.dumps(det, ensure_ascii=False)[:300])
    if not ok:
        raise SystemExit('Meta recusou os modelos e o texto livre; ver envios em %s.json' % rel['id'])
    log.info('enviado para %s: %s', destino, url)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--sem-enviar', action='store_true')
    ap.add_argument('--reenviar', action='store_true', help='manda de novo o link do ultimo relatorio')
    ap.add_argument('--para', help='outro destino (so DDI+DDD+numero)')
    ap.add_argument('--forcar', action='store_true', help='gera mesmo em fim de semana ou feriado')
    a = ap.parse_args()
    if not a.reenviar and not a.forcar and not FER.eh_dia_util(date.today(), 'SP', ''):
        log.info('hoje nao e dia util: sem relatorio (o de amanha util junta tudo)')
        return
    if a.reenviar:
        rel = ultimo()
        if not rel:
            raise SystemExit('nenhum relatorio gerado ainda')
    else:
        rel = gerar()
    log.info('link: %s', link(rel) or '(sem endereco publico)')
    if not a.sem_enviar:
        enviar(rel, a.para)


if __name__ == '__main__':
    main()
