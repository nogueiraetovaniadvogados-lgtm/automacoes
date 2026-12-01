#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Robôs do Infinitum (N&T), rodando neste computador pelo Agendador de Tarefas do Windows.

1. ONBOARDING -> PROCESSOS: card que chega em "CONCLUSÃO" no 02. Onboarding ganha um card na fase
   "00. Novo caso" do quadro de processos da área (Família, Execução de Família, Trabalhista,
   Previdenciário, Administrativo ou Outros), já com cliente, produto, pasta e o resumo do onboarding.
   Polo e Via ficam para o advogado confirmar (são obrigatórios para sair da 00).
2. REUNIÕES -> AGENDA: reunião marcada no 01. Funil de vendas ("Data da reunião" / "Nova data da
   reunião") ou no 02. Onboarding ("Data e horário da reunião") vira evento na agenda da Organização.
   Se a data mudar, o evento é atualizado (não duplica).

Não manda WhatsApp (o aviso ao cliente é a automação da própria tela do Infinitum).
Idempotente: o que já foi feito fica em config/robo_infinitum_estado.json.

Uso:
    python robo_infinitum.py --ensaio     # mostra o que faria, sem gravar
    python robo_infinitum.py              # faz de verdade
"""
import json
import os
import re
import sys
import time
import unicodedata
from datetime import datetime, timedelta, timezone

import requests

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
from dotenv import load_dotenv  # noqa: E402

load_dotenv(os.path.join(AQUI, '..', 'config', '.env'))
import infinitum_integration as I  # noqa: E402

ENSAIO = '--ensaio' in sys.argv
ESTADO = os.path.join(AQUI, '..', 'config', 'robo_infinitum_estado.json')
LOG = os.path.join(AQUI, '..', 'logs', 'robo_infinitum.log')
ORG = '5c320f43-078a-4d4d-87e0-34c4582b864e'
CAL_ORG = '39103957-07ff-4abe-8cc5-95da5ecf53a2'
CLI_DB = '388a3e0e-9e5d-46d9-ad6c-4102338e2f49'

POP_FUNIL = '238b6e51-9271-4838-9a33-c4f437d381a9'
POP_ONB = 'f292c335-11eb-49f7-8bca-f080fc0f765c'
FASE_ONB_CONCLUSAO = '80abcca8-fd58-4e65-a79b-1f777c5d31b4'
QUADROS = {  # chave: (pop, fase 00, responsável)
    'fam': ('abd90971-83be-4ac5-9986-d20adb443b18', 'Wagner'),
    'fex': ('15bcd3e8-2a85-44f2-a89d-7eaf080c04ce', 'Wagner'),
    'trb': ('b65ab16b-8030-488f-b8e4-da6879ec5b14', 'Thiago'),
    'prv': ('d7cd8d85-65f3-48f2-b130-f8a5aa5452e6', 'João Guilherme'),
    'adm': ('6f14b0d4-699f-4aef-a2e1-f98532125e7c', 'Thiago'),
    'out': ('000c0946-4389-4a97-9099-461c99995824', 'Thiago'),
}
REUNIOES = [  # (pop, rótulo do campo, tipo de reunião, responsável no título)
    (POP_FUNIL, 'Data da reunião', 'Reunião comercial', 'Rafaela'),
    (POP_FUNIL, 'Nova data da reunião', 'Reunião comercial (remarcada)', 'Rafaela'),
    (POP_ONB, 'Data e horário da reunião', 'Reunião de onboarding', 'Regiane/Evania'),
]
B = I.INFINITUM_BASE
H = I.get_headers()


def log(msg):
    linha = '%s %s%s' % (datetime.now().strftime('%Y-%m-%d %H:%M:%S'), '[ENSAIO] ' if ENSAIO else '', msg)
    print(linha, flush=True)
    os.makedirs(os.path.dirname(LOG), exist_ok=True)
    with open(LOG, 'a', encoding='utf-8') as fh:
        fh.write(linha + '\n')


def api(metodo, caminho, corpo=None, params=None):
    p = dict(params or {}, organization_id=ORG)
    for t in range(5):
        r = requests.request(metodo, B + caminho, headers=H, json=corpo, params=p, timeout=40)
        time.sleep(2.6)
        if r.status_code == 429 or r.status_code >= 500:
            time.sleep(15 * (t + 1))
            continue
        break
    try:
        return r.status_code, r.json()
    except Exception:
        return r.status_code, r.text


def N(s):
    return unicodedata.normalize('NFKD', str(s or '')).encode('ascii', 'ignore').decode().upper()


def carregar_estado():
    try:
        return json.load(open(ESTADO, encoding='utf-8'))
    except Exception:
        return {'onboarding': {}, 'reunioes': {}}


def salvar_estado(e):
    if not ENSAIO:
        json.dump(e, open(ESTADO, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)


def valor(card, rotulo):
    for v in card.get('values') or []:
        if (v.get('field_label') or v.get('label')) == rotulo and v.get('value') not in (None, '', '[]'):
            return v.get('value')


def lista(v):
    if v in (None, ''):
        return []
    if isinstance(v, list):
        return v
    try:
        j = json.loads(v)
        return j if isinstance(j, list) else [j]
    except Exception:
        return [x.strip() for x in str(v).split(',') if x.strip()]


def registro(v):
    try:
        j = json.loads(v) if isinstance(v, str) else v
        j = j[0] if isinstance(j, list) and j else j
        return j if isinstance(j, dict) and j.get('record_id') else None
    except Exception:
        return None


# ---------------------------------------------------------------- 1. Onboarding -> Processos
def quadro_e_tipo(card):
    assunto = N(valor(card, 'Qual o assunto da demanda?'))
    prods = [N(x) for x in lista(valor(card, 'Produto contratado')) + lista(valor(card, 'Produto'))]
    texto = ' '.join(prods) + ' ' + N(valor(card, 'Escopo contratado')) + ' ' + N(valor(card, 'Tipo / assunto'))
    if 'EXECUCAO DE ALIMENTOS' in texto:
        return 'fex', 'Execução de alimentos'
    if assunto == 'TRABALHISTA' or 'TRABALHISTA' in texto:
        return 'trb', 'Reclamação trabalhista'
    if assunto == 'FAMILIA' or any(w in texto for w in ('ALIMENTOS', 'DIVORCIO', 'SUCESS', 'INVENT', 'GUARDA', 'CONVIV')):
        if 'REVIS' in texto: return 'fam', 'Revisão de alimentos'
        if 'EXONER' in texto: return 'fam', 'Exoneração de alimentos'
        if 'FIXACAO' in texto: return 'fam', 'Fixação de alimentos'
        if 'COMBO' in texto: return 'fam', 'Combo consensual (divórcio, guarda e alimentos)'
        if 'DIVORCIO' in texto: return 'fam', 'Divórcio'
        if 'SUCESS' in texto or 'INVENT' in texto: return 'fam', 'Inventário'
        if 'GUARDA' in texto or 'CONVIV' in texto: return 'fam', 'Regulamentação de guarda / convivência'
        if 'ABANDONO' in texto: return 'fam', 'Abandono afetivo'
        return 'fam', 'Outros'
    if any(w in texto for w in ('PREVIDENC', 'INSS', 'APOSENT', 'BPC', 'LOAS', 'AUXILIO')):
        return 'prv', None
    if 'CONTRATO' in texto or 'ADMINISTRATIV' in texto:
        return 'adm', 'Contratos' if 'CONTRATO' in texto else 'Outros'
    if 'CRIMIN' in texto or 'PENAL' in texto:
        return 'out', 'Criminal'
    if 'TRIBUT' in texto or 'FISCAL' in texto:
        return 'out', 'Tributário'
    return 'out', 'Cível'


CAMPOS = {}


def campos(pop):
    if pop not in CAMPOS:
        CAMPOS[pop] = I.listar_campos(pop)
        time.sleep(2.6)
    return CAMPOS[pop]


def fase00(pop):
    for f in I.listar_fases(pop):
        if f['name'].startswith('00.'):
            time.sleep(2.6)
            return f['id']


def onboarding(estado):
    cards = [c for c in I.listar_cards(POP_ONB) if c.get('phase_id') == FASE_ONB_CONCLUSAO]
    time.sleep(2.6)
    for resumo in cards:
        cid = resumo['id']
        if cid in estado['onboarding']:
            continue
        card = I.buscar_card(cid); time.sleep(2.6)
        k, tipo = quadro_e_tipo(card)
        pop, resp = QUADROS[k]
        cli = registro(valor(card, 'Cliente'))
        nome = (cli or {}).get('title') or card['title']
        titulo = 'Sem número — %s' % nome.upper()
        partes = []
        for rot in ('Produto contratado', 'Escopo contratado', 'Demandas relacionadas NÃO incluídas',
                    'Diagnóstico jurídico e estratégia (resumo do Closer)', 'Expectativa relevante do cliente',
                    'Qual a principal expectativa do cliente com o trabalho?', 'Objeção ou alerta',
                    'Existe audiência, intimação, prazo ou situação urgente ainda não informada?',
                    'Existe uma questão que depende de decisão do advogado?', 'Próximo passo do escritório',
                    'Situação geral da documentação', 'Situação financeira'):
            v = valor(card, rot)
            if v:
                partes.append('%s: %s' % (rot, ', '.join(lista(v)) if str(v).startswith('[') else v))
        resumo_txt = 'Vindo do Onboarding (card %s) em %s.\n%s' % (cid, datetime.now().strftime('%d/%m/%Y'), '\n'.join(partes))
        urg = valor(card, 'Existe audiência, intimação, prazo ou situação urgente ainda não informada?')
        vals = []
        cs = campos(pop)

        def put(rot, v, tipo_campo=None, form=None):
            for c in cs:
                if c['label'] == rot and (tipo_campo is None or c['type'] == tipo_campo) and (form is None or bool(c.get('is_form_field')) == form):
                    if v not in (None, ''):
                        vals.append({'field_id': c['id'], 'value': v})
                    return
        put('Título', titulo, form=True); put('Título do caso', titulo, form=True); put('Cliente', nome.upper(), form=True)
        if cli:
            rv = json.dumps({'record_id': cli['record_id'], 'title': cli.get('title') or nome}, ensure_ascii=False)
            put('Cliente', rv, tipo_campo='database'); put('Cliente (cadastro)', rv, tipo_campo='database')
        put('Tipo de ação', tipo, form=False)
        put('Advogado responsável', resp)
        put('Link da pasta do cliente', valor(card, 'Link da pasta do cliente'))
        put('Resumo CS → Jurídico', resumo_txt[:4000])
        if urg and N(urg) not in ('NAO', ''):
            put('Urgência ou prazo conhecido', 'O Onboarding marcou: %s. Conferir no card do Onboarding.' % urg)
        if ENSAIO:
            log('ONBOARDING -> %s | %s | tipo=%s | %d campos' % (k, titulo, tipo, len(vals)))
            continue
        st, j = api('POST', '/cards', {'organization_id': ORG, 'pop_id': pop, 'phase_id': fase00(pop), 'title': titulo, 'values': vals})
        if st >= 300:
            log('ERRO ao criar card de processos para %s: %s %s' % (cid, st, str(j)[:300]))
            continue
        novo = (j.get('data') or j)['id']
        api('PUT', '/cards/%s' % novo, {'organization_id': ORG, 'values': vals})
        estado['onboarding'][cid] = {'novo': novo, 'quadro': k, 'quando': datetime.now().isoformat(timespec='seconds')}
        salvar_estado(estado)
        log('ONBOARDING -> %s | card %s criado na 00 (%s)' % (k, novo, titulo))


# ---------------------------------------------------------------- 2. Reuniões -> Agenda
def para_utc(v):
    """O campo guarda a hora de Brasília sem fuso (ex.: 2026-11-28T18:15:00)."""
    v = str(v).replace('Z', '')[:19]
    dt = datetime.strptime(v, '%Y-%m-%dT%H:%M:%S')
    return dt + timedelta(hours=3)


def reunioes(estado):
    agora = datetime.now(timezone.utc).replace(tzinfo=None)
    por_pop = {}
    for pop, rot, tipo, resp in REUNIOES:
        if pop not in por_pop:
            por_pop[pop] = I.listar_cards(pop); time.sleep(2.6)
        for c in por_pop[pop]:
            v = valor(c, rot)
            if not v:
                continue
            try:
                ini = para_utc(v)
            except Exception:
                continue
            if ini < agora - timedelta(hours=2):
                continue  # reunião que já passou
            chave = '%s|%s' % (c['id'], rot)
            ja = estado['reunioes'].get(chave)
            if ja and ja.get('valor') == v:
                continue
            link = valor(c, 'Link da reunião') or ''
            corpo = {'organization_id': ORG, 'calendar_id': CAL_ORG, 'all_day': False, 'visibility': 'organization',
                     'title': '[%s] %s — %s' % (resp, tipo, c['title']),
                     'description': '%s marcada no card "%s".%s\nCriado automaticamente pelo robô do escritório.' % (
                         tipo, c['title'], ('\nLink da reunião: %s' % link) if link else ''),
                     'start': ini.strftime('%Y-%m-%dT%H:%M:%SZ'), 'end': (ini + timedelta(minutes=30)).strftime('%Y-%m-%dT%H:%M:%SZ')}
            if ENSAIO:
                log('AGENDA %s | %s | %s (Brasília)' % ('atualiza' if ja else 'cria', corpo['title'], str(v)[:16]))
                continue
            if ja and ja.get('evento'):
                st, j = api('PUT', '/agenda/events/%s' % ja['evento'], corpo)
                eid = ja['evento'] if st < 300 else None
            else:
                st, j = api('POST', '/agenda/events', corpo)
                eid = (j.get('id') or (j.get('data') or {}).get('id')) if isinstance(j, dict) and st < 300 else None
            if not eid:
                log('ERRO agenda %s: %s %s' % (chave, st, str(j)[:200]))
                continue
            estado['reunioes'][chave] = {'evento': eid, 'valor': v}
            salvar_estado(estado)
            log('AGENDA %s | %s | %s' % ('atualizada' if ja else 'criada', corpo['title'], str(v)[:16]))


def main():
    estado = carregar_estado()
    for etapa in (onboarding, reunioes):
        try:
            etapa(estado)
        except Exception as e:
            log('ERRO em %s: %s' % (etapa.__name__, str(e)[:300]))


if __name__ == '__main__':
    main()
