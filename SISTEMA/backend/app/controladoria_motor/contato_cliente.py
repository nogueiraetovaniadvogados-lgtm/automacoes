# -*- coding: utf-8 -*-
"""Tarefa ADMINISTRATIVA de contato com o cliente (a equipe, 25/11/2026).

Para um prazo NOSSO que depende de algo do cliente (comprovante, documento, autorizacao de guia,
testemunhas), alguem da equipe precisa pedir isso a empresa no mesmo dia: a empresa demora, e sem
o pedido o advogado nao faz o prazo. O que pedir vem de contato_cliente.json (editavel).

pedido(motor, texto) -> {'pedir', 'por_que', 'origem'} ou None.
"""
import json
import re
import unicodedata
from pathlib import Path

_ARQ = Path(__file__).resolve().parent / 'contato_cliente.json'


def _cfg():
    try:
        return json.loads(_ARQ.read_text(encoding='utf-8'))
    except Exception:
        return {'regras': [], 'atos': {}}


def _sem_acento(s):
    return unicodedata.normalize('NFKD', str(s or '')).encode('ascii', 'ignore').decode().lower()


def pedido(m, texto=''):
    """So prazo NOSSO, sem sigilo. A regra de texto refina o pedido do ato; ato fora do catalogo so
    gera pedido quando o texto casa uma regra (ex.: 'junte os documentos')."""
    m = m or {}
    if m.get('titularidade') != 'NOSSO' or m.get('sigiloso') or m.get('teor_fora_do_djen'):
        return None
    cfg = _cfg()
    t = _sem_acento(texto)
    for r in cfg.get('regras') or []:
        if r.get('trilhas') and m.get('trilha') not in r['trilhas']:
            continue        # em recurso/peca a frase costuma narrar o que a OUTRA parte juntou
        try:
            if re.search(r['se'], t):
                return {'pedir': r['pedir'], 'por_que': r.get('por_que') or '', 'origem': 'texto'}
        except re.error:
            continue
    a = (cfg.get('atos') or {}).get(m.get('ato') or '')
    if a:
        return {'pedir': a['pedir'], 'por_que': a.get('por_que') or '', 'origem': 'ato'}
    return None
