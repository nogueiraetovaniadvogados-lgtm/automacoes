# -*- coding: utf-8 -*-
"""Cabimento de sustentacao oral, memoriais e destaque numa pauta de julgamento (Dr. Thiago, 27/11/2026).

"Sempre que vier publicacoes de sessoes de julgamento, ja sugira se cabe ou nao, com base legal."
Caso de origem: AI contra tutela no JEF (Hanair, 5001596-34.2026.4.03.9301) - a intimacao trazia o passo a passo
da sustentacao, mas o Regimento das Turmas Recursais veda sustentacao em "recursos de medida cautelar".

Entrada: o texto normalizado (sem acento, minusculo) da intimacao de pauta, tribunal, orgao e a sessao lida pelo
classificador. Saida: dict com o recurso identificado, o cabimento de cada providencia com a base legal, a
recomendacao e as linhas prontas para o card. E SUGESTAO: a equipe decide.

Bateria: python -m app.controladoria_motor.cabimento_sessao
"""
import re

CABE, NAO_CABE, CONFERIR = 'CABE', 'NAO CABE', 'CONFERIR'

_JEF = re.compile(r'turmas? recursa(?:l|is)|juizados? especia(?:l|is) federa(?:l|is)|\bjef\b|\btr sp\b|\d+a tr\b')
_JEC = re.compile(r'colegio recursal|turmas? recursa(?:l|is) (?:civel|civeis|criminal|da fazenda)|juizado especial civel')

# ordem importa: o mais especifico primeiro; procura so no comeco do texto (o regimento citado adiante cita ED, MS...)
_RECURSOS = (
    ('EMBARGOS DE DECLARACAO', re.compile(r'embargos de declaracao|\bembdecciv\b|\bed[- ]?civ')),
    ('AGRAVO INTERNO', re.compile(r'agravo (?:interno|regimental)|\bagint\b|\bagrg\b')),
    ('AGRAVO DE INSTRUMENTO EM RECURSO DE REVISTA', re.compile(r'agravo de instrumento em recurso de revista|\bairr\b')),
    ('AGRAVO DE INSTRUMENTO EM RECURSO ORDINARIO', re.compile(r'agravo de instrumento em recurso ordinario|\bairo\b')),
    ('AGRAVO EM RECURSO ESPECIAL', re.compile(r'agravo em recurso especial|\baresp\b|\bare\b')),
    ('AGRAVO DE INSTRUMENTO', re.compile(r'agravo de instrumento')),
    ('AGRAVO DE PETICAO', re.compile(r'agravo de peticao|\bap\b ?-? ?\d')),
    ('MANDADO DE SEGURANCA', re.compile(r'mandado de seguranca|\bmsciv\b|\bms\b ?-? ?\d')),
    ('ACAO RESCISORIA', re.compile(r'acao rescisoria|\barciv\b')),
    ('RECURSO DE REVISTA', re.compile(r'recurso de revista|\brr\b ?-? ?\d')),
    ('RECURSO ESPECIAL', re.compile(r'recurso especial|\bresp\b')),
    ('RECURSO EXTRAORDINARIO', re.compile(r'recurso extraordinario|\bre\b ?-? ?\d')),
    ('RECURSO ORDINARIO', re.compile(r'recurso ordinario|\brot\b|\bror\b|\brorsum\b')),
    ('RECURSO INOMINADO', re.compile(r'recurso inominado')),
    ('APELACAO', re.compile(r'apelacao|\bapciv\b')),
)

# a propria intimacao transcreve o regimento ("nao havera sustentacao oral: I - ...")
_VEDACAO_TEXTO = re.compile(r'nao havera sustentacao oral\W{0,5}(.{0,600})')

BASE_MEMORIAIS = 'art. 7o, VIII, da Lei 8.906/94 (despachar com o julgador / entregar memoriais)'
MEMORIAIS_FAZER = 'FAZER (regra do escritorio: memoriais sempre prontos; o advogado decide se protocola)'
BASE_VIRTUAL = 'Res. CNJ 591/2024 (art. 8o, II: destaque; art. 9o: sustentacao gravada) - ate 48h antes do inicio'


def cabecalho(tnorm):
    """Comeco do texto SEM o regimento transcrito: "nao havera sustentacao oral: ... embargos de declaracao ..."
    nao pode transformar a pauta de um AI em pauta de ED (Hanair, 27/11/2026)."""
    cab = (tnorm or '')[:900]
    m = re.search(r'nao havera sustentacao|regimento interno', cab)
    return cab[:m.start()] if m else cab


def _recurso(tnorm):
    cab = cabecalho(tnorm)
    for nome, rx in _RECURSOS:
        if rx.search(cab):
            return nome
    return ''


def _vedado_no_texto(tnorm, recurso, jef):
    """O trecho do regimento transcrito na intimacao veda sustentacao para este recurso?"""
    m = _VEDACAO_TEXTO.search(tnorm)
    if not m:
        return ''
    lista = m.group(1)
    chaves = {
        'EMBARGOS DE DECLARACAO': r'embargos de declaracao',
        'AGRAVO INTERNO': r'agravo (?:interno|regimental)',
        'MANDADO DE SEGURANCA': r'mandado de seguranca',
        # no JEF o "agravo de instrumento" e o recurso contra medida cautelar (Lei 10.259/01, arts. 4o e 5o)
        'AGRAVO DE INSTRUMENTO': r'medida cautelar|agravo de instrumento' if jef else r'agravo de instrumento',
    }
    rx = chaves.get(recurso)
    if rx and re.search(rx, lista):
        trecho = re.search(r'[ivx]+ - [^;.]*(?:%s)[^;.]*' % rx, lista)
        return (trecho.group(0) if trecho else re.search(rx, lista).group(0)).strip()
    return ''


def avaliar(tnorm: str, tribunal: str = '', orgao: str = '', sessao: dict | None = None,
            fatal: str | None = None) -> dict:
    """Cabimento de sustentacao, memoriais e destaque. `fatal` = limite ja calculado pelo motor (AAAA-MM-DD)."""
    sessao = sessao or {}
    t = tnorm or ''
    o = (orgao or '').lower()
    trib = (tribunal or '').upper()
    virtual = bool(sessao.get('virtual'))
    jef = trib.startswith('TRF') and bool(_JEF.search(o) or _JEF.search(cabecalho(t)))
    jec = (not jef) and bool(_JEC.search(o) or _JEC.search(cabecalho(t)))
    rec = _recurso(t)
    sust, base_s = CONFERIR, 'art. 937 do CPC e regimento interno do tribunal'
    # Regra do escritorio (Dr. Thiago, 27/11/2026): memoriais SEMPRE feitos; o advogado decide o protocolo
    memo_rec = MEMORIAIS_FAZER

    vedado = _vedado_no_texto(t, rec, jef)
    if rec == 'EMBARGOS DE DECLARACAO':
        sust, base_s = NAO_CABE, 'art. 937 do CPC nao preve sustentacao em ED; regimentos a vedam'
        memo_rec = 'N/F: o escritorio nao apresenta memoriais em ED (a peca ja explica o pedido) - mera ciencia.'
    elif rec == 'AGRAVO INTERNO':
        sust = NAO_CABE
        base_s = ('art. 937, par. 3o, do CPC: so cabe no agravo interno contra decisao que extingue acao rescisoria, '
                  'mandado de seguranca ou reclamacao - conferir se e o caso')
        memo_rec = MEMORIAIS_FAZER + ' (agravo interno costuma seguir a decisao monocratica)'
    elif rec == 'AGRAVO DE INSTRUMENTO' and jef:
        sust = NAO_CABE
        base_s = ('Lei 10.259/01, arts. 4o e 5o (no JEF o AI e o recurso contra medida cautelar/tutela) + Regimento '
                  'Interno das Turmas Recursais: "nao havera sustentacao oral no julgamento de recursos de medida cautelar"')
        memo_rec = MEMORIAIS_FAZER + ('. Conferir se a origem ja sentenciou (o AI perde o objeto) e se ha fato novo '
                                      '(laudo pericial, piora do quadro)')
    elif rec == 'AGRAVO DE INSTRUMENTO':
        if trib.startswith('TRT') or trib.startswith('TST'):
            sust, base_s = NAO_CABE, 'agravo de instrumento trabalhista (destrancar recurso): regimentos nao admitem sustentacao - conferir o RI'
        else:
            sust = CONFERIR
            base_s = ('art. 937, VIII, do CPC: cabe so se o AI ataca decisao sobre TUTELA PROVISORIA (de urgencia ou '
                      'evidencia); nos demais AIs, so se o regimento do tribunal admitir')
    elif rec in ('AGRAVO DE INSTRUMENTO EM RECURSO DE REVISTA', 'AGRAVO DE INSTRUMENTO EM RECURSO ORDINARIO',
                 'AGRAVO EM RECURSO ESPECIAL'):
        sust, base_s = NAO_CABE, 'agravo para destrancar recurso: o RI (TST/STJ/TRT) nao admite sustentacao - conferir'
    elif rec == 'MANDADO DE SEGURANCA' and (jef or jec):
        sust, base_s = NAO_CABE, 'Regimento Interno das Turmas Recursais: nao ha sustentacao em mandado de seguranca'
    elif rec in ('APELACAO', 'RECURSO ORDINARIO', 'RECURSO ESPECIAL', 'RECURSO EXTRAORDINARIO', 'ACAO RESCISORIA',
                 'MANDADO DE SEGURANCA', 'RECURSO DE REVISTA'):
        sust = CABE
        base_s = {
            'APELACAO': 'art. 937, I, do CPC',
            'RECURSO ORDINARIO': 'art. 937, II, do CPC (RO) e regimento interno do TRT/TST',
            'RECURSO ESPECIAL': 'art. 937, III, do CPC',
            'RECURSO EXTRAORDINARIO': 'art. 937, IV, do CPC',
            'ACAO RESCISORIA': 'art. 937, VI, do CPC',
            'MANDADO DE SEGURANCA': 'art. 937, VI, do CPC',
            'RECURSO DE REVISTA': 'Regimento Interno do TST (sustentacao admitida no julgamento de RR)',
        }[rec]
    elif rec == 'AGRAVO DE PETICAO':
        sust, base_s = CABE, 'regimento interno do TRT (sustentacao admitida em agravo de peticao) - conferir o RI'
    elif rec == 'RECURSO INOMINADO':
        sust, base_s = CABE, 'regimento das Turmas/Colegios Recursais (sustentacao admitida no recurso inominado)'

    if vedado and sust != NAO_CABE:
        sust = NAO_CABE
        base_s = 'regimento transcrito na propria intimacao: "nao havera sustentacao oral ... %s"' % vedado
    elif vedado:
        base_s += ' (a propria intimacao transcreve: "%s")' % vedado

    if virtual:
        destaque = (CABE, BASE_VIRTUAL + ('; sem sustentacao cabivel, o destaque so leva o caso a sessao presencial'
                                          if sust == NAO_CABE else ''))
    else:
        destaque = (NAO_CABE, 'sessao presencial: nao ha destaque (inscricao da sustentacao pelo regimento)')

    prazo = ''
    if fatal:
        prazo = '%s/%s/%s' % (fatal[8:10], fatal[5:7], fatal[:4])
    rec_txt = rec.lower() if rec else 'recurso nao identificado no texto'
    linhas = [
        'CABIMENTO NA SESSAO (sugestao do motor - %s%s):' % (rec_txt, ', sessao virtual' if virtual else ''),
        '- Sustentacao oral: %s - %s%s' % (sust, base_s,
                                          ('; limite %s' % prazo) if prazo and sust != NAO_CABE else ''),
        '- Memoriais: CABE (%s). %s' % (BASE_MEMORIAIS, memo_rec),
        '- Destaque: %s - %s' % destaque,
    ]
    if rec == 'EMBARGOS DE DECLARACAO':
        recomendacao = 'Mera ciencia (pauta de ED).'
    elif sust == NAO_CABE:
        recomendacao = 'Sustentacao N/F (nao cabe); memoriais prontos%s - o advogado decide o protocolo.' % (
            (' ate %s' % prazo) if prazo else '')
    elif sust == CABE:
        recomendacao = 'Avaliar sustentacao oral (cabe)%s; memoriais prontos - o advogado decide o protocolo.' % (
            (' ate %s' % prazo) if prazo else '')
    else:
        recomendacao = 'Conferir o cabimento da sustentacao no regimento; memoriais prontos%s - o advogado decide.' % (
            (' ate %s' % prazo) if prazo else '')
    linhas.append('Recomendacao: ' + recomendacao)
    return {'recurso': rec, 'jef': jef, 'jec': jec, 'virtual': virtual,
            'sustentacao': sust, 'base_sustentacao': base_s,
            'memoriais': CABE, 'memoriais_recomendacao': memo_rec,
            'destaque': destaque[0], 'base_destaque': destaque[1],
            'recomendacao': recomendacao, 'linhas': linhas}


def _bateria():
    import unicodedata

    def n(s):
        s = unicodedata.normalize('NFD', s)
        return ''.join(c for c in s if unicodedata.category(c) != 'Mn').lower()

    hanair = n('AGRAVO DE INSTRUMENTO (202) Nº 5001596-34.2026.4.03.9301 RELATOR: 33º Juiz Federal da 11ª TR SP '
               'INTIMAÇÃO DE PAUTA DE JULGAMENTO ... procedo à intimação das partes da inclusão do presente processo na '
               'pauta da sessão de julgamento ... Início: 28/01/2027 às 14 horas ... Nos termos do Regimento Interno das '
               'Turmas Recursais, "Não haverá sustentação oral: I - no julgamento de recursos de medida cautelar; II - no '
               'julgamento de embargos de declaração; III - no julgamento de mandado de segurança;"')
    casos = (
        ('AI JEF (Hanair)', dict(tnorm=hanair, tribunal='TRF3', orgao='33o juiz federal da 11a tr sp',
                                 sessao={'virtual': True}, fatal='2027-01-26'), NAO_CABE, 'Sustentacao N/F'),
        ('apelacao TJSP virtual', dict(tnorm=n('Apelação Cível nº 1000-00 - Sessão virtual'), tribunal='TJSP',
                                       orgao='10a camara de direito privado', sessao={'virtual': True}), CABE, 'Avaliar'),
        ('ED TJSP', dict(tnorm=n('Embargos de Declaração Cível nº 1001409-83'), tribunal='TJSP', orgao='10a camara',
                         sessao={'virtual': True}), NAO_CABE, 'Mera ciencia'),
        ('RO TRT presencial', dict(tnorm=n('PAUTA DE JULGAMENTO ROT 1000-00 Recurso Ordinário Trabalhista'), tribunal='TRT2',
                                   orgao='19a turma', sessao={'virtual': False}), CABE, 'Avaliar'),
        ('AI civel TJ', dict(tnorm=n('Agravo de Instrumento nº 2000-00'), tribunal='TJSP', orgao='5a camara',
                             sessao={'virtual': True}), CONFERIR, 'Conferir'),
        ('agravo interno', dict(tnorm=n('Agravo Interno Cível nº 2000-00/50000'), tribunal='TJSP', orgao='5a camara',
                                sessao={'virtual': True}), NAO_CABE, 'Sustentacao N/F'),
    )
    ok = 0
    for nome, kw, sust, rec in casos:
        r = avaliar(**kw)
        bom = r['sustentacao'] == sust and r['recomendacao'].startswith(rec)
        ok += bom
        print('%s %-24s -> %s | %s' % ('OK   ' if bom else 'FALHA', nome, r['sustentacao'], r['recomendacao']))
    print('\n%d/%d' % (ok, len(casos)))
    print('\n'.join(avaliar(**casos[0][1])['linhas']))


if __name__ == '__main__':
    _bateria()
