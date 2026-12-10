# -*- coding: utf-8 -*-
"""CONTROLADORIA AUTOMATICA - roda sozinha no Agendador do Windows (ou no cron da VPS).

Le as intimacoes pendentes do cache do SYNC, recalcula o motor (prazos, titularidade,
sugestao de conclusao) e decide, para cada uma:

  CONCLUIR   ciencia pura / copia da parte contraria / duplicata / ja conferida
             (as mesmas regras do autotrato.py): marca tratada no SYNC.        -> nivel >= 1
  CADASTRAR  prazo NOSSO, confianca >= limiar, vencimento calculado, ato especifico:
             abre a cadeia de tarefas e o prazo fatal na agenda. A intimacao NAO e
             marcada tratada: uma pessoa confere e conclui na tela.            -> nivel >= 2
  INICIAL    despacho inicial (Dr. Thiago, 10/12/2026; com prazo nosso explicito: peticao na fila da producao)
             prazo de eventual manifestacao de 5 dias, card em
             4. Revisao com "nada a fazer" justificado e so o advogado da causa. Nao trata no SYNC.
  HUMANO     todo o resto, com o motivo.

Chaves no config/.env:
  CONTROLADORIA_AUTO_NIVEL=0        0 desligado | 1 conclui ciencia | 2 + cadastra prazos
  CONTROLADORIA_AUTO_CONFIANCA=0.8  confianca minima do motor para CADASTRAR

Uso:
  python SYNC/controladoria_auto.py               simula (nao grava nada no SYNC nem em tarefas)
  python SYNC/controladoria_auto.py --aplicar     executa o que o nivel do .env permite
  python SYNC/controladoria_auto.py --atualizar   puxa do SYNC antes (se o servidor nao estiver rodando)
  python SYNC/controladoria_auto.py --data 2026-11-23 --aplicar   reprocessa so as publicacoes desse dia

Sempre grava a planilha do que fez (ou faria) em SISTEMA/backend/relatorios_controladoria/.
"""
import argparse
import csv
import json
import logging
import os
import secrets
import sqlite3
import sys
import time
from datetime import datetime
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
BACKEND = RAIZ / 'SISTEMA' / 'backend'
sys.path.insert(0, str(BACKEND))
# este script nao emite login; so evita que o config recuse subir sem JWT_SECRET
os.environ.setdefault('JWT_SECRET', secrets.token_urlsafe(48))
sys.path.insert(0, str(Path(__file__).resolve().parent))          # controladoria_pecas
from dotenv import load_dotenv  # noqa: E402
load_dotenv(RAIZ / 'config' / '.env')

logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(message)s')
log = logging.getLogger('controladoria_auto')

from app.config import settings  # noqa: E402
from app.routers import controladoria as C  # noqa: E402
from app import motor_tarefas as MT  # noqa: E402
from app.controladoria_motor import contato_cliente as CC  # noqa: E402

POR = 'Controladoria automatica'
# Atos genericos demais para abrir cadeia sem uma pessoa olhar.
ATOS_SO_HUMANO = {'MANIFESTACAO GENERICA', 'PROCESSO SIGILOSO'}
PASTA_REL = BACKEND / 'relatorios_controladoria'


def _cfg(nome, padrao):
    v = getattr(settings, nome, None)
    if v in (None, ''):
        v = os.environ.get(nome, padrao)
    return v


def _garantir_tabelas(con):
    con.execute('CREATE TABLE IF NOT EXISTS sync_intim_tratamento (id INTEGER PRIMARY KEY, tratada INTEGER, '
                'por TEXT, regra TEXT, motivo TEXT, criado_em REAL)')
    con.execute('CREATE TABLE IF NOT EXISTS controladoria_auto_log (id INTEGER PRIMARY KEY AUTOINCREMENT, '
                'intimacao_id INTEGER, processo TEXT, acao TEXT, motivo TEXT, aplicado INTEGER, '
                'detalhe TEXT, em REAL)')
    con.execute('CREATE TABLE IF NOT EXISTS controladoria_segurar (intimacao_id INTEGER PRIMARY KEY, motivo TEXT, '
                'por TEXT, em REAL)')
    con.commit()


def decidir(con, it, m, nivel, conf_min, uf, fila=None, do_dia=True):
    """(acao, motivo, etapas). Nunca grava nada (so anota em m['despacho_inicial']).
    do_dia=False: publicacao antiga ainda pendente no SYNC; a regra do despacho inicial nao se aplica a ela."""
    if it.get('tratada'):
        return 'IGNORAR', 'ja tratada no SYNC', []
    # SEGURADAS a pedido do Dr. Thiago: nunca concluir sozinha (tabela controladoria_segurar, 26/11/2026)
    seg = con.execute('SELECT motivo FROM controladoria_segurar WHERE intimacao_id=?', (int(it['id']),)).fetchone()
    if seg:
        return 'HUMANO', 'segurada a pedido: %s' % (seg[0] or 'nao concluir automaticamente'), []
    if not m:
        return 'HUMANO', 'motor sem resultado', []
    # DESPACHO INICIAL (Dr. Thiago, 10/12/2026): nunca ciencia nem cadeia automatica. Prazo de eventual manifestacao
    # de 5 dias, card em Revisao com "nada a fazer" justificado e o advogado da causa decide.
    # SO publicacoes do dia (Dr. Thiago, 10/12/2026): sem isso, 11 intimacoes antigas pendentes no SYNC eram
    # reprocessadas a cada 30 min e duas foram para a fila da producao (acervo antigo nao se varre).
    try:
        from app.controladoria_motor import despacho_inicial as DI
        e_inicial, mot = DI.reconhecer(con, it, m, fila) if do_dia else (False, '')
        if e_inicial:
            m['despacho_inicial'] = dict(DI.prazos(it, m), motivo=mot)
            if m['despacho_inicial'].get('cabe'):
                return 'INICIAL', 'despacho inicial: %s; CABE MANIFESTAÇÃO (prazo nosso explícito: %s)' % (
                    mot, m.get('ato')), []
            return 'INICIAL', 'despacho inicial: %s' % mot, []
    except Exception as e:
        log.warning('despacho inicial %s: %s', it.get('id'), e)
    if m.get('sugestao_conclusao'):
        s = m['sugestao_conclusao']
        # ciencia pura: quem fez o pedido que gerou o despacho? Se foi o ESCRITORIO, uma pessoa confere se o que
        # pedimos foi atendido; resposta a pedido da parte contraria segue como ciencia (Dr. Thiago, 26/11/2026)
        if str(s.get('rotulo') or '').lower().startswith('ciencia'):
            try:
                from app.controladoria_motor import autor_peticao as AP
                qp = AP.quem_peticionou(it.get('processo'), it.get('data'))
            except Exception as e:
                qp = {'autor': 'desconhecido'}
                log.warning('autor da peticao %s: %s', it.get('processo'), e)
            if qp.get('autor') == 'nosso':
                return 'HUMANO', ('ciencia, mas o despacho responde a peticao NOSSA juntada em %s: conferir se o pedido '
                                  'foi atendido antes de concluir' % qp.get('data')), []
        return 'CONCLUIR', '%s: %s' % (s.get('rotulo'), s.get('motivo')), []
    falta = []
    if m.get('titularidade') != 'NOSSO':
        falta.append('titularidade %s' % m.get('titularidade'))
    if (m.get('confianca') or 0) < conf_min:
        falta.append('confianca %.2f < %.2f' % (m.get('confianca') or 0, conf_min))
    if not m.get('vencimento'):
        falta.append('sem vencimento calculado')
    elif str(m['vencimento'])[:10] <= datetime.now().strftime('%Y-%m-%d'):
        # vencido ou vence hoje: abrir cadeia de 5 etapas nao adianta; e caso de alguem olhar JA
        falta.append('URGENTE: prazo vence/venceu em %s' % str(m['vencimento'])[:10])
    if m.get('trilha') not in ('PECA', 'MEIO'):
        falta.append('trilha %s' % m.get('trilha'))
    if not (m.get('cliente') or '').strip():
        falta.append('cliente nao identificado (sem pasta para a peca)')
    if m.get('ato') in ATOS_SO_HUMANO:
        falta.append('ato generico (%s)' % m.get('ato'))
    if m.get('sigiloso') or m.get('teor_fora_do_djen'):
        falta.append('sigilo ou teor fora do DJEN')
    if (m.get('segredo') or {}).get('sem_acesso') and not m.get('sigiloso'):
        # segredo de justica sem acesso aos autos (07/12/2026): o prazo veio so do texto da publicacao
        falta.append('segredo de justica sem acesso aos autos: conferir nos autos')
    if (m.get('conferencia') or {}).get('condicao') or (m.get('conferencia') or {}).get('vigiar_em'):
        falta.append('prazo condicionado ou da parte contraria')
    if falta:
        return 'HUMANO', '; '.join(falta), []
    ja = MT.ja_cadastrado(con, it['id'], it.get('processo'))
    if ja.get('tarefas'):
        return 'IGNORAR', 'cadeia ja cadastrada (%d tarefa(s))' % len(ja['tarefas']), []
    if C._cadeia_gemea(con, it['id'], it.get('processo'), m):
        return 'IGNORAR', 'gemea de cadeia ja aberta no processo', []
    cad = MT.cadeia_para(m, it, uf=uf)
    etapas = cad.get('etapas') or []
    if not etapas:
        return 'HUMANO', 'motor nao montou cadeia: %s' % (cad.get('motivo_sem_cadeia') or '?'), []
    return 'CADASTRAR', 'prazo nosso, confianca %.2f, %s' % (m.get('confianca'), m.get('ato')), etapas


def aplicar(con, it, m, acao, motivo, etapas, uf, segura_irma=False):
    if acao == 'CONCLUIR' and segura_irma:
        # O SYNC trata a PUBLICACAO inteira: concluir esta copia la marcava tratada tambem a copia NOSSA, antes de o
        # motor decidir sobre ela (caso 1001781-30.2026.5.02.0040, 25/11/2026). Ate a outra copia ter decisao, esta
        # fica concluida so no sistema, e o card da publicacao (o mesmo das duas copias) nao vai para Mero Expediente.
        con.execute('INSERT OR REPLACE INTO sync_intim_tratamento(id,tratada,por,regra,motivo,criado_em) '
                    'VALUES(?,?,?,?,?,?)', (int(it['id']), 1, POR, 'auto-ciencia-local', motivo[:300], time.time()))
        con.commit()
        return ('concluida SO NO SISTEMA: a outra copia desta publicacao aguarda decisao (o SYNC trataria as duas); '
                'card nao movido')
    if acao == 'CONCLUIR':
        C._sync_tratar(it['id'])
        con.execute('INSERT OR REPLACE INTO sync_intim_tratamento(id,tratada,por,regra,motivo,criado_em) '
                    'VALUES(?,?,?,?,?,?)', (int(it['id']), 1, POR, 'auto-ciencia', motivo[:300], time.time()))
        con.commit()
        C._cache_marca_tratadas([it['id']], True)
        if str(motivo).lower().startswith('ja conferida'):
            # ja conferida = ha tarefa aberta para esta publicacao: o card pertence a essas tarefas e NAO vai para
            # Mero Expediente (memoriais da 1001409-83.2026.8.26.0001 quase sairam da Revisao, 24/11/2026)
            return 'tratada no SYNC (ja conferida: card mantido onde esta)'
        try:
            import controladoria_pecas as CP
            card = CP.card_para_mero_expediente(it.get('processo'), it.get('data'), motivo)
            return 'tratada no SYNC' + (', card %s em MERO EXPEDIENTE' % card if card else ', sem card no Infinitum')
        except Exception as e:
            return 'tratada no SYNC (Infinitum falhou: %s)' % str(e)[:120]
    if acao == 'INICIAL':
        di = m.get('despacho_inicial') or {}
        if not di.get('cabe'):
            return 'despacho inicial N/F: card em Revisão com o advogado da causa (eventual manifestação até %s)' % (
                di.get('fatal') or '?')
        import controladoria_pecas as CP
        cp = CP.con()
        try:
            n = CP.enfileirar(cp, it, dict(m, vencimento=di.get('fatal') or m.get('vencimento'),
                                            prazo_fatal_interno=di.get('interno') or m.get('prazo_fatal_interno')))
        finally:
            cp.close()
        return 'despacho inicial: CABE MANIFESTAÇÃO (%s), petição na fila #%s' % (m.get('ato'), n)
    if acao == 'CADASTRAR':
        from app import agenda_google as AG
        rel = MT.cadastrar(con, it, m, etapas, POR, True, AG if AG.disponivel() else None, uf,
                           'Cadastro automatico da controladoria. Conferir e concluir a intimacao na tela.')
        txt = '%d tarefa(s)%s' % (len(rel.get('tarefas') or []),
                                  ', PF %s' % rel['pf'].get('evento_id') if rel.get('pf') else '')
        # o que e peca (trilha PECA ou peticao de meio) vai para a fila da producao automatica
        # pauta de julgamento tambem: a producao redige os MEMORIAIS e a equipe decide se apresenta (24/11/2026)
        if m.get('trilha') in ('PECA', 'MEIO'):
            import controladoria_pecas as CP
            cp = CP.con()
            try:
                txt += ', peca na fila #%s' % CP.enfileirar(cp, it, m)
            finally:
                cp.close()
        return txt
    return ''


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--aplicar', action='store_true', help='executa (sem isto so simula)')
    ap.add_argument('--atualizar', action='store_true', help='puxa do SYNC antes de decidir')
    ap.add_argument('--nivel', type=int, help='sobrepoe CONTROLADORIA_AUTO_NIVEL')
    ap.add_argument('--data', help='AAAA-MM-DD: roda so as publicacoes dessa data (disponibilizacao), como se fosse o dia')
    a = ap.parse_args()

    nivel = a.nivel if a.nivel is not None else int(_cfg('CONTROLADORIA_AUTO_NIVEL', 0) or 0)
    conf_min = float(_cfg('CONTROLADORIA_AUTO_CONFIANCA', 0.8) or 0.8)
    aplicando = a.aplicar and nivel > 0
    log.info('nivel %s | confianca minima %.2f | %s', nivel, conf_min, 'APLICANDO' if aplicando else 'SIMULACAO')

    if a.atualizar:
        C.refresh_cache()

    con = C._cache_con()
    con.row_factory = sqlite3.Row
    _garantir_tabelas(con)
    MT.garantir(con)
    MT.garantir_historico(con)

    intims = (C.cache_get('intimacoes') or {}).get('intimacoes') or []
    # copias da captura do proprio Infinitum (cards duplicados das 12h56, 10/12/2026): fecha em Mero Expediente o que
    # ja veio pelo SYNC e ja tem card nosso; o que o SYNC nao pegou fica aberto
    try:
        import controladoria_pecas as CP
        todas = C._get_all('/intimacoes', 'intimacoes', {'status': 'todas', 'dias': 15}).get('intimacoes', [])
        for d in CP.fechar_capturas_duplicadas(todas, aplicar=aplicando):
            log.info('captura do Infinitum %s %s: card %s (%s) = copia do card %s',
                     'FECHADA' if aplicando else 'fecharia', d['processo'], d['card'], d['titulo'], d['dono'])
    except Exception as e:
        log.warning('capturas duplicadas do Infinitum: %s', e)
    if not intims:
        log.warning('cache sem intimacoes (o servidor ja puxou do SYNC? use --atualizar)')
        return
    motor = C._motor_sombra(con, intims)
    C._sugerir_conclusao(con, intims, motor)

    linhas, cont = [], {}
    cp_cards = None
    hoje = datetime.now().strftime('%Y-%m-%d')
    if a.data:      # reprocessar um dia (testes, 25/11/2026): so as publicacoes da data, tratadas como do dia
        hoje = a.data
        intims = [it for it in intims if str(it.get('data') or '')[:10] == a.data]
        log.info('so as publicacoes de %s: %d pendente(s)', a.data, len(intims))
        if not intims:
            return
    # 1a passada: decide TODAS antes de aplicar qualquer uma, para saber se a outra copia da mesma publicacao
    # (mesmo processo, mesma data) tambem sera concluida (25/11/2026)
    decisoes = {}
    for it in intims:
        m = motor.get(it.get('id')) or {}
        # mesmo criterio do card (abaixo): publicada ou capturada hoje
        do_dia = hoje in (str(it.get('data') or '')[:10], '' if a.data else str(it.get('capturado_em') or '')[:10])
        try:
            decisoes[it.get('id')] = decidir(con, it, m, nivel, conf_min, C._uf_da_intimacao(it), intims, do_dia)
        except Exception as e:
            decisoes[it.get('id')] = ('HUMANO', 'erro ao decidir: %s' % str(e)[:150], [])
    grupos = {}
    for it in intims:
        grupos.setdefault((it.get('processo'), str(it.get('data') or '')[:10]), []).append(it.get('id'))

    for it in intims:
        m = motor.get(it.get('id')) or {}
        uf = C._uf_da_intimacao(it)
        acao, motivo, etapas = decisoes[it.get('id')]
        irmas = [i for i in grupos[(it.get('processo'), str(it.get('data') or '')[:10])] if i != it.get('id')]
        segura_irma = acao == 'CONCLUIR' and any(decisoes[i][0] not in ('CONCLUIR', 'IGNORAR') for i in irmas)
        # despacho inicial (10/12/2026): sempre registrado no log (a proxima publicacao do processo nao e mais
        # "a primeira"); com prazo nosso, a peticao vai para a fila da producao
        permitido = (acao in ('CONCLUIR', 'INICIAL') and nivel >= 1) or (acao == 'CADASTRAR' and nivel >= 2)
        resultado = ''
        if aplicando and permitido:
            try:
                resultado = aplicar(con, it, m, acao, motivo, etapas, uf, segura_irma)
                MT.historico(con, 'intimacao', it['id'], 'auto-' + acao.lower(), resultado or motivo, POR)
            except Exception as e:
                resultado = 'FALHOU: %s' % str(getattr(e, 'detail', e))[:200]
                log.warning('%s %s: %s', acao, it.get('id'), resultado)
            con.execute('INSERT INTO controladoria_auto_log(intimacao_id,processo,acao,motivo,aplicado,detalhe,em) '
                        'VALUES(?,?,?,?,?,?,?)', (it.get('id'), it.get('processo'), acao, motivo[:500],
                                                 0 if resultado.startswith('FALHOU') else 1, resultado, time.time()))
            con.commit()
        elif acao in ('CONCLUIR', 'CADASTRAR'):
            resultado = 'faria (simulacao)' if permitido or not aplicando else 'fora do nivel %s' % nivel
            if segura_irma:
                resultado += ' - so no sistema: a outra copia desta publicacao aguarda decisao'
        # TODA publicacao ganha card no Infinitum com o advogado responsavel (a equipe, 24/11/2026)
        # so as publicacoes DO DIA (a equipe, 24/11/2026): o acervo antigo nao vira card em massa
        do_dia = hoje in (str(it.get('data') or '')[:10], '' if a.data else str(it.get('capturado_em') or '')[:10])
        # tarefa ADMINISTRATIVA (a equipe, 25/11/2026): prazo nosso que depende do cliente -> o card do prazo vai
        # para a fase 2 (em solicitacao de documentos) com o administrativo junto, que pede a empresa no mesmo dia
        contato = None
        if acao in ('CADASTRAR', 'HUMANO'):
            try:
                contato = CC.pedido(m, '%s\n%s' % (it.get('texto') or '', it.get('resumo') or ''))
            except Exception as e:
                log.warning('contato da intimacao %s: %s', it.get('id'), e)
        if contato:
            m['contato_cliente'] = contato
        # copia contraria segurada: o card e o mesmo da copia NOSSA; quem decide o card e a outra copia
        # despacho inicial (10/12/2026): card em Revisao com o advogado da causa; a intimacao fica aberta no SYNC
        if aplicando and do_dia and acao in ('CONCLUIR', 'CADASTRAR', 'HUMANO', 'INICIAL') \
                and not resultado.startswith('FALHOU') and not segura_irma:
            try:
                import controladoria_pecas as CP
                if cp_cards is None:
                    cp_cards = CP.con()
                ref = CP.garantir_card(cp_cards, it, m,
                                       acao if (permitido or acao in ('HUMANO', 'INICIAL')) else 'HUMANO', motivo)
                resultado = (resultado + ' | ' if resultado else '') + ref
                if contato and ref.endswith(('criado', 'atualizado')):
                    resultado += ' (em solicitação de documentos)'
                elif ref and not ref.endswith(('criado', 'atualizado')):
                    resultado += ' (já existia, mantido)'
            except Exception as e:
                log.warning('card da intimacao %s: %s', it.get('id'), e)
                resultado = (resultado + ' | ' if resultado else '') + 'card FALHOU: %s' % str(e)[:120]
        cont[acao] = cont.get(acao, 0) + 1
        linhas.append({
            'id': it.get('id'), 'processo': it.get('processo'), 'tribunal': it.get('tribunal'),
            'data': str(it.get('data') or '')[:10], 'ato': m.get('ato'), 'trilha': m.get('trilha'),
            'titularidade': m.get('titularidade'), 'confianca': m.get('confianca'),
            'vencimento': (m.get('despacho_inicial') or {}).get('fatal') or m.get('vencimento'),
            'fatal_interno': (m.get('despacho_inicial') or {}).get('interno') or m.get('prazo_fatal_interno'),
            'cliente': m.get('cliente'), 'acao': acao, 'motivo': motivo, 'resultado': resultado,
            'contato_cliente': (contato or {}).get('pedir') or '',
            'etapas': ' > '.join('%s (%s)' % (e.get('tipo'), e.get('para') or '') for e in etapas),
            'resumo': str(it.get('resumo') or it.get('texto') or '')[:300].replace('\n', ' '),
        })
    con.close()

    PASTA_REL.mkdir(exist_ok=True)
    for velho in PASTA_REL.glob('controladoria_*.csv'):   # guarda 7 dias
        if time.time() - velho.stat().st_mtime > 7 * 86400:
            velho.unlink(missing_ok=True)
    arq = PASTA_REL / ('controladoria_%s_%s.csv' % (datetime.now().strftime('%Y%m%d_%H%M'),
                                                    'aplicado' if aplicando else 'simulacao'))
    with open(arq, 'w', newline='', encoding='utf-8-sig') as f:
        w = csv.DictWriter(f, fieldnames=list(linhas[0].keys()), delimiter=';')
        w.writeheader()
        w.writerows(linhas)
    log.info('resumo: %s | planilha: %s', json.dumps(cont, ensure_ascii=False), arq)


if __name__ == '__main__':
    main()
