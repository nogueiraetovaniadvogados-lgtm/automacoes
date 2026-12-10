# -*- coding: utf-8 -*-
"""Despacho inicial: regra do Dr. Thiago (10/12/2026, caso Maria dos Prazeres, 1022777-48.2026.8.26.0002).

"Quero que o advogado da causa analise ele mesmo esse tipo de despacho. Adote como regra para despacho inicial:
analise dos prazos explicitos do despacho mas sempre marcar um prazo de 'Eventual manifestacao' de 5 dias. Entao o
card da publicacao vai para revisao, com a sua analise de 'Nada a fazer', com as devidas justificativas. O
responsavel e o [advogado da causa]."

O motor nunca fecha despacho inicial como ciencia. Quando reconhece um, a controladoria automatica:
  - marca o prazo de EVENTUAL MANIFESTACAO de 5 dias uteis da publicacao (art. 218, par. 3, do CPC), com o interno
    na folga padrao do escritorio (2 dias uteis antes); se o interno ja passou, ele fica em hoje. Nao e interno
    menor: e o D-2 que ja teria vencido (Dr. Thiago, 10/12/2026). Se o despacho der prazo nosso mais curto, vale ele;
  - sem prazo nosso no despacho (N/F): card em 4. Revisao com a analise "NADA A FAZER (a confirmar)" e as
    justificativas;
  - com prazo nosso explicito (CABE MANIFESTACAO): avisa no card e no relatorio e poe a peticao na fila da producao
    (controladoria_pecas); o card segue para 3. Elaboracao e a producao o leva a Revisao com a peca pronta;
  - poe como responsavel so o advogado da causa (trabalhista: Thiago; civel/federal: Joao Guilherme);
  - nao trata a intimacao no SYNC: quem conclui e o advogado.

Como reconhece (tudo junto):
  1. o ato e generico (manifestacao generica, sigilo, ciencia, pesquisa, decisao sem teor) e o processo e de 1o grau
     (origem diferente de 0000); ato com prazo e peca proprios (contestacao, emenda...) segue o caminho normal;
  2. e a PRIMEIRA publicacao do processo que a controladoria ve (nenhuma outra intimacao do mesmo processo, de data
     anterior, no log da controladoria automatica nem nos cards);
  3. o processo e recente (ano do CNJ igual ou um antes do ano da publicacao);
  4. o texto tem marca de despacho inicial (cite-se, gratuidade, recebo a inicial, emenda a inicial, audiencia do
     art. 334...) OU o teor nao veio (sigilo / fora do DJEN), caso em que basta o processo ser do proprio ano.
"""
from __future__ import annotations

import re
import unicodedata
from datetime import date

DIAS = 5
ROTULO = 'EVENTUAL MANIFESTAÇÃO'

_MARCAS = (
    'cite-se', 'cite se', 'citem-se', 'citacao do re', 'citacao da re', 'citacao dos re', 'proceda-se a citacao',
    'expeca-se carta de citacao', 'expeca-se mandado de citacao', 'cite o re', 'cite a re',
    'gratuidade', 'justica gratuita', 'assistencia judiciaria',
    'recebo a inicial', 'recebo a peticao inicial', 'emende a inicial', 'emenda a inicial', 'emendar a inicial',
    'emende a peticao inicial', 'audiencia de conciliacao', 'art. 334', 'artigo 334', 'processe-se',
    'segredo de justica', 'tutela de urgencia', 'tutela provisoria', 'pesquisas de praxe', 'pesquisa de endereco',
)
# so atos genericos (sem prazo/peca propria): contestacao, emenda, especificacao de provas etc. seguem o caminho
# normal do motor, com cadeia e peca (simulacao de 10/12/2026: 1020404-44 era citacao para CONTESTAR)
ATOS_GENERICOS = {'MANIFESTACAO GENERICA', 'PROCESSO SIGILOSO', 'DECISAO SEM TEOR NO DJEN', 'CIENCIA / MERO EXPEDIENTE',
                  'PESQUISA INFOJUD', 'DESPACHO', 'DECISAO', ''}
_NAO_INICIAL = ('SENTEN', 'ACORD', 'PAUTA', 'AUDIENCIA', 'RECURSO', 'EMBARGOS', 'CONTRARRAZ', 'APELA', 'AGRAVO',
                'TRANSITO', 'ALVARA', 'CALCULO', 'LIQUIDA', 'PENHORA', 'BLOQUEIO', 'EXECU', 'CUMPRIMENTO')


def _norm(s):
    s = unicodedata.normalize('NFKD', str(s or '')).encode('ascii', 'ignore').decode()
    return re.sub(r'\s+', ' ', s).lower()


def _ano_cnj(numero):
    d = re.sub(r'\D', '', str(numero or ''))
    return int(d[9:13]) if len(d) == 20 else None


def primeira_publicacao(con, it):
    """True quando a controladoria nunca processou outra intimacao deste processo ANTES da data desta publicacao
    (as copias da mesma publicacao, uma por advogado, sao processadas no dia ou depois e nao contam)."""
    proc, iid = it.get('processo'), it.get('id')
    if not proc:
        return False
    try:
        r = con.execute('SELECT COUNT(*) FROM controladoria_auto_log WHERE processo=? AND intimacao_id != ? '
                        'AND em < ?', (proc, iid, _ts_da_data(it.get('data')))).fetchone()
        if r and r[0]:
            return False
    except Exception:
        pass
    return True


def _ts_da_data(d):
    try:
        from datetime import datetime
        return datetime.strptime(str(d)[:10], '%Y-%m-%d').timestamp()
    except Exception:
        return 9e12


def reconhecer(con, it, m, fila=None):
    """(True, motivo) quando a publicacao e despacho inicial; (False, '') caso contrario. Nunca grava nada."""
    ato = str((m or {}).get('ato') or '').upper()
    if ato not in ATOS_GENERICOS or any(k in ato for k in _NAO_INICIAL):
        return False, ''
    proc = it.get('processo') or ''
    d = re.sub(r'\D', '', proc)
    if len(d) == 20 and d[16:] == '0000':
        return False, ''          # origem 0000 = o proprio tribunal (recurso/originario de 2o grau), nao 1o grau
    data = str(it.get('data') or '')[:10]
    ano_pub = int(data[:4]) if re.match(r'\d{4}', data) else date.today().year
    ano = _ano_cnj(proc)
    if not ano or ano < ano_pub - 1:
        return False, ''
    # outra publicacao do mesmo processo, de data anterior, na fila atual: nao e a primeira
    for o in fila or []:
        if o.get('processo') == proc and o.get('id') != it.get('id') and str(o.get('data') or '')[:10] < data:
            return False, ''
    if not primeira_publicacao(con, it):
        return False, ''
    texto = _norm('%s %s %s' % (it.get('texto') or '', it.get('resumo') or '',
                                ((m or {}).get('teor_autos') or {}).get('resumo') if isinstance((m or {}).get('teor_autos'), dict) else ''))
    marcas = [k for k in _MARCAS if k in texto]
    if marcas:
        return True, 'primeira publicação do processo, com marca de despacho inicial (%s)' % ', '.join(marcas[:4])
    sem_teor = (m or {}).get('sigiloso') or (m or {}).get('teor_fora_do_djen') or 'sigilos' in texto
    if sem_teor and ano >= ano_pub:
        return True, 'primeira publicação de processo distribuído neste ano, com teor fora do DJEN (sigilo)'
    return False, ''


def prazos(it, m, hoje=None):
    """{'fatal','interno','dias','explicito','cabe'}: 5 dias uteis da publicacao, interno na folga padrao (D-2) e,
    se ja passou, hoje. Se o motor achou prazo NOSSO no proprio despacho, cabe manifestacao (e o mais curto vale)."""
    from app.controladoria_motor import motor_prazos as MP
    hoje = hoje or date.today()
    r = MP.calcular_prazo(str(it.get('data') or '')[:10], DIAS, 'uteis', it.get('tribunal') or '', it.get('orgao') or '')
    fatal, interno = r.get('vencimento'), r.get('prazo_fatal_interno')
    explicito = None
    if (m or {}).get('titularidade') == 'NOSSO' and (m or {}).get('vencimento') and \
            not ((m or {}).get('conferencia') or {}).get('condicao'):
        explicito = {'ato': m.get('ato'), 'fatal': m['vencimento'], 'interno': m.get('prazo_fatal_interno')}
        if fatal and str(m['vencimento']) < fatal:
            fatal, interno = m['vencimento'], m.get('prazo_fatal_interno') or interno
    if interno and interno < hoje.isoformat():
        interno = min(hoje.isoformat(), fatal) if fatal else hoje.isoformat()
    return {'fatal': fatal, 'interno': interno, 'dias': DIAS, 'explicito': explicito, 'cabe': bool(explicito),
            'publicacao': r.get('publicacao'), 'avisos': r.get('avisos') or []}


def analise(it, m, motivo, pz):
    """Linhas da analise do card: NADA A FAZER, com as justificativas."""
    def br(d):
        d = str(d or '')[:10]
        return '%s/%s/%s' % (d[8:10], d[5:7], d[:4]) if re.match(r'\d{4}-\d{2}-\d{2}', d) else '-'
    ex = pz.get('explicito')
    if ex:
        linhas = [
            'DESPACHO INICIAL — ANÁLISE DA CONTROLADORIA: CABE MANIFESTAÇÃO (%s, fatal %s). A petição foi posta na '
            'fila da produção e o card vai à Revisão com ela pronta.' % (ex['ato'], br(ex['fatal'])),
            'Por que é despacho inicial: %s.' % motivo,
            'Publicação: %s | PRAZO FATAL: %s | PRAZO INTERNO: %s.' % (br(pz.get('publicacao')), br(pz.get('fatal')),
                                                                      br(pz.get('interno'))),
            'O advogado confere também: (1) se todos os pedidos da inicial foram apreciados; (2) se convém avisar o '
            'cliente ou cobrar diligência.',
        ]
        if m.get('sigiloso') or m.get('teor_fora_do_djen'):
            linhas.append('ATENÇÃO: teor fora do DJEN (sigilo). Ler o despacho nos autos.')
        resumo = str(it.get('resumo') or it.get('texto') or '').strip()
        if resumo:
            linhas.append('Resumo da publicação: %s' % resumo[:700])
        return linhas
    linhas = [
        'DESPACHO INICIAL — ANÁLISE DA CONTROLADORIA: NADA A FAZER (a confirmar pelo advogado da causa, que decide).',
        'Por que é despacho inicial: %s.' % motivo,
        'Prazos explícitos do despacho: nenhum prazo para nós identificado.',
        'Regra do escritório (Dr. Thiago, 10/12/2026): todo despacho inicial ganha prazo de %s de %d dias úteis da '
        'publicação (art. 218, § 3º, do CPC) e vai para Revisão com o advogado da causa.' % (ROTULO, DIAS),
        'Publicação: %s | PRAZO FATAL: %s | PRAZO INTERNO: %s.' % (br(pz.get('publicacao')), br(pz.get('fatal')),
                                                                  br(pz.get('interno'))),
        'Justificativa do "nada a fazer": nenhum prazo nosso aberto pelo despacho; as providências determinadas '
        '(citação, pesquisas, gratuidade etc.) ficam a cargo do juízo/serventia.',
        'O advogado confere: (1) se todos os pedidos da inicial foram apreciados (gratuidade, tutela, sigilo, '
        'pesquisas, audiência); (2) se cabe manifestação, emenda ou pedido de reconsideração; (3) se convém avisar '
        'o cliente ou cobrar diligência.',
    ]
    if m.get('sigiloso') or m.get('teor_fora_do_djen'):
        linhas.append('ATENÇÃO: teor fora do DJEN (sigilo). Ler o despacho nos autos antes de decidir.')
    resumo = str(it.get('resumo') or it.get('texto') or '').strip()
    if resumo:
        linhas.append('Resumo da publicação: %s' % resumo[:700])
    return linhas
