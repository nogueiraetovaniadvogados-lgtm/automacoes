# -*- coding: utf-8 -*-
"""APLICA AS VALIDACOES DO RELATORIO DA MANHA (novo modelo da controladoria, item 2 - 08/12/2026).

Le as decisoes gravadas pela pagina (SYNC/relatorio_pagina.py) e executa, uma vez por item:

  Aprovado / seguiu a sugestao (sem validacao no prazo):
    CIENCIA   conclui no SYNC e manda o card para MERO EXPEDIENTE
    PRAZO     cadastra a cadeia do motor (tarefas, PF, peca na fila), mesmo com confianca abaixo do limiar
    VIGIA     ciencia: card de conferencia do vigia vai para MERO EXPEDIENTE
    MANTER    prazo sem cadeia possivel (falta vencimento, cliente...): nada automatico, card fica em conferencia
  Nao aprovado + observacao: o Claude le a observacao e devolve UMA acao:
    ciencia | prazo (ato + vencimento ou dias) | instrucao (vai para o card, para a equipe executar)

Espera 5 minutos depois do clique (da tempo de corrigir um clique errado); depois de aplicado, a decisao trava.
Relatorios de teste (teste_*.json) nunca sao aplicados. O resultado fica em manha/<id>.aplic.json.

Uso:
  python SYNC/relatorio_aplicar.py             aplica o que estiver pronto
  python SYNC/relatorio_aplicar.py --simular   mostra o que faria, sem gravar nada
  python SYNC/relatorio_aplicar.py --ja        ignora a espera de 5 minutos
"""
import argparse
import json
import os
import re
import subprocess
import sys
import time
from datetime import date, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import relatorio_manha as RM  # noqa: E402  (carrega .env, backend no path, log)

log = RM.log
ESPERA = 5 * 60
POR = 'Validação do relatório da manhã'


# ------------------------------------------------------------------ arquivos

def arq_aplic(rid):
    return RM.PASTA / ('%s.aplic.json' % rid)


def carregar_aplic(rid):
    a = arq_aplic(rid)
    return json.loads(a.read_text(encoding='utf-8')) if a.exists() else {}


def salvar_aplic(rid, dados):
    a = arq_aplic(rid)
    tmp = a.with_suffix('.tmp')
    tmp.write_text(json.dumps(dados, ensure_ascii=False, indent=1), encoding='utf-8')
    os.replace(tmp, a)


# ------------------------------------------------------------------ o que o Aprovado faz (mostrado na pagina)

def o_que_aprovar_faz(i):
    if i.get('fontes') == ['vigia']:
        return 'VIGIA', 'Aprovar = ciência; o card de conferência do vigia vai para Mero Expediente.'
    acao, bloco = i.get('acao'), i.get('bloco')
    if acao == 'INICIAL':
        # despacho inicial (10/12/2026): quem decide e o advogado da causa; aprovar nao conclui nem cadastra nada
        if 'CABE MANIFESTA' in str(i.get('motivo') or ''):
            return 'INICIAL', ('Aprovar = segue a petição de manifestação já na fila (fatal %s); nada é concluído no SYNC.'
                               % RM._br(i.get('vencimento')))
        return 'INICIAL', ('Aprovar = mantém o card em Revisão com o advogado da causa (eventual manifestação, fatal %s); '
                           'nada é concluído no SYNC.' % RM._br(i.get('vencimento')))
    if acao == 'CONCLUIR' or (bloco in ('conferir', 'mero') and not (i.get('vencimento') and i.get('titularidade') == 'NOSSO')):
        return 'CIENCIA', 'Aprovar = ciência: conclui no SYNC e o card vai para Mero Expediente.'
    if acao == 'IGNORAR':
        return 'NADA', 'Aprovar = nada a fazer.'
    falta = [x for x in ('sem vencimento calculado', 'cliente nao identificado', 'sigilo', 'condicionado')
             if x in str(i.get('motivo') or '')]
    if falta or not i.get('vencimento'):
        return 'MANTER', ('Aprovar não cadastra nada (%s): use Não aprovado e diga o prazo.'
                          % (', '.join(falta) or 'sem vencimento'))
    return 'PRAZO', 'Aprovar = cadastra o prazo (fatal %s) com as tarefas e a peça.' % RM._br(i.get('vencimento'))


# ------------------------------------------------------------------ acesso ao sistema

_ctx = {}


def ctx():
    if not _ctx:
        from app.routers import controladoria as C
        from app import motor_tarefas as MT
        import controladoria_pecas as CP
        import controladoria_auto as CA
        con = C._cache_con()
        import sqlite3
        con.row_factory = sqlite3.Row
        MT.garantir(con)
        MT.garantir_historico(con)
        CA._garantir_tabelas(con)
        _ctx.update(C=C, MT=MT, CP=CP, CA=CA, con=con, cp=CP.con())
    return _ctx


def intimacao(iid):
    """Do cache (pendentes); se ja tratada, do SYNC (ultimos 120 dias)."""
    k = ctx()
    for it in (k['C'].cache_get('intimacoes') or {}).get('intimacoes') or []:
        if str(it.get('id')) == str(iid):
            return it
    if 'todas' not in _ctx:
        _ctx['todas'] = {str(x.get('id')): x for x in k['C']._get_all(
            '/intimacoes', 'intimacoes', {'status': 'todas', 'dias': 120}).get('intimacoes', [])}
    return _ctx['todas'].get(str(iid))


def motor_de(it):
    k = ctx()
    if isinstance(it.get('motor'), dict) and it['motor'].get('ato'):
        return dict(it['motor'])
    return dict((k['C']._motor_sombra(k['con'], [it]) or {}).get(it.get('id')) or {})


def principal(i):
    """A copia que manda (a NOSSA, se houver), com intimacao e motor."""
    melhor = None
    for iid in i.get('ids') or []:
        it = intimacao(iid)
        if not it:
            continue
        m = motor_de(it)
        if melhor is None or (m.get('titularidade') == 'NOSSO' and melhor[1].get('titularidade') != 'NOSSO'):
            melhor = (it, m)
    return melhor or (None, None)


# ------------------------------------------------------------------ acoes

def fazer_ciencia(i, motivo, simular):
    k = ctx()
    feitos = []
    for iid in i.get('ids') or []:
        it = intimacao(iid)
        if not it:
            feitos.append('%s não encontrada no SYNC' % iid)
            continue
        ja = k['MT'].ja_cadastrado(k['con'], iid, it.get('processo'))
        abertas = [t['id'] for t in ja.get('tarefas') or [] if t.get('status') == 'aberta']
        if simular:
            feitos.append('%s: concluiria%s' % (iid, ', cancelaria %d tarefa(s)' % len(abertas) if abertas else ''))
            continue
        if abertas:
            k['con'].execute('UPDATE tarefas SET status=\'cancelada\', atualizado_em=? WHERE id IN (%s)'
                             % ','.join('?' * len(abertas)), [time.time()] + abertas)
            k['con'].commit()
            feitos.append('%d tarefa(s) cancelada(s)' % len(abertas))
        if str(it.get('tratada')).lower() != 'true':
            k['C']._sync_tratar(iid)
            k['C']._cache_marca_tratadas([iid], True)
            k['con'].execute('INSERT OR REPLACE INTO sync_intim_tratamento(id,tratada,por,regra,motivo,criado_em) '
                             'VALUES(?,?,?,?,?,?)', (int(iid), 1, POR, 'validacao-ciencia', motivo[:300], time.time()))
            k['con'].commit()
            feitos.append('%s tratada no SYNC' % iid)
        k['MT'].historico(k['con'], 'intimacao', int(iid), 'validacao-ciencia', motivo[:300], POR)
        k['con'].commit()  # sem commit a transacao ficava aberta e travava as outras conexoes (database is locked, 10/12/2026)
    if not simular and i.get('processo'):
        try:
            card = k['CP'].card_para_mero_expediente(i['processo'], i.get('data'), motivo)
            feitos.append('card %s em Mero Expediente' % card if card else 'sem card no Infinitum')
        except Exception as e:
            feitos.append('card falhou: %s' % str(e)[:120])
    return 'Ciência. ' + '; '.join(feitos)


def fazer_prazo(i, m_novo, motivo, simular):
    k = ctx()
    it, m = principal(i)
    if not it:
        return None, 'intimação não encontrada no SYNC'
    m = dict(m or {})
    m.update({x: y for x, y in (m_novo or {}).items() if y})
    if m_novo:
        m.update(titularidade='NOSSO', confianca=1.0)
    ja = k['MT'].ja_cadastrado(k['con'], it['id'], it.get('processo'))
    if [t for t in ja.get('tarefas') or [] if t.get('status') == 'aberta']:
        if not m_novo:
            return 'Prazo já estava cadastrado (%d tarefa(s)).' % len(ja['tarefas']), None
        return None, 'já há tarefas abertas para esta intimação; a correção vai para o card'
    uf = k['C']._uf_da_intimacao(it)
    etapas = (k['MT'].cadeia_para(m, it, uf=uf) or {}).get('etapas') or []
    if not etapas:
        return None, 'o motor não montou a cadeia para este ato'
    if simular:
        return 'cadastraria %d etapa(s), fatal %s' % (len(etapas), m.get('vencimento')), None
    res = k['CA'].aplicar(k['con'], it, m, 'CADASTRAR', motivo, etapas, uf)
    k['MT'].historico(k['con'], 'intimacao', int(it['id']), 'validacao-prazo', res, POR)
    # commit ANTES do card: o card grava em outra conexao do mesmo sistema_esc.db; com o historico pendente aqui ela
    # dava 'database is locked' (6 cards do relatorio de 09/12 falharam assim em 10/12/2026)
    k['con'].commit()
    try:
        res += ' | ' + k['CP'].garantir_card(k['cp'], it, m, 'CADASTRAR', motivo, forcar=True)
    except Exception as e:
        res += ' | card falhou: %s' % str(e)[:120]
    return 'Prazo cadastrado (fatal %s): %s' % (RM._br(m.get('vencimento')), res), None


def fazer_instrucao(i, texto, simular):
    """A observacao vai para o card, para a equipe executar."""
    k = ctx()
    if simular:
        return 'anotaria no card: %s' % texto[:120]
    if i.get('fontes') == ['vigia'] and str(i.get('resultado') or '').startswith('card '):
        card = i['resultado'].split()[1]
        I, pid, fases = k['CP']._inf()
        I.atualizar_card(card, I.montar_valores(pid, {'Anotações': 'Dr. Thiago (%s): %s' % (
            datetime.now().strftime('%d/%m/%Y %H:%M'), texto)}))
        return 'Instrução anotada no card do vigia %s.' % card
    it, m = principal(i)
    if not it:
        return 'Instrução registrada (intimação não encontrada no SYNC para achar o card).'
    ref = k['CP'].garantir_card(k['cp'], it, m or {}, 'HUMANO', 'Dr. Thiago: %s' % texto, forcar=True)
    k['MT'].historico(k['con'], 'intimacao', int(it['id']), 'validacao-instrucao', texto[:300], POR)
    k['con'].commit()
    return 'Instrução anotada no card (%s), em 1. Publicações para a equipe executar.' % ref


def fazer_vigia_ciencia(i, simular):
    card = str(i.get('resultado') or '').split()[1] if str(i.get('resultado') or '').startswith('card ') else None
    if not card:
        return 'Ciência (sem card do vigia para mover).'
    if simular:
        return 'moveria o card %s para Mero Expediente' % card
    I, pid, fases = ctx()['CP']._inf()
    I.mover_card(card, fases.get('MERO EXPEDIENTE'))
    return 'Ciência: card do vigia %s em Mero Expediente.' % card


# ------------------------------------------------------------------ observacao -> acao (Claude)

def _vencimento(pub, dias, contagem, uf=''):
    from app.controladoria_motor import feriados as FER
    d = pub
    if contagem == 'corridos':
        d = pub + timedelta(days=dias)
        return FER.proximo_dia_util(d, uf, '', incluir_hoje=True)
    n = 0
    while n < dias:
        d += timedelta(days=1)
        if FER.eh_dia_util(d, uf, ''):
            n += 1
    return d


def interpretar(i, obs):
    """Pede ao Claude (assinatura, sem ferramentas) a acao estruturada da observacao."""
    import controladoria_pecas as CP
    pedido = """Você é a controladoria do escritório Nogueira & Tovani. O Dr. Thiago NÃO aprovou a sugestão do sistema
para uma publicação e escreveu uma observação. Traduza a observação em UMA ação. Responda SÓ com um JSON, sem texto fora dele:
{"acao": "ciencia" | "prazo" | "instrucao",
 "ato": "nome do ato/peça em MAIÚSCULAS sem acento, ex. RECURSO ORDINARIO, MANIFESTACAO, EMBARGOS DE DECLARACAO" ou null,
 "vencimento": "AAAA-MM-DD" se a observação der a data fatal, senão null,
 "dias": número de dias do prazo se a observação der dias, senão null,
 "contagem": "uteis" ou "corridos" (padrão "uteis"),
 "peca": true se há peça a redigir,
 "instrucao": texto curto para a equipe executar (sempre preencha),
 "entendi": frase curta do que será feito}
Regras: "ciencia" = só tomar ciência, sem prazo. "prazo" = há prazo nosso com data ou dias. Qualquer outra coisa
(falar com cliente, pedir documento, conferir nos autos, prazo sem data nem dias) = "instrucao". Na dúvida, "instrucao".

Publicação: processo %s | cliente %s | ato que o sistema viu: %s | disponibilização %s | publicação %s
Sugestão do sistema: %s
Teor: %s

Observação do Dr. Thiago: %s
""" % (i.get('processo'), i.get('cliente') or '?', i.get('ato') or '?', i.get('data') or '?',
       i.get('data_publicacao') or '?', i.get('sugestao'), str(i.get('resumo') or '')[:1500], obs)
    env = dict(os.environ)
    env.pop('ANTHROPIC_API_KEY', None)
    sem_plugin = json.dumps({'enabledPlugins': {'rubber-duck@anthropic-plugin-directory': False}})
    r = subprocess.run([CP._claude_exe(), '-p', '--model', 'sonnet', '--settings', sem_plugin, '--allowedTools', ''],
                       input=pedido.encode('utf-8'), capture_output=True, env=env, cwd=str(RM.RAIZ), timeout=240)
    txt = r.stdout.decode('utf-8', 'replace')
    m = re.search(r'\{.*\}', txt, re.S)
    if not m:
        raise RuntimeError('Claude não devolveu JSON: %s' % txt[:200])
    return json.loads(m.group(0))


def aplicar_observacao(i, obs, simular):
    try:
        a = interpretar(i, obs)
    except Exception as e:
        return fazer_instrucao(i, obs, simular) + ' (não consegui interpretar: %s)' % str(e)[:80], None
    acao = a.get('acao')
    entendi = a.get('entendi') or ''
    if acao == 'ciencia':
        if i.get('fontes') == ['vigia']:
            return fazer_vigia_ciencia(i, simular), entendi
        return fazer_ciencia(i, 'Dr. Thiago: %s' % obs, simular), entendi
    if acao == 'prazo' and i.get('ids'):
        venc = a.get('vencimento')
        if not venc and a.get('dias'):
            it, _ = principal(i)
            pub = str((it or {}).get('data_publicacao') or i.get('data') or '')[:10]
            try:
                venc = _vencimento(datetime.strptime(pub, '%Y-%m-%d').date(), int(a['dias']),
                                   a.get('contagem') or 'uteis').isoformat()
            except ValueError:
                venc = None
        if venc:
            from app import motor_tarefas as MT
            vd = datetime.strptime(venc, '%Y-%m-%d').date()
            m_novo = {'vencimento': venc, 'prazo_fatal_interno': MT.uteis_antes(vd, 2).isoformat(),
                      'ato': a.get('ato'), 'trilha': 'PECA' if a.get('peca') else 'MEIO'}
            ok, porque = fazer_prazo(i, m_novo, 'Dr. Thiago: %s' % obs, simular)
            if ok:
                return ok, entendi
            return fazer_instrucao(i, '%s [prazo %s não cadastrado sozinho: %s]' % (
                a.get('instrucao') or obs, RM._br(venc), porque), simular), entendi
    return fazer_instrucao(i, a.get('instrucao') or obs, simular), entendi


# ------------------------------------------------------------------ laco principal

def aplicar_item(i, d, simular):
    if d['decisao'] in ('sim', 'sistema'):
        tipo, _ = o_que_aprovar_faz(i)
        if tipo == 'VIGIA':
            return fazer_vigia_ciencia(i, simular), None
        if tipo == 'CIENCIA':
            if i.get('acao') == 'CONCLUIR' and i.get('ja_feito'):
                return 'Ciência (já feita pela controladoria automática).', None
            return fazer_ciencia(i, 'aprovado na validação: %s' % i.get('sugestao'), simular), None
        if tipo == 'PRAZO':
            ok, porque = fazer_prazo(i, None, 'aprovado na validação', simular)
            return (ok or fazer_instrucao(i, 'Aprovado, mas não cadastrou sozinho: %s' % porque, simular)), None
        if tipo == 'MANTER':
            return 'Nada automático: o card continua em conferência.', None
        if tipo == 'INICIAL':
            return 'Nada automático: card em Revisão com o advogado da causa (despacho inicial).', None
        return 'Nada a fazer.', None
    return aplicar_observacao(i, d.get('obs') or '', simular)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--simular', action='store_true')
    ap.add_argument('--ja', action='store_true', help='sem a espera de 5 minutos')
    a = ap.parse_args()
    agora = datetime.now()
    total = 0
    for arq in sorted(RM.PASTA.glob('*.json')) if RM.PASTA.exists() else []:
        if arq.name.startswith('teste') or arq.name.endswith('.aplic.json'):
            continue
        rel = RM.carregar(arq)
        aplic = carregar_aplic(rel['id'])
        mudou = False
        for i in rel['itens']:
            d = rel['decisoes'].get(i['chave'])
            ant = aplic.get(i['chave']) or {}
            if not d or ant.get('ok') or ant.get('tentativas', 0) >= 3:
                continue
            if d['decisao'] != 'sistema' and not a.ja and \
                    (agora - datetime.fromisoformat(d['em'])).total_seconds() < ESPERA:
                continue
            try:
                res, entendi = aplicar_item(i, d, a.simular)
                ok = True
            except Exception as e:
                res, entendi, ok = 'FALHOU: %s' % str(getattr(e, 'detail', e))[:200], None, False
            log.info('%s %s [%s] -> %s', rel['id'], i.get('processo'), d['decisao'], res)
            total += 1
            if not a.simular:
                aplic[i['chave']] = {'em': datetime.now().isoformat(timespec='seconds'), 'decisao': d['decisao'],
                                     'resultado': res, 'entendi': entendi, 'ok': ok,
                                     'tentativas': ant.get('tentativas', 0) + 1}
                mudou = True
        if mudou:
            salvar_aplic(rel['id'], aplic)
    log.info('aplicador: %d item(ns) %s', total, 'simulado(s)' if a.simular else 'aplicado(s)')


if __name__ == '__main__':
    main()
