# -*- coding: utf-8 -*-
"""Desdobramento do despacho composto: uma publicacao, varios cards, cada um com seu dono (Dr. Thiago, 27/11/2026).

Caso de origem: Andreia, 1002036-04.2026.5.02.0067. O despacho designou audiencia UNA, deu 15 dias para os
documentos da gratuidade e 10 dias para a testemunha que mora fora da comarca. O motor via so o prazo de 15 dias.

O que sai daqui (lista de etapas; cada etapa vira um card no Infinitum):
  - cada PRAZO em dias do despacho (o principal e os paralelos), com fatal e interno;
  - para o prazo que depende do cliente, uma TAREFA da controller (pedir documento ou perguntar), na fase 2,
    com entrega 5 dias uteis antes do interno do prazo;
  - a cadeia da AUDIENCIA (memoria cadeia-audiencia). Ela substitui os lembretes do POP 18:
      na data da publicacao (qualquer audiencia): avisar o cliente (controller);
      21 dias corridos antes: agendar com o cliente a reuniao dele e das testemunhas (controller);
      15 dias corridos antes: reuniao com cliente e testemunhas (advogado);
      se o despacho manda comprovar o convite as testemunhas: convite e juntada, 3 dias uteis antes (advogado);
      2 dias uteis antes: lembrete por ligacao (controller);
      1 dia util antes: lembrete por WhatsApp (controller);
      o dia: a audiencia (advogado).
    Data que cai em dia sem expediente e antecipada para o dia util anterior (lado seguro).
    Vale para UNA e instrucao, presencial ou telepresencial. Audiencia so de conciliacao/inicial: avisar o
    cliente na data da publicacao, ligacao 1 semana antes, ligacao 2 dias uteis antes, WhatsApp 1 dia util antes.

dono: 'advogado' (o da justica do processo) ou 'controller' (quem fala com o cliente).
fase: '1' (Publicacoes) ou '2' (Em solicitacao de documentos).
"""
import re
import unicodedata
from datetime import date, timedelta

from . import feriados as FER
from . import motor_prazos as MP

_NUM = r'(\d{1,2}|um|dois|tres|quatro|cinco|seis|sete|oito|nove|dez|onze|doze|treze|quatorze|catorze|quinze|' \
       r'dezesseis|dezessete|dezoito|dezenove|vinte|trinta|quarenta|quarenta e cinco|sessenta|noventa)'
_EXT = {'um': 1, 'dois': 2, 'tres': 3, 'quatro': 4, 'cinco': 5, 'seis': 6, 'sete': 7, 'oito': 8, 'nove': 9,
        'dez': 10, 'onze': 11, 'doze': 12, 'treze': 13, 'quatorze': 14, 'catorze': 14, 'quinze': 15,
        'dezesseis': 16, 'dezessete': 17, 'dezoito': 18, 'dezenove': 19, 'vinte': 20, 'trinta': 30,
        'quarenta': 40, 'quarenta e cinco': 45, 'sessenta': 60, 'noventa': 90}
_RX_DIAS = re.compile(r'(?:prazo (?:comum |sucessivo |legal |improrrogavel )?de |no prazo de |\bem )' + _NUM +
                      r' ?(?:\([a-z ]+\) ?)?(dias? uteis|dias? corridos|dias?)\b')

# boilerplate do PJe e do DJEN: nao e determinacao do juiz
_BOILER = re.compile(r'(peticao inicial podera ser consultada|destinatario desta notificacao|autos do processo estao '
                     r'disponiveis|atuacao do advogado no processo|exibicao de alguns documentos|unidade de apoio)')

_GRATUIDADE = re.compile(r'(gratuidade|demonstrativos? de pagamento|holerite|contracheque|ctps|declaracao de bens|'
                         r'imposto de renda|receita federal|hipossuficien|miserabilidade)')
_TEST_FORA = re.compile(r'testemunha.{0,200}(fora da comarca|resida fora|outra comarca|outro local|outra cidade)|'
                        r'(fora da comarca|resida fora|outra comarca).{0,200}testemunha')
_DOC_CLIENTE = re.compile(r'(junt\w+|apresent\w+|trazer|comprov\w+).{0,120}(document|comprovante|certidao|procuracao|'
                          r'declaracao|extrato|laudo|atestado|contrato|endereco|residencia|rol de testemunhas)')
_CONVITE_TEST = re.compile(r'(cientificar|convidar|intimar|comunicar) (as |suas )?testemunhas.{0,250}comprova')


def _norm(s):
    s = unicodedata.normalize('NFKD', str(s or '')).encode('ascii', 'ignore').decode()
    return re.sub(r'\s+', ' ', s.lower()).strip()


def _int(tok):
    tok = (tok or '').strip()
    return int(tok) if tok.isdigit() else _EXT.get(tok)


def _d(v):
    if isinstance(v, date):
        return v
    try:
        return date.fromisoformat(str(v)[:10])
    except Exception:
        return None


def _util_ou_antes(d):
    # reuniao e contato com o cliente nao caem no Carnaval (ponto facultativo): antecipa (caso Michel, 10/12/2026)
    while not FER.dia_util_interno(d) or (FER.ponto_facultativo_nome(d) or '').startswith('Carnaval'):
        d -= timedelta(days=1)
    return d


def _frases(tnorm):
    # corta em ponto final seguido de espaco e maiuscula perdida na normalizacao: aproxima por ". "
    # nao corta depois de abreviatura ("art. 453", "fls. 10", "n. 5")
    t = re.sub(r'\b(art|arts|inc|fl|fls|n|nr|id|cf|par)\. ', r'\1 ', tnorm)
    return [f.strip() for f in re.split(r'(?<=[a-z0-9\)])\. ', t) if f.strip()]


def prazos_do_despacho(texto, disp, tribunal='', orgao=''):
    """Todos os prazos em dias do despacho, cada um com a frase de onde saiu e o assunto.
    assunto: 'gratuidade' | 'testemunha_fora' | 'documentos' | 'manifestacao'."""
    t = _norm(texto)
    frases = _frases(t)
    out, vistos = [], set()
    for i, f in enumerate(frases):
        if _BOILER.search(f):
            continue
        for m in _RX_DIAS.finditer(f):
            n = _int(m.group(1))
            if not n or not (1 <= n <= 90):
                continue
            contagem = 'corridos' if 'corridos' in m.group(2) else 'uteis'
            # contexto: a frase e a anterior ("Caso haja testemunha fora... Nesse caso, ... no prazo de 10 dias")
            ctx = '. '.join(frases[max(0, i - 2):i + 1])
            if _TEST_FORA.search(ctx):
                assunto = 'testemunha_fora'
            elif _GRATUIDADE.search(f):
                assunto = 'gratuidade'
            elif _DOC_CLIENTE.search(f):
                assunto = 'documentos'
            else:
                assunto = 'manifestacao'
            chave = (n, contagem, assunto)
            if chave in vistos:
                continue
            vistos.add(chave)
            p = MP.calcular_prazo(disp, n, contagem, tribunal=tribunal, orgao=orgao)
            out.append({'dias': n, 'contagem': contagem, 'assunto': assunto, 'frase': f[:400],
                        'vencimento': p.get('vencimento'), 'prazo_fatal_interno': p.get('prazo_fatal_interno')})
    return out


_TAREFA = {
    'gratuidade': ('Tarefa - Pedir documentos da gratuidade',
                   'Pedir ao cliente: 3 últimos holerites do emprego atual; CTPS digital inteira (PDF); última declaração '
                   'de IR enviada à Receita ou, se isento, a declaração de isenção do site da Receita, assinada.'),
    'testemunha_fora': ('Tarefa - Perguntar sobre testemunha fora da comarca',
                        'Perguntar ao cliente se alguma testemunha mora fora da comarca. Se sim: pedir o comprovante de '
                        'residência dela e enviar o convite (dia e hora da audiência), guardando o print.'),
    'documentos': ('Tarefa - Pedir documentos ao cliente',
                   'Pedir ao cliente o que o despacho manda juntar (ver a frase abaixo).'),
}
_PRAZO = {
    'gratuidade': ('Juntada documentos gratuidade',
                   'Juntar holerites, CTPS digital integral e, SOB SIGILO, a declaração de IR (ou de isenção), sob pena '
                   'de indeferimento da gratuidade. Peça curta.'),
    'testemunha_fora': ('Testemunha fora da comarca',
                        'Se houver testemunha residente fora da comarca: peticionar comprovando a residência e o convite, '
                        'para depoimento telepresencial (art. 453, §1º, CPC). Pena: preclusão da oitiva. Se não houver, '
                        'encerrar o card. Peça curta.'),
    'documentos': ('Juntada de documentos', 'Juntar o que o despacho determina. Peça curta.'),
    'manifestacao': ('Manifestação', 'Manifestar-se no prazo do despacho.'),
}


def _tarefa_data(interno, hoje):
    """Entrega da tarefa com o cliente: 5 dias uteis antes do interno do prazo, nunca antes do proximo dia util."""
    alvo = FER.uteis_antes_cru(interno, 5) if interno else None
    piso = FER.proximo_dia_util(hoje)
    return max(alvo, piso) if alvo else piso


def cadeia_audiencia(aud, tnorm, hoje=None, publicacao=None):
    """Etapas da audiencia (memoria cadeia-audiencia). aud: {'data','hora','modalidade','especie','local'}."""
    dia = _d((aud or {}).get('data'))
    if not dia:
        return [], []
    hoje = hoje or date.today()
    esp = _norm(aud.get('especie'))
    hora = aud.get('hora') or ''
    mod = aud.get('modalidade') or ''
    desc = 'Audiência %s %s%s%s%s' % ((esp.upper() or '').strip() or '', dia.strftime('%d/%m/%Y'),
                                      (' ' + hora) if hora else '', (', ' + mod) if mod else '',
                                      (', ' + aud['local']) if aud.get('local') else '')
    desc = re.sub(r'\s+', ' ', desc)
    com_testemunha = esp in ('una', 'instrucao') or 'testemunha' in tnorm
    avisos = []
    et = []

    def add(chave, tipo, dono, d, oque):
        if d and d >= hoje:
            et.append({'chave': chave, 'tipo': tipo, 'dono': dono, 'entrega': d.isoformat(), 'fatal': None,
                       'fase': '1', 'oque': oque})

    # qualquer audiencia (Dr. Thiago, 27/11/2026): avisar o cliente na data da publicacao
    pub = _d(publicacao) or hoje
    add('aud:avisar_cliente', 'Avisar cliente da audiência', 'controller', max(pub, hoje),
        'Avisar o cliente da audiência designada, com data, hora e local ou link%s. %s'
        % ('; pedir que já pense nas testemunhas' if com_testemunha else '', desc))
    if com_testemunha:
        add('aud:agendar_reuniao', 'Agendar reunião com cliente e testemunhas', 'controller',
            _util_ou_antes(dia - timedelta(days=21)),
            'Agendar com o cliente a reunião dele e das testemunhas com o advogado (15 dias antes da audiência). ' + desc)
        add('aud:reuniao', 'Reunião com cliente e testemunhas', 'advogado',
            _util_ou_antes(dia - timedelta(days=15)), 'Reunião de preparo com o cliente e as testemunhas. ' + desc)
        if _CONVITE_TEST.search(tnorm):
            add('aud:convite', 'Convite às testemunhas + comprovante nos autos', 'advogado',
                FER.uteis_antes_cru(dia, 3),
                'O despacho manda cientificar as testemunhas e COMPROVAR nos autos até a audiência; sem isso só são '
                'ouvidas as que comparecerem espontaneamente. Juntar os prints do convite. Peça curta. ' + desc)
    else:
        # sem instrucao (conciliacao/inicial), Dr. Thiago 27/11/2026: ligacao 1 semana antes, alem das de sempre
        add('aud:ligacao_semana', 'Lembrete por ligação (1 semana) - audiência', 'controller',
            _util_ou_antes(dia - timedelta(days=7)), 'Ligar para o cliente lembrando da audiência (1 semana antes). ' + desc)
        avisos.append('Audiência %s sem instrução: cadeia sem reunião. Conferir se tem testemunha.' % (esp or '?'))
    add('aud:ligacao', 'Lembrete por ligação - audiência', 'controller', FER.uteis_antes_cru(dia, 2),
        'Ligar para o cliente lembrando da audiência (2 dias úteis antes)%s. %s'
        % (' e confirmar a presença das testemunhas' if com_testemunha else '', desc))
    add('aud:whatsapp', 'Lembrete por WhatsApp - audiência', 'controller', FER.uteis_antes_cru(dia, 1),
        'Mandar WhatsApp ao cliente lembrando da audiência (1 dia útil antes), com horário e local ou link; levar '
        'documento com foto. ' + desc)
    add('aud:audiencia', 'AUDIÊNCIA%s%s' % ((' ' + esp.upper()) if esp else '', (' ' + hora) if hora else ''),
        'advogado', dia, desc)
    if et and et[-1]['chave'] == 'aud:audiencia' and re.match(r'\d{1,2}:\d{2}$', hora):
        et[-1]['hora'] = hora          # a tarefa da audiencia vai para a agenda na hora certa
    return et, avisos


def desdobrar(texto, disp, tribunal='', orgao='', audiencia=None, hoje=None, nosso_polo=None):
    """Lista de etapas (cards) do despacho composto + avisos. Vazia quando o despacho e simples
    (um prazo so, sem tarefa com o cliente e sem audiencia)."""
    hoje = hoje or date.today()
    tnorm = _norm(texto)
    etapas, avisos = [], []
    for p in prazos_do_despacho(texto, disp, tribunal, orgao):
        venc, interno = p['vencimento'], p['prazo_fatal_interno']
        if not venc or _d(venc) < hoje:
            continue
        tit, oque = _PRAZO[p['assunto']]
        etapas.append({'chave': 'prazo:%s:%s' % (p['dias'], p['assunto']),
                       'tipo': 'PRAZO %d dias - %s' % (p['dias'], tit), 'dono': 'advogado',
                       'entrega': interno, 'fatal': venc, 'fase': '1', 'prazo': True,
                       'oque': '%s\nDespacho: "%s"' % (oque, p['frase'])})
        if p['assunto'] in _TAREFA:
            ttit, toque = _TAREFA[p['assunto']]
            etapas.append({'chave': 'tarefa:%s' % p['assunto'], 'tipo': ttit, 'dono': 'controller',
                           'entrega': _tarefa_data(_d(interno), hoje).isoformat(), 'fatal': None, 'fase': '2',
                           'oque': '%s Alimenta o PRAZO de %d dias (fatal %s).' % (
                               toque, p['dias'], _d(venc).strftime('%d/%m/%Y'))})
    if audiencia and audiencia.get('data'):
        try:
            pub = MP.calcular_prazo(disp, 1).get('publicacao')
        except Exception:
            pub = None
        ea, av = cadeia_audiencia(audiencia, tnorm, hoje, pub)
        etapas += ea
        avisos += av
    cob = cobranca_diligencia(tnorm, nosso_polo, disp, hoje)
    if cob:
        etapas.append(cob)
    simples = len([e for e in etapas if e.get('prazo')]) <= 1 and not any(
        e['chave'].startswith(('tarefa:', 'aud:', 'cobranca:')) for e in etapas)
    return ([] if simples else sorted(etapas, key=lambda e: e['entrega'])), avisos


# Diligencia que o JUIZO executa a pedido do exequente (Dr. Thiago, 27/11/2026, caso Cirlena: PREVJUD deferido).
# Somos os interessados em que o processo ande: a controller cobra a realizacao 15 dias corridos depois da publicacao.
_DILIGENCIA = re.compile(
    r'(proceda-se|procedam-se|defiro|realize-se|realizem-se|expeca-se|expecam-se|efetue-se|efetuem-se|oficie-se|'
    r'determino|providencie a secretaria)[^.]{0,160}?\b(sisbajud|bacenjud|renajud|infojud|prevjud|cnib|serasajud|'
    r'ccs|snipe|sniper|arisp|oficio)\b')
_NOME_DIL = {'bacenjud': 'SISBAJUD', 'oficio': 'ofício', 'sniper': 'SNIPER'}


def cobranca_diligencia(tnorm, nosso_polo, disp, hoje=None):
    """Card da controller para cobrar a diligencia deferida, quando o nosso cliente e o exequente (polo ativo)."""
    if nosso_polo != 'ativo':
        return None
    m = _DILIGENCIA.search(tnorm or '')
    if not m:
        return None
    hoje = hoje or date.today()
    try:
        pub = _d(MP.calcular_prazo(disp, 1).get('publicacao')) or hoje
    except Exception:
        pub = hoje
    quando = max(_util_ou_antes(pub + timedelta(days=15)), FER.proximo_dia_util(hoje))
    nome = _NOME_DIL.get(m.group(2), m.group(2).upper())
    return {'chave': 'cobranca:diligencia', 'tipo': 'Cobrar realização da pesquisa %s' % nome, 'dono': 'controller',
            'entrega': quando.isoformat(), 'fatal': None, 'fase': '1',
            'oque': 'Somos exequentes e a diligência foi deferida (%s). Conferir nos autos se o resultado já foi juntado. '
                    'Se não: cobrar a vara (balcão virtual ou petição simples pedindo o cumprimento do despacho). Se já '
                    'veio: passar ao advogado para o próximo pedido (penhora, novas pesquisas).' % nome}


def _bateria():
    andreia = ('DESPACHO Vistos. Designo audiencia UNA para o dia 10/03/2027 10:30 horas, na sala de audiencias da 67a '
               'Vara do Trabalho de Sao Paulo. Ante o exposto, deve o requerente da gratuidade juntar no prazo de 15 '
               'dias, sob pena do indeferimento do beneficio, copia dos ultimos 3 demonstrativos de pagamento do emprego '
               'atual e da integralidade de sua CTPS digital, e, sob sigilo, copia da sua ultima declaracao de bens e '
               'rendimentos enviadas a Receita Federal. Considerando os principios da economia e celeridade processual, '
               'cabe a parte ou ao advogado cientificar as testemunhas da data e horario da audiencia, podendo faze-lo '
               'por qualquer meio, comprovando nos autos ate a data da audiencia. Caso haja alguma testemunha que resida '
               'fora da comarca, autorizar-se-a que preste seu depoimento de forma telepresencial na forma do art. 453, '
               '1o, do CPC. Nesse caso, a parte devera comprovar a situacao, comprovando ainda o convite do dia e horario '
               'da audiencia designada, podendo faze-lo por qualquer meio, no prazo de 10 dias, para que a audiencia '
               'possa ser realizada de forma hibrida. A peticao inicial podera ser consultada em 5 dias.')
    aud = {'data': '2027-03-10', 'hora': '10:30', 'modalidade': 'presencial', 'especie': 'una'}
    et, av = desdobrar(andreia, '2026-11-26', 'TRT2', '67a Vara do Trabalho de Sao Paulo', aud, date(2026, 11, 27))
    got = [(e['chave'], e['entrega'], e['fatal']) for e in et]
    esperado = [
        ('tarefa:testemunha_fora', '2026-12-02', None),
        ('tarefa:gratuidade', '2026-12-09', None),
        ('prazo:10:testemunha_fora', '2026-12-09', '2026-12-11'),
        ('prazo:15:gratuidade', '2026-12-16', '2026-12-18'),
        ('aud:avisar_cliente', '2026-11-27', None),
        ('aud:agendar_reuniao', '2027-02-17', None),
        ('aud:reuniao', '2027-02-23', None),
        ('aud:convite', '2027-03-05', None),
        ('aud:ligacao', '2027-03-08', None),
        ('aud:whatsapp', '2027-03-09', None),
        ('aud:audiencia', '2027-03-10', None),
    ]
    ok = sorted(got) == sorted(esperado)
    print('OK  ' if ok else 'FALHA', 'Andreia: %d etapas' % len(et))
    if not ok:
        for g in sorted(got):
            print('   ', g, '' if g in esperado else '<- inesperado')
        for e in esperado:
            if e not in got:
                print('    falta', e)
    # despacho simples: um prazo so, sem audiencia -> nada a desdobrar
    et2, _ = desdobrar('Manifeste-se o reclamante sobre a contestacao no prazo de 5 dias.', '2026-11-26', 'TRT2', '',
                       None, date(2026, 11, 27))
    print('OK  ' if not et2 else 'FALHA', 'despacho simples nao desdobra')
    # conciliacao telepresencial sem testemunha: so lembretes + audiencia
    et3, av3 = desdobrar('Designo audiencia de conciliacao para 20/01/2027 as 09:00, por videoconferencia.',
                         '2026-11-26', 'TRT2', '', {'data': '2027-01-20', 'hora': '09:00', 'especie': 'conciliacao',
                                                    'modalidade': 'virtual'}, date(2026, 11, 27))
    ch3 = [e['chave'] for e in et3]
    ent3 = {e['chave']: e['entrega'] for e in et3}
    ok3 = (ch3 == ['aud:avisar_cliente', 'aud:ligacao_semana', 'aud:ligacao', 'aud:whatsapp', 'aud:audiencia']
           and ent3['aud:avisar_cliente'] == '2026-11-27' and ent3['aud:ligacao_semana'] == '2027-01-13'
           and ent3['aud:ligacao'] == '2027-01-18' and ent3['aud:whatsapp'] == '2027-01-19' and av3)
    print('OK  ' if ok3 else 'FALHA', 'conciliacao: %s' % ch3)
    # instrucao telepresencial: cadeia completa (telepresencial tambem tem testemunha)
    et4, _ = desdobrar('Designo audiencia de instrucao telepresencial para 20/04/2027 as 13:00.', '2026-11-26', 'TRT2',
                       '', {'data': '2027-04-20', 'hora': '13:00', 'especie': 'instrucao', 'modalidade': 'virtual'},
                       date(2026, 11, 27))
    ok4 = {'aud:agendar_reuniao', 'aud:reuniao'} <= {e['chave'] for e in et4}
    print('OK  ' if ok4 else 'FALHA', 'instrucao telepresencial tem reuniao')
    # exequente: PREVJUD deferido -> cobranca 15 dias corridos depois da publicacao (Cirlena)
    cir = ('despacho inicialmente, proceda-se a pesquisa prevjud, em busca de eventual recebimento de beneficios '
           'previdenciarios. recebidos os resultados das pesquisas ora deferidas, retornem os autos conclusos. intimem-se.')
    et5, _ = desdobrar(cir, '2026-11-26', 'TRT2', '', None, date(2026, 11, 27), 'ativo')
    ok5 = [(e['chave'], e['entrega']) for e in et5] == [('cobranca:diligencia', '2026-12-11')]
    print('OK  ' if ok5 else 'FALHA', 'exequente: cobranca %s' % [(e['chave'], e['entrega']) for e in et5])
    et6, _ = desdobrar(cir, '2026-11-26', 'TRT2', '', None, date(2026, 11, 27), 'passivo')
    print('OK  ' if not et6 else 'FALHA', 'executado nao cobra')
    return ok and not et2 and ok3 and ok4 and ok5 and not et6


if __name__ == '__main__':
    _bateria()
