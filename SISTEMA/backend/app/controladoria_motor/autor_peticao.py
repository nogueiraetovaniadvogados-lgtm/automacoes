# -*- coding: utf-8 -*-
"""Quem fez o pedido que gerou o despacho (Dr. Thiago, 26/11/2026).

Antes de concluir uma "ciencia pura", olhamos a ultima peticao juntada nos autos antes da publicacao. Se o despacho
responde a pedido do ESCRITORIO, vai para conferencia humana: alguem confere se o que pedimos foi atendido. Resposta a
pedido da parte contraria (ex.: inventario 0012324-18.2011.8.26.0008, pedido do advogado da herdeira adversa) segue
como ciencia.

quem_peticionou(processo, disponibilizacao) -> {'autor': 'nosso'|'outro'|'desconhecido', 'assinatura', 'data', 'doc'}
"""
import logging
import os
import re
import unicodedata
from datetime import date, timedelta

log = logging.getLogger('autor_peticao')

JANELA_DIAS = 60     # peticao mais antiga que isso nao e a que o despacho respondeu
_OABS_PADRAO = '299424,258002,419112'                  # Thiago Tovani, Wagner Nogueira, Joao Guilherme
_MARCA = re.compile(r'nogueira\s*(?:&|e)\s*tovani', re.I)
_OAB_NO_TEXTO = re.compile(r'oab\s*/?\s*[a-z]{2}\s*(?:n[º°o.]*\s*)?([0-9][0-9.]{3,8})|([0-9]{2,3}\.?[0-9]{3})\s*/?\s*(?:oab)?', re.I)


def _sem_acento(t):
    return unicodedata.normalize('NFKD', str(t or '')).encode('ascii', 'ignore').decode()


def _nossas_oabs():
    v = os.environ.get('CONTROLADORIA_NOSSAS_OABS') or _OABS_PADRAO
    return {re.sub(r'\D', '', x) for x in v.split(',') if re.sub(r'\D', '', x)}


def eh_nossa(texto):
    t = _sem_acento(texto).lower()
    if _MARCA.search(t):
        return True
    digitos = {re.sub(r'\D', '', m.group(1) or m.group(2) or '') for m in _OAB_NO_TEXTO.finditer(t)}
    return bool(digitos & _nossas_oabs())


def _assinatura(texto):
    """Primeira linha que parece cabecalho/assinatura de advogado, para o motivo."""
    linhas = [l.strip() for l in str(texto or '').splitlines()[:40]]
    for i, l in enumerate(linhas):
        if re.search(r'OAB|advocacia|advogad', l, re.I) and 3 < len(l) < 120:
            antes = linhas[i - 1] if i and 3 < len(linhas[i - 1]) < 60 else ''
            return (antes + ' - ' + l) if antes else l
    for linha in str(texto or '').splitlines()[:5]:
        if linha.strip():
            return linha.strip()[:100]
    return ''


def quem_peticionou(processo, disponibilizacao):
    vazio = {'autor': 'desconhecido', 'assinatura': '', 'data': None, 'doc': None}
    try:
        import sys
        from pathlib import Path
        integ = str(Path(__file__).resolve().parents[4] / 'INTEGRACOES')
        if integ not in sys.path:
            sys.path.insert(0, integ)
        import sync_integration as S
    except Exception:
        return vazio
    try:
        disp = date.fromisoformat(str(disponibilizacao)[:10])
    except ValueError:
        return vazio
    try:
        itens = (S.autos(processo) or {}).get('autos') or []
    except Exception as e:
        log.warning('autos de %s: %s', processo, e)
        return vazio
    peticoes = []
    for x in itens:
        if x.get('tipo') != 'documento' or not x.get('tem_markdown'):
            continue
        if 'PETI' not in _sem_acento(x.get('tipo_documento') or x.get('nome')).upper():
            continue
        try:
            d = date.fromisoformat(str(x.get('data'))[:10])
        except ValueError:
            continue
        if disp - timedelta(days=JANELA_DIAS) <= d <= disp:
            peticoes.append((d, x))
    if not peticoes:
        return vazio
    d, doc = max(peticoes, key=lambda p: (p[0], str(p[1].get('data'))))
    try:
        texto = S.documento_texto(doc.get('id'))
    except Exception as e:
        log.warning('texto do documento %s: %s', doc.get('id'), e)
        return vazio
    if not texto:
        return vazio
    return {'autor': 'nosso' if eh_nossa(texto) else 'outro', 'assinatura': _assinatura(texto),
            'data': d.isoformat(), 'doc': doc.get('id')}
