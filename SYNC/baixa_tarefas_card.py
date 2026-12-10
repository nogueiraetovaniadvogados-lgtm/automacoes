# -*- coding: utf-8 -*-
"""BAIXA AUTOMATICA DAS TAREFAS QUANDO O CARD DA CONTROLADORIA E CONCLUIDO (Dr. Thiago, 10/12/2026).

"Quando eu jogo o card para concluido, todas as tarefas do prazo tem de baixar sozinhas" (ex.: protocolou o ED,
card em PRAZO CUMPRIDO -> baixam "ED - PRAZO INTERNO" e "ED - PRAZO FATAL").

Card concluido = fase PRAZO CUMPRIDO, MERO EXPEDIENTE ou RENUNCIA do POP Controladoria.
Tarefa ligada ao card, por qualquer destes caminhos:
  - tarefa de card (pop_card_id = card);
  - tarefa da agenda com a marca "Card: <id>" na descricao (criar_tarefa(..., card_id=...));
  - tarefa que a controladoria automatica criou para a publicacao do card (controladoria_etapas x controladoria_cards).

O que baixa: so as tarefas de PRAZO (titulo com "PRAZO INTERNO" ou "PRAZO FATAL") do PROPRIO prazo do card, isto e,
com fatal ate o "Prazo fatal" do card (sem esse campo, o menor fatal entre as tarefas de prazo do card). Em RENUNCIA,
todas as de prazo. Ficam abertas, porque tem hora propria: audiencia e sua cadeia, comunicacao ao cliente
("Informar o cliente"), cobranca de diligencia, pedido de documentos e prazo com fatal posterior ao do card
(ex.: RO num card de ED). Este ultimo nao baixa: vira "CONFERIR: ED protocolado? Se sim, dar baixa - <titulo>",
com a explicacao na descricao (uma vez so; tarefa CONFERIR nunca baixa sozinha). As demais saem no log como MANTIDA.

Uso:
  python SYNC/baixa_tarefas_card.py              baixa o que estiver pronto (agendador: a cada 10 minutos)
  python SYNC/baixa_tarefas_card.py --simular    so mostra o que faria
"""
import argparse
import re
import sqlite3
import sys
import time
from datetime import date, datetime
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / 'INTEGRACOES'))
import infinitum_integration as I  # noqa: E402

I._carregar_env()
DB = RAIZ / 'SISTEMA' / 'backend' / 'sistema_esc.db'
POP = 'Controladoria'
FASES_FINAIS = ('PRAZO CUMPRIDO', 'MERO EXPEDIENTE', 'RENÚNCIA')
RE_PRAZO = re.compile(r'PRAZO\s+(INTERNO|FATAL)', re.I)
RE_FATAL = re.compile(r'(?:\(fatal|PRAZO FATAL)\s+(\d{2})/(\d{2})(?:/(\d{4}))?', re.I)
RE_MARCA = re.compile(r'Card:\s*([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})', re.I)


def log(msg):
    print('%s %s' % (datetime.now().strftime('%d/%m/%Y %H:%M:%S'), msg), flush=True)


def _data(s):
    try:
        return date.fromisoformat(str(s or '')[:10])
    except ValueError:
        return None


def fatal_da_tarefa(t):
    """Fatal lido no titulo ('(fatal 11/12)', 'PRAZO FATAL 11/12'); sem ele, a propria data da tarefa."""
    due = _data(t.get('due_date'))
    m = RE_FATAL.search(t.get('title') or '')
    if not m:
        return due
    ano = int(m.group(3)) if m.group(3) else (due or date.today()).year
    try:
        f = date(ano, int(m.group(2)), int(m.group(1)))
    except ValueError:
        return due
    if due and f < due and not m.group(3):      # interno em dezembro, fatal em janeiro
        f = date(ano + 1, f.month, f.day)
    return f


def tarefas(status='pendente'):
    oid, out = I.org_id(), []
    for pagina in range(1, 400):
        r = I.requisitar('GET', f'organizations/{oid}/tasks',
                         params={'organization_id': oid, 'status': status, 'page': pagina})
        lote = (r or {}).get('data') or []
        if not lote:
            break
        out += [t for t in lote if t.get('status') == status]
    return out


def cards_finais(pop_id):
    out = {}
    for f in I.listar_fases(pop_id):
        if (f.get('name') or '').strip().upper() in FASES_FINAIS:
            for c in I.listar_cards(pop_id, f['id']):
                out[c['id']] = (c, f['name'].strip().upper())
    return out


def vinculos_locais():
    """{tarefa_id: card_id} das tarefas que a controladoria automatica criou para a publicacao do card."""
    try:
        c = sqlite3.connect(str(DB), timeout=30)
        rows = c.execute('SELECT e.card_id, k.card_id FROM controladoria_etapas e '
                         'JOIN controladoria_cards k ON k.intimacao_id = e.intimacao_id '
                         'WHERE e.card_id IS NOT NULL AND k.card_id IS NOT NULL').fetchall()
        c.close()
        return dict(rows)
    except sqlite3.Error as e:
        log('vinculos locais indisponiveis: %s' % e)
        return {}


def _gravar(tarefa, card_id, fase, simular):
    if simular:
        return
    c = sqlite3.connect(str(DB), timeout=30)
    c.execute('CREATE TABLE IF NOT EXISTS controladoria_baixas (tarefa_id TEXT PRIMARY KEY, card_id TEXT, '
              'titulo TEXT, fase TEXT, em REAL)')
    c.execute('INSERT OR REPLACE INTO controladoria_baixas VALUES (?,?,?,?,?)',
              (tarefa['id'], card_id, tarefa.get('title'), fase, time.time()))
    c.commit()
    c.close()


def concluir(t, fase):
    ids = t.get('assignee_ids') or []
    nota = '\n\nBaixada automaticamente em %s: card concluído (%s).' % (datetime.now().strftime('%d/%m/%Y %H:%M'), fase)
    corpo = {'title': t.get('title'), 'description': (t.get('description') or '') + nota, 'status': 'concluida',
             'priority': t.get('priority') or 'medium', 'due_date': t.get('due_date'), 'assignee_ids': ids,
             'assigned_to_id': t.get('assigned_to_id') or (ids[0] if ids else None)}
    I.atualizar_tarefa(t['id'], **{k: v for k, v in corpo.items() if v is not None})


RE_ATO = re.compile(r'\b(ED|EMBARGOS DE DECLARA\w+|AIRR|RR|RO|AI|AP|AGRAVO INTERNO|AGRAVO DE PETI\w+|'
                    r'CONTRARRAZ\w+|R[ÉE]PLICA|MANIFESTA\w+|CONTESTA\w+|IMPUGNA\w+)\b', re.I)
CONFERIR = 'CONFERIR:'


def ato_do_card(card, baixadas):
    """Sigla do ato que o card cumpriu: a das tarefas de prazo baixadas ('ED — PRAZO ...'); senao a do titulo do card."""
    for t in baixadas:
        m = RE_ATO.match((t.get('title') or '').strip())
        if m:
            return m.group(1).upper()
    m = RE_ATO.search(card.get('title') or '')
    if m:
        return 'ED' if m.group(1).upper().startswith('EMBARGOS') else m.group(1).upper()
    return None


def pedir_conferencia(t, ato, fase):
    """Prazo posterior ao do card (ex.: RO num card de ED): nao baixa; vira 'CONFERIR: ED protocolado? Se sim, dar
    baixa' (Dr. Thiago, 10/12/2026). Uma vez so: o titulo passa a comecar por CONFERIR."""
    rotulo = ato or 'o prazo do card'
    titulo = ('%s %s protocolado? Se sim, dar baixa — %s' % (CONFERIR, rotulo, t.get('title') or ''))[:250]
    nota = ('\n\nCONFERIR (%s): o card foi concluído (%s), mas este prazo vence depois do prazo do card. '
            'Confirmar nos autos se %s foi protocolado; se sim, dar baixa nesta tarefa.'
            % (datetime.now().strftime('%d/%m/%Y %H:%M'), fase, rotulo))
    if ato == 'ED':
        nota += (' Os embargos de declaração interrompem o prazo dos demais recursos (art. 1.026 do CPC; '
                 'art. 897-A, § 3º, da CLT): o prazo volta a correr inteiro da publicação da decisão dos embargos.')
    ids = t.get('assignee_ids') or []
    corpo = {'title': titulo, 'description': (t.get('description') or '') + nota, 'status': 'pendente',
             'priority': t.get('priority') or 'medium', 'due_date': t.get('due_date'), 'assignee_ids': ids,
             'assigned_to_id': t.get('assigned_to_id') or (ids[0] if ids else None)}
    I.atualizar_tarefa(t['id'], **{k: v for k, v in corpo.items() if v is not None})
    return titulo


def rodar(simular=False):
    pop = I.achar_pop(POP)
    finais = cards_finais(pop['id'])
    locais = vinculos_locais()
    def card_da(t):
        m = RE_MARCA.search(t.get('description') or '')
        return t.get('pop_card_id') or (m and m.group(1)) or locais.get(t['id'])

    por_card = {}
    for t in tarefas('pendente'):
        if card_da(t) in finais:
            por_card.setdefault(card_da(t), []).append(t)
    concluidas = None          # so carrega se algum card concluido estiver sem "Prazo fatal"

    baixadas = mantidas = 0
    for card_id, lista in por_card.items():
        card, fase = finais[card_id]
        # tarefa ja marcada CONFERIR espera o advogado: nunca baixa sozinha nem entra na conta do prazo do card
        prazos = [t for t in lista if RE_PRAZO.search(t.get('title') or '')
                  and not (t.get('title') or '').startswith(CONFERIR)]
        limite = _data(I.valores_por_rotulo(card).get('Prazo fatal'))
        if not limite and prazos:
            # card sem "Prazo fatal" (feito a mao): o prazo dele e o menor fatal entre TODAS as suas tarefas de prazo,
            # inclusive as ja concluidas (senao, baixado o ED, o RO viraria o "menor" e baixaria junto)
            if concluidas is None:
                concluidas = {}
                for t in tarefas('concluida'):
                    concluidas.setdefault(card_da(t), []).append(t)
            fs = [f for f in (fatal_da_tarefa(t) for t in prazos + [
                c for c in concluidas.get(card_id, []) if RE_PRAZO.search(c.get('title') or '')]) if f]
            limite = min(fs) if fs else None

        def baixa(t):
            f = fatal_da_tarefa(t)
            return t in prazos and (fase == 'RENÚNCIA' or bool(limite and f and f <= limite))
        tarefas_card = lista
        ato = ato_do_card(card, [t for t in tarefas_card if baixa(t)])
        for t in tarefas_card:
            f = fatal_da_tarefa(t)
            if not baixa(t):
                mantidas += 1
                if t in prazos and not (t.get('title') or '').startswith(CONFERIR):
                    # prazo posterior ao do card: pede a conferencia no proprio titulo, uma vez
                    try:
                        novo = ('%s %s protocolado? ... — %s' % (CONFERIR, ato or 'o prazo do card', t.get('title'))
                                if simular else pedir_conferencia(t, ato, fase))
                        log('%s [%s] %s' % ('CONFERIRIA' if simular else 'CONFERIR', fase, novo))
                    except Exception as e:
                        log('ERRO ao pedir conferencia %s: %s' % (t.get('title'), str(e)[:300]))
                else:
                    log('MANTIDA  [%s] %s (fatal %s, card até %s)' % (fase, t.get('title'), f, limite))
                continue
            try:
                if not simular:
                    concluir(t, fase)
                _gravar(t, card_id, fase, simular)
                baixadas += 1
                log('%s [%s] %s' % ('BAIXARIA' if simular else 'BAIXADA ', fase, t.get('title')))
            except Exception as e:
                log('ERRO ao baixar %s: %s' % (t.get('title'), str(e)[:300]))
    log('%d baixada(s), %d mantida(s) em %d card(s) concluido(s)%s'
        % (baixadas, mantidas, len(por_card), ' [simulacao]' if simular else ''))


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--simular', action='store_true')
    rodar(ap.parse_args().simular)
