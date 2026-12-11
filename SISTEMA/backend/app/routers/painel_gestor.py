# -*- coding: utf-8 -*-
"""Painel do Gestor ao vivo (07/12/2026): atividade real dos robos e agentes + pedidos aos agentes.
Logica em app/painel_gestor.py; a tela e frontend/dist/painel-gestor.html."""
import asyncio

from fastapi import APIRouter, Body, Depends, HTTPException

from ..database import Usuario
from ..deps import usuario_atual
from .. import painel_gestor as PG

router = APIRouter(prefix='/api/painel-gestor', tags=['painel-gestor'])


def _intims():
    from .controladoria import cache_get
    return (cache_get('intimacoes') or {}).get('intimacoes') or []


def _quem(user):
    return getattr(user, 'nome', None) or getattr(user, 'email', None) or 'equipe'


@router.get('/estado')
async def estado(user: Usuario = Depends(usuario_atual)):
    """Robos (Agendador), eventos reais das ultimas 48 h, quem esta ocupado e os pedidos recentes."""
    PG.garantir_worker()
    return await asyncio.to_thread(PG.estado)


FASES_PECA = ('ELABORA', 'REVIS')        # fases do POP Controladoria em que a peca esta sendo feita/revisada


def _norm(s):
    import unicodedata
    s = unicodedata.normalize('NFKD', str(s or '')).encode('ascii', 'ignore').decode()
    return ' '.join(s.upper().split())


def _e_de(nome_usuario, responsaveis):
    """O card e da pessoa se todas as palavras do nome dela aparecem num dos responsaveis
    ('Wagner' casa com 'Wagner Nogueira')."""
    partes = _norm(nome_usuario).split()
    if not partes:
        return False
    return any(all(p in _norm(r).split() for p in partes) for r in responsaveis or [])


def _central(intims, quem):
    """Tudo o que o painel novo mostra numa chamada (11/12/2026): controladoria (SYNC + cards do Infinitum),
    as tarefas da pessoa (cards abertos em que ela e responsavel) e a esteira de pecas (Elaboracao/Revisao).
    So leitura."""
    from .. import painel_controladoria as PC
    lista, erro, _, em = PC.cards(esperar=True)
    d = PC.montar(intims, lista)
    abertos = [c for c in (lista or []) if not c['fechado']]
    h = d['hoje']

    def item(c):
        quando = c['interno'] or c['entrega'] or c['fatal']
        return {'card_id': c['id'], 'titulo': c['titulo'], 'fase': c['fase'], 'processo': c['processo'],
                'fatal': c['fatal'], 'interno': c['interno'], 'entrega': c['entrega'], 'quando': quando,
                'atrasado': bool(quando and quando < h), 'responsaveis': c['responsaveis'], 'segredo': c['segredo']}

    ordem = lambda x: (x['quando'] or '9999', x['titulo'])
    pessoas = sorted({r for c in abertos for r in (c['responsaveis'] or []) if r and r != 'sem nome'})
    minhas = sorted((item(c) for c in abertos if _e_de(quem, c['responsaveis'])), key=ordem)
    por_pessoa = {p: sorted((item(c) for c in abertos if p in (c['responsaveis'] or [])), key=ordem) for p in pessoas}
    pecas = sorted((item(c) for c in abertos if any(f in _norm(c['fase']) for f in FASES_PECA)), key=ordem)
    d.update({'infinitum': {'carregado': lista is not None, 'erro': erro, 'lido_em': em or None},
              'minhas': minhas, 'pessoas': pessoas, 'por_pessoa': por_pessoa, 'pecas': pecas})
    return d


@router.get('/central')
async def central(user: Usuario = Depends(usuario_atual)):
    return await asyncio.to_thread(_central, _intims(), getattr(user, 'nome', '') or '')


def _processos():
    """Carteira cruzada (11/12/2026): cadastro de processos do Infinitum (cache local, base da migracao)
    x carteira monitorada no SYNC (intimacoes abertas, proximo prazo) x cards abertos da Controladoria."""
    import json
    import re
    from pathlib import Path
    from .. import painel_controladoria as PC
    from .processos_carteira import _carteira_bruta
    dig = lambda s: re.sub(r'\D', '', str(s or ''))
    import sys
    from datetime import date, timedelta
    raiz = Path(__file__).resolve().parents[4]
    regs, lido_em = None, None
    try:                                   # rele do Infinitum quando o cache passa de 1 hora
        if str(raiz / 'INTEGRACOES') not in sys.path:
            sys.path.insert(0, str(raiz / 'INTEGRACOES'))
        import infinitum_dados as ID
        regs = ID.registros('Processos', max_min=60)
        lido_em = (ID._mem.get('Processos') or {}).get('em')
    except Exception:
        regs = None
    if not regs:                           # sem internet/Infinitum: fica com o que esta no disco
        try:
            cache = json.loads((raiz / 'config' / 'cache_infinitum' / 'processos.json').read_text(encoding='utf-8'))
            regs, lido_em = cache.get('regs') or [], cache.get('em')
        except Exception:
            regs = []
    sync = {dig(c.get('numero')): c for c in (_carteira_bruta().get('cards') or [])}
    um_ano = (date.today() - timedelta(days=365)).isoformat()
    lista, *_ = PC.cards(esperar=True)
    cards = {}
    for c in lista or []:
        if not c['fechado'] and c['processo']:
            cards.setdefault(dig(c['processo']), []).append(c)

    def clientes(v):
        try:
            return ', '.join(x.get('title', '') for x in json.loads(v or '[]'))
        except Exception:
            return str(v or '')

    itens, vistos = [], set()
    for r in regs:
        n = dig(r.get('numero_do_processo'))
        s, cs = sync.get(n) or {}, cards.get(n) or []
        vistos.add(n)
        pz = s.get('proximo_prazo') or {}
        itens.append({'numero': r.get('numero_do_processo') or '', 'cliente': clientes(r.get('cliente')),
                      'area': r.get('area_do_direito') or '', 'tipo': r.get('tipo_de_acao') or '',
                      'fase': r.get('fase') or '', 'status': r.get('status_do_processo') or '',
                      'tribunal': r.get('tribunal') or s.get('tribunal') or '', 'no_sync': bool(s),
                      'intimacoes_abertas': s.get('intimacoes_abertas') or 0, 'proximo_prazo': pz.get('data') or '',
                      'proximo_ato': pz.get('ato') or '', 'cards_abertos': len(cs),
                      'adversa': s.get('polo_passivo') or '', 'segredo': bool(s.get('sigiloso'))})
    # monitorados no SYNC e sem cadastro no Infinitum. "recente" = intimacao aberta ou andamento no ultimo ano;
    # o resto e caso antigo, agravo/precatoria (numero proprio do tribunal) etc.
    so_sync = []
    for n, s in sync.items():
        if not n or n in vistos or s.get('baixado'):
            continue
        ult = str(s.get('ultimo_andamento') or '')[:10]
        so_sync.append({'numero': s.get('numero'), 'tribunal': s.get('tribunal'), 'classe': s.get('classe'),
                        'polo_ativo': s.get('polo_ativo'), 'polo_passivo': s.get('polo_passivo'),
                        'intimacoes_abertas': s.get('intimacoes_abertas') or 0, 'ultimo_andamento': ult,
                        'recente': bool(s.get('intimacoes_abertas') or ult >= um_ano)})
    so_sync.sort(key=lambda x: x['ultimo_andamento'] or '', reverse=True)
    so_sync.sort(key=lambda x: not x['recente'])
    conta = lambda k: sorted(((v, sum(1 for i in itens if i[k] == v)) for v in {i[k] for i in itens}),
                             key=lambda x: -x[1])
    return {'lido_em': lido_em, 'total': len(itens), 'itens': itens,
            'ativos': sum(1 for i in itens if (i['status'] or '').lower() == 'ativo'),
            'no_sync': sum(1 for i in itens if i['no_sync']), 'com_card': sum(1 for i in itens if i['cards_abertos']),
            'por_area': conta('area'), 'por_fase': conta('fase'), 'por_status': conta('status'),
            'so_no_sync': so_sync, 'so_no_sync_recentes': sum(1 for x in so_sync if x['recente']),
            'sem_numero': sum(1 for i in itens if len(dig(i['numero'])) != 20)}


@router.get('/processos')
async def processos(user: Usuario = Depends(usuario_atual)):
    return await asyncio.to_thread(_processos)


@router.get('/fin-status')
async def fin_status(user: Usuario = Depends(usuario_atual)):
    """Quando o financeiro foi lido do ADVBOX pela ultima vez."""
    import sqlite3
    from ..routers.fin import _con
    def ler():
        c = _con()
        try:
            r = c.execute('SELECT fim, por, lidos, novos, alterados, erro FROM fin_importacoes ORDER BY id DESC LIMIT 1').fetchone()
            return dict(zip(('em', 'por', 'lidos', 'novos', 'alterados', 'erro'), r)) if r else {}
        except sqlite3.Error:
            return {}
        finally:
            c.close()
    return await asyncio.to_thread(ler)


@router.get('/mesa-juridico')
async def mesa_juridico(user: Usuario = Depends(usuario_atual)):
    itens = await asyncio.to_thread(PG.mesa_juridico, _intims())
    rb = await asyncio.to_thread(PG.robos)
    return {'itens': itens, 'producao_nesta_maquina': rb['pecas']['instalado']}


@router.post('/peca')
async def pedir_peca(dados: dict = Body(...), user: Usuario = Depends(usuario_atual)):
    try:
        return await asyncio.to_thread(PG.pedir_peca, _intims(), dados.get('intimacao_id'), _quem(user))
    except ValueError as e:
        raise HTTPException(409, str(e))


@router.post('/pedidos')
async def criar_pedido(dados: dict = Body(...), user: Usuario = Depends(usuario_atual)):
    try:
        return await asyncio.to_thread(PG.criar_pedido, dados.get('tipo'), dados.get('entrada') or {}, _quem(user))
    except ValueError as e:
        raise HTTPException(400, str(e))
