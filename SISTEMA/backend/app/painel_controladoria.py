# -*- coding: utf-8 -*-
"""Painel da controladoria na Central de Comando (pedido do Dr. Wagner, 07/12/2026).

Uma chamada so, para abrir e ver tudo sem procurar:
  - publicacoes novas (7 dias) e quais ja viraram tarefa (card no POP Controladoria do Infinitum);
  - prazos da semana, com os fatais em ate 2 dias em destaque;
  - processos em segredo de justica aguardando conferencia manual;
  - o que esta atrasado e com quem esta cada coisa.

Fontes: o cache do SYNC (intimacoes pendentes com o motor) e os cards do POP Controladoria no Infinitum, que
sao as tarefas da equipe desde a migracao. So LEITURA: nada e gravado em lugar nenhum.

Ler o Infinitum leva ~40 s (paginas de cards + usuarios): os cards ficam em memoria por CACHE_SEG e sao
relidos numa thread de fundo; a tela recebe na hora o que ja houver (com `infinitum.atualizando`).

Bateria: python -m app.painel_controladoria
"""
import logging
import os
import re
import sys
import threading
import time
import unicodedata
from datetime import date, timedelta
from pathlib import Path

log = logging.getLogger(__name__)

CACHE_SEG = 600
POP_NOME = os.getenv('INFINITUM_POP_TAREFAS') or 'Controladoria'
FASES_FECHADAS = ('PRAZO CUMPRIDO', 'MERO EXPEDIENTE', 'RENUNCIA', 'CONCLU', 'ARQUIV')
_INTEGRACOES = Path(__file__).resolve().parents[3] / 'INTEGRACOES'

_cards = {'em': 0.0, 'dados': None, 'erro': '', 'rodando': False}
_trava = threading.Lock()


def _norm(s):
    s = unicodedata.normalize('NFD', str(s or ''))
    return ''.join(ch for ch in s if unicodedata.category(ch) != 'Mn').upper()


def _digitos(s):
    return re.sub(r'\D', '', str(s or ''))


def _iso(v):
    """'2026-12-08T12:00:00Z', '08/12/2026' ou date -> '2026-12-08' ('' se nao der)."""
    s = str(v or '').strip()
    m = re.match(r'(\d{4})-(\d{2})-(\d{2})', s)
    if m:
        return '-'.join(m.groups())
    m = re.match(r'(\d{2})/(\d{2})/(\d{4})', s)
    if m:
        return '%s-%s-%s' % (m.group(3), m.group(2), m.group(1))
    return ''


# ------------------------------------------------------------------ Infinitum (cards da Controladoria)

def _ler_infinitum():
    """[{id, titulo, fase, fechado, processo, data_pub, fatal, interno, entrega, responsaveis, segredo}]"""
    if str(_INTEGRACOES) not in sys.path:
        sys.path.insert(0, str(_INTEGRACOES))
    import infinitum_integration as I
    import infinitum_dados as D
    pop = I.achar_pop(POP_NOME)
    if not pop:
        raise RuntimeError('quadro "%s" nao existe no Infinitum' % POP_NOME)
    pid = pop['id'] if isinstance(pop, dict) else pop
    fases = {f['id']: f.get('name') or '' for f in I.listar_fases(pid)}
    nomes = {u['id']: u['name'] for u in (D.usuarios() or [])}
    out = []
    for c in I.listar_cards(pid) or []:
        v = I.valores_por_rotulo(c) if c.get('values') else {}
        fase = fases.get(c.get('phase_id')) or ''
        fechado = any(x in _norm(fase) for x in FASES_FECHADAS) or c.get('status') not in (None, 'active')
        donos = c.get('assignee_ids') or ([c['assigned_to']] if c.get('assigned_to') else [])
        titulo = c.get('title') or ''
        out.append({
            'id': c.get('id'), 'titulo': titulo, 'fase': fase, 'fechado': fechado,
            'processo': _digitos(v.get('Número do Processo')) or _digitos((re.search(r'Proc\. ([\d.\-]+)', titulo) or [None, ''])[1]),
            'data_pub': _iso(v.get('Data')),
            'fatal': _iso(v.get('Prazo fatal')), 'interno': _iso(v.get('Prazo interno')), 'entrega': _iso(c.get('due_date')),
            'responsaveis': [nomes.get(u) or 'sem nome' for u in donos],
            'segredo': 'SEGREDO DE JUSTI' in _norm(titulo),
        })
    return out


def _atualizar_cards():
    try:
        dados = _ler_infinitum()
        _cards.update(dados=dados, em=time.time(), erro='')
    except Exception as e:
        log.warning('painel controladoria (Infinitum): %s', e)
        _cards.update(erro=str(e)[:200], em=time.time())
    finally:
        _cards['rodando'] = False


def cards(esperar=False):
    """Os cards em cache; dispara a releitura em fundo quando vencidos. esperar=True le na hora se vazio."""
    with _trava:
        vencido = time.time() - _cards['em'] > CACHE_SEG
        if vencido and not _cards['rodando']:
            _cards['rodando'] = True
            if esperar and _cards['dados'] is None:
                rodar_ja = True
            else:
                rodar_ja = False
                threading.Thread(target=_atualizar_cards, daemon=True, name='painel-ctrl').start()
        else:
            rodar_ja = False
    if rodar_ja:
        _atualizar_cards()
    return _cards['dados'], _cards['erro'], _cards['rodando'], _cards['em']


# ------------------------------------------------------------------ montagem

def montar(intims, lista_cards, hoje=None, dias_novas=7, dias_semana=7, dias_fatal=2):
    """Junta as intimacoes pendentes (cache do SYNC, com o motor) e os cards. Funcao pura (testavel)."""
    hoje = hoje or date.today()
    h = hoje.isoformat()
    lim_novas = (hoje - timedelta(days=dias_novas)).isoformat()
    lim_semana = (hoje + timedelta(days=dias_semana)).isoformat()
    lim_fatal = (hoje + timedelta(days=dias_fatal)).isoformat()
    lista_cards = lista_cards or []

    por_pub, por_proc = {}, {}
    for c in lista_cards:
        if c['processo']:
            por_proc.setdefault(c['processo'], []).append(c)
            if c['data_pub']:
                por_pub[(c['processo'], c['data_pub'])] = c

    def card_da(it):
        num = _digitos(it.get('processo'))
        c = por_pub.get((num, str(it.get('data') or '')[:10]))
        return c

    def resumo_card(c):
        return {'id': c['id'], 'fase': c['fase'], 'fechado': c['fechado'], 'responsaveis': c['responsaveis'],
                'titulo': c['titulo']} if c else None

    # 1. publicacoes novas e se viraram tarefa
    novas = []
    for it in intims or []:
        chegou = str(it.get('capturado_em') or it.get('data') or '')[:10]
        if chegou < lim_novas:
            continue
        m = it.get('motor') or {}
        c = card_da(it)
        novas.append({'id': it.get('id'), 'processo': it.get('processo'), 'tribunal': it.get('tribunal'),
                      'data': str(it.get('data') or '')[:10], 'chegou': chegou,
                      'ato': m.get('ato') or it.get('tipo_comunicacao') or 'Intimação',
                      'vencimento': m.get('vencimento'), 'segredo': bool(m.get('segredo')), 'card': resumo_card(c)})
    novas.sort(key=lambda x: (x['chegou'], x['data']), reverse=True)

    # 2. prazos da semana (cards abertos com prazo fatal ate +7 dias, vencidos inclusive) e os fatais
    abertos = [c for c in lista_cards if not c['fechado']]
    prazos = []
    for c in abertos:
        if c['fatal'] and c['fatal'] <= lim_semana:
            prazos.append({'processo': c['processo'], 'titulo': c['titulo'], 'fatal': c['fatal'], 'interno': c['interno'],
                           'fase': c['fase'], 'responsaveis': c['responsaveis'], 'card_id': c['id'],
                           'vencido': c['fatal'] < h, 'fatal_proximo': h <= c['fatal'] <= lim_fatal})
    prazos.sort(key=lambda x: x['fatal'])

    # 3. segredo de justica aguardando conferencia: publicacao pendente marcada pelo motor + cards abertos marcados
    segredo, vistos = [], set()
    for it in intims or []:
        sg = (it.get('motor') or {}).get('segredo')
        if not sg:
            continue
        c = card_da(it)
        if c and c['fechado']:
            continue
        vistos.add((c or {}).get('id'))
        segredo.append({'processo': it.get('processo'), 'tribunal': it.get('tribunal'),
                        'data': str(it.get('data') or '')[:10], 'sem_acesso': bool(sg.get('sem_acesso')),
                        'link': sg.get('link') or '', 'card': resumo_card(c),
                        'conferir_ate': (c or {}).get('entrega') or (c or {}).get('interno') or ''})
    for c in abertos:
        if c['segredo'] and c['id'] not in vistos:
            segredo.append({'processo': c['processo'], 'tribunal': '', 'data': c['data_pub'], 'sem_acesso': True,
                            'link': '', 'card': resumo_card(c), 'conferir_ate': c['entrega'] or c['interno']})
    segredo.sort(key=lambda x: x['data'] or '', reverse=True)          # mais recentes primeiro
    segredo.sort(key=lambda x: not x['sem_acesso'])                       # sem acesso aos autos no topo

    # 4. atrasados (data de trabalho vencida: prazo interno, senao a entrega do card, senao o fatal) e com quem
    atrasados, por_resp, carga = [], {}, {}
    for c in abertos:
        for r in c['responsaveis'] or ['sem responsável']:
            carga[r] = carga.get(r, 0) + 1
        quando = c['interno'] or c['entrega'] or c['fatal']
        if quando and quando < h:
            atrasados.append({'processo': c['processo'], 'titulo': c['titulo'], 'fase': c['fase'], 'desde': quando,
                              'fatal': c['fatal'], 'responsaveis': c['responsaveis'], 'card_id': c['id'],
                              'dias': (hoje - date.fromisoformat(quando)).days})
            for r in c['responsaveis'] or ['sem responsável']:
                por_resp[r] = por_resp.get(r, 0) + 1
    atrasados.sort(key=lambda x: x['desde'])

    def ranking(d):
        return [{'k': k, 'v': v} for k, v in sorted(d.items(), key=lambda kv: (-kv[1], kv[0]))]

    return {
        'hoje': h,
        'resumo': {
            'novas': len(novas), 'novas_com_card': sum(1 for n in novas if n['card']),
            'novas_sem_card': sum(1 for n in novas if not n['card']),
            'prazos_semana': len([p for p in prazos if not p['vencido']]),
            'fatais_proximos': sum(1 for p in prazos if p['fatal_proximo']),
            'fatais_vencidos': sum(1 for p in prazos if p['vencido']),
            'segredo': len(segredo), 'atrasados': len(atrasados), 'cards_abertos': len(abertos),
        },
        'novas': novas[:150], 'prazos': prazos, 'segredo': segredo, 'atrasados': atrasados,
        'atrasados_por_responsavel': ranking(por_resp), 'carga_por_responsavel': ranking(carga),
    }


def _bateria():
    ok = True

    def caso(nome, cond):
        nonlocal ok
        ok = ok and bool(cond)
        print('%s %s' % ('OK  ' if cond else 'FALHA', nome))

    hoje = date(2026, 12, 7)
    card = lambda **k: dict({'id': 'c', 'titulo': 'X | Proc. 1', 'fase': '1. Publicações', 'fechado': False,
                             'processo': '10227774820268260002', 'data_pub': '2026-12-03', 'fatal': '', 'interno': '',
                             'entrega': '', 'responsaveis': ['Evania'], 'segredo': False}, **k)
    intims = [
        {'id': 1, 'processo': '1022777-48.2026.8.26.0002', 'data': '2026-12-03', 'capturado_em': '2026-12-04',
         'motor': {'ato': 'PROCESSO SIGILOSO', 'segredo': {'sem_acesso': True, 'link': 'https://esaj'}}},
        {'id': 2, 'processo': '0000001-00.2026.8.26.0001', 'data': '2026-12-05', 'capturado_em': '2026-12-05', 'motor': {}},
        {'id': 3, 'processo': '0000002-00.2026.8.26.0001', 'data': '2026-10-01', 'capturado_em': '2026-10-01', 'motor': {}},
    ]
    cs = [card(id='a', entrega='2026-12-08'),
          card(id='b', processo='999', data_pub='', fatal='2026-12-08', interno='2026-12-04', responsaveis=['Thiago']),
          card(id='c', processo='998', data_pub='', fatal='2026-12-20'),
          card(id='d', processo='997', data_pub='', fatal='2026-12-01', fechado=True),
          card(id='e', processo='996', data_pub='', titulo='SEGREDO DE JUSTIÇA — conferir nos autos | Y', segredo=True,
               entrega='2026-12-05')]
    r = montar(intims, cs, hoje)
    caso('novas so dos ultimos 7 dias', [n['id'] for n in r['novas']] == [2, 1])
    caso('publicacao com card = virou tarefa', r['novas'][1]['card']['id'] == 'a' and r['novas'][0]['card'] is None)
    caso('prazo da semana com fatal proximo', [p['card_id'] for p in r['prazos']] == ['b'] and r['prazos'][0]['fatal_proximo'])
    caso('card fechado nao entra', all(p['card_id'] != 'd' for p in r['prazos']))
    caso('segredo: publicacao + card marcado', sorted(s['card']['id'] for s in r['segredo']) == ['a', 'e'])
    caso('atrasados pelo prazo interno e pela entrega', sorted(a['card_id'] for a in r['atrasados']) == ['b', 'e'])
    caso('com quem esta', {x['k']: x['v'] for x in r['atrasados_por_responsavel']} == {'Thiago': 1, 'Evania': 1})
    caso('sem cards nao quebra', montar(intims, None, hoje)['resumo']['novas_sem_card'] == 2)
    print('TUDO OK' if ok else 'HA FALHAS')
    return ok


if __name__ == '__main__':
    _bateria()
