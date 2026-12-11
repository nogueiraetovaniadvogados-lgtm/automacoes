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
3. FUNIL -> FORNECEDORES: card do Funil com a etiqueta FORNECEDOR/PARCEIRO ganha card na fase
   "01. Novo contato" do quadro 07. Fornecedores e Parceiros, e o do Funil vai para PERDIDO.
4. FUNIL -> SUPORTE: card do Funil com a etiqueta JÁ É CLIENTE → SUPORTE ganha card em
   "01. Solicitações" do 05. Suporte ao cliente, e o do Funil vai para PERDIDO.
5. FUNIL, IDA E VOLTA: nas fases 01, 03, 06, 08 e 09 o card anda pela resposta da pergunta de saída
   ("Situação do contato", "Para onde vai o card?", "Resultado da repescagem"); "Voltar para a fase
   de origem" usa o histórico do card. Detalhes em saidas_funil().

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
POP_FORN = '7692e7c3-e3d3-4a21-b5f3-b293e7341f02'  # 07. Fornecedores e Parceiros
FASE_FORN_NOVO = '19067cfa-4081-42f9-89a6-9ef1c8364edc'
FASE_FUNIL_PERDIDO = '68b08a11-f009-4a23-8ed1-b69ca19964c2'
TAG_FORNECEDOR = '3bb60913-85c2-4afb-af26-0852b95b3079'  # etiqueta FORNECEDOR/PARCEIRO no Funil
CAMPOS_FORN = {'nome': 'db586256-8e20-4603-9714-c846fb16a367', 'telefone': '10aa1011-9351-4771-bc30-6feaa1958be5',
               'origem': 'a9ff87ba-4733-4cd6-b815-ada253d702e2'}
POP_SUP = 'c864c26a-6f68-469e-82db-fb1e8a65018b'  # 05. Suporte ao cliente
FASE_SUP_NOVO = '321d099e-b1b5-4418-a144-5265b7907db2'  # 01. Solicitações
TAG_SUPORTE = 'ba8f556d-ece0-4dff-8b8c-acdbffc4dca8'  # etiqueta JÁ É CLIENTE → SUPORTE no Funil
CAMPOS_SUP = {'nome': 'ef53e76a-9446-4faa-9fb3-632739b97223', 'whatsapp': 'e4a7a9bc-0983-4919-8dd2-5a4285629233',
              'assunto': 'b308eb3b-f5a2-4918-ad14-51f130f8ae45', 'detalhes': '27dfa598-df43-438e-8879-febb9048f266',
              'obs': 'a6684d68-b105-46e6-9a07-f2af38627ae5'}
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


# ---------------------------------------------------------------- 3. Funil -> Fornecedores e Parceiros
def fornecedores(estado):
    """Card do Funil com a etiqueta FORNECEDOR/PARCEIRO ganha card no quadro 07 e vai para PERDIDO
    (mantendo as etiquetas). Mover para PERDIDO não manda mensagem."""
    feitos = estado.setdefault('fornecedores', {})
    cards = [c for c in I.listar_cards(POP_FUNIL) if TAG_FORNECEDOR in (c.get('tag_ids') or []) and c['id'] not in feitos]
    time.sleep(2.6)
    for c in cards:
        card = I.buscar_card(c['id']); time.sleep(2.6)
        fone = valor(card, 'Qual seu telefone principal (WhatsApp)?')
        nome = valor(card, 'Qual seu nome completo?') or card['title']
        vals = [{'field_id': fid, 'value': v} for fid, v in (
            (CAMPOS_FORN['nome'], nome), (CAMPOS_FORN['telefone'], fone),
            (CAMPOS_FORN['origem'], 'Funil de vendas, card %s (%s)' % (card['id'], card['title']))) if v]
        if ENSAIO:
            log('FORNECEDOR -> 07 | %s | %s' % (card['title'], fone))
            continue
        corpo = {'organization_id': ORG, 'pop_id': POP_FORN, 'phase_id': FASE_FORN_NOVO, 'title': card['title'], 'values': vals}
        if card.get('assignee_ids'):
            corpo['assignee_ids'] = card['assignee_ids']
        st, j = api('POST', '/cards', corpo)
        if st >= 300:
            log('ERRO ao criar card de fornecedor para %s: %s %s' % (card['id'], st, str(j)[:300]))
            continue
        novo = (j.get('data') or j)['id']
        api('PUT', '/cards/%s' % novo, {'organization_id': ORG, 'values': vals})
        st2, j2 = api('PUT', '/cards/%s/move' % card['id'], {'phase_id': FASE_FUNIL_PERDIDO})
        feitos[card['id']] = {'novo': novo, 'perdido': st2 < 300, 'quando': datetime.now().isoformat(timespec='seconds')}
        salvar_estado(estado)
        log('FORNECEDOR -> 07 | card %s criado (%s)%s' % (novo, card['title'], '' if st2 < 300 else ' | ERRO ao mover p/ PERDIDO: %s' % str(j2)[:200]))


# ---------------------------------------------------------------- 4. Funil -> Suporte (cliente antigo)
def suporte(estado):
    """Card do Funil com a etiqueta JÁ É CLIENTE → SUPORTE ganha card em "01. Solicitações" do 05. Suporte
    ao cliente e o do Funil vai para PERDIDO. Não marca "enviar confirmação" (não dispara WhatsApp)."""
    feitos = estado.setdefault('suporte', {})
    cards = [c for c in I.listar_cards(POP_FUNIL) if TAG_SUPORTE in (c.get('tag_ids') or []) and c['id'] not in feitos]
    time.sleep(2.6)
    for c in cards:
        card = I.buscar_card(c['id']); time.sleep(2.6)
        fone = valor(card, 'Qual seu telefone principal (WhatsApp)?')
        nome = valor(card, 'Qual seu nome completo?') or card['title']
        obs = 'Veio do Funil de vendas (card %s, "%s") em %s: a atendente marcou que já é cliente.' % (
            card['id'], card['title'], datetime.now().strftime('%d/%m/%Y %H:%M'))
        vals = [{'field_id': fid, 'value': v} for fid, v in (
            (CAMPOS_SUP['nome'], nome), (CAMPOS_SUP['whatsapp'], fone), (CAMPOS_SUP['assunto'], 'Outro'),
            (CAMPOS_SUP['detalhes'], obs), (CAMPOS_SUP['obs'], obs)) if v]
        if ENSAIO:
            log('SUPORTE <- FUNIL | %s | %s' % (card['title'], fone))
            continue
        corpo = {'organization_id': ORG, 'pop_id': POP_SUP, 'phase_id': FASE_SUP_NOVO, 'title': card['title'], 'values': vals}
        if card.get('assignee_ids'):
            corpo['assignee_ids'] = card['assignee_ids']
        st, j = api('POST', '/cards', corpo)
        if st >= 300:
            log('ERRO ao criar card de suporte para %s: %s %s' % (card['id'], st, str(j)[:300]))
            continue
        novo = (j.get('data') or j)['id']
        api('PUT', '/cards/%s' % novo, {'organization_id': ORG, 'values': vals})
        st2, j2 = api('PUT', '/cards/%s/move' % card['id'], {'phase_id': FASE_FUNIL_PERDIDO})
        feitos[card['id']] = {'novo': novo, 'perdido': st2 < 300, 'quando': datetime.now().isoformat(timespec='seconds')}
        salvar_estado(estado)
        log('SUPORTE <- FUNIL | card %s criado (%s)%s' % (novo, card['title'], '' if st2 < 300 else ' | ERRO ao mover p/ PERDIDO: %s' % str(j2)[:200]))


# ---------------------------------------------------------------- 5. Funil: saídas e retornos
F01 = '1bc7d332-0beb-4342-adc2-696eb7eed69b'  # 01. Acolhimento e qualificação
F03 = 'af5d83a0-71f8-453d-83eb-579a954cbff6'  # 03. Nutrição
F04 = 'ace7b5d3-fd4b-4019-913a-6b24ef346a02'  # 04. Agendamento
F06 = '22bc3560-56dd-4341-b9d6-25112d0308c7'  # 06. No Show
F07 = 'b158fc4a-98cb-4920-aebe-27b4610482ce'  # 07. Reunião estratégica
F08 = 'c999cbb9-7284-4308-ad0a-b429b9e263fd'  # 08. Repescagem
F09 = 'c212aba8-ca70-4484-95bc-d7537b47d68b'  # 09. Pendência pré-contratação
F10 = '418ed4c4-0cf4-47e3-a55b-4e0a43091e31'  # 10. Dados para contrato
# por fase: pergunta de saída (id e rótulo, o histórico só traz o rótulo), motivo da perda e "Veio da fase"
SAIDAS = {
    F01: {'decisao': ('9cda4758-14c2-4df0-b524-d5b0e4a39d56', 'Situação do contato'),
          'motivo': '19dc3839-bcf4-4b17-bfb6-36c54d383604'},
    F03: {'decisao': ('71018401-b075-49a0-8769-84490704c31a', 'Para onde vai o card?'),
          'motivo': 'e349a487-f7bf-4d42-8283-d49bf09221ee', 'veio': '2ce843fe-75eb-4478-b292-ecbc4ba7c4a5'},
    F06: {'decisao': ('5b25c67e-079f-42aa-baf9-8c704e5a528b', 'Para onde vai o card?'),
          'motivo': '13c041ed-e900-41e6-b0d4-71082796bb4e', 'veio': 'c513199c-ac29-4108-9143-b25d972cb54c'},
    F08: {'decisao': ('62e9310a-4f61-4539-8b40-0d95b18fdcb2', 'Resultado da repescagem'),
          'motivo': '2c8919c8-4d76-48c6-a094-836c609a22db', 'veio': 'b03ff0d6-0b64-4633-9673-aa69e6821b68'},
    F09: {'decisao': ('3518405e-26a2-452f-ba38-5631ae33d8a1', 'Para onde vai o card?'),
          'motivo': '2b1af878-43b6-4eca-9067-93d873d6a231', 'veio': '81f49d22-44fe-4aef-b979-9263e23c38d2'},
}
DESTINOS = {  # resposta -> fase ('ORIGEM' = de onde o card veio)
    'Não respondeu': F03, 'Encerrar atendimento': FASE_FUNIL_PERDIDO,
    'Voltar para a fase de origem': 'ORIGEM', 'Ir para 04. Agendamento': F04, 'Ir para 03. Nutrição': F03,
    'Perdido': FASE_FUNIL_PERDIDO, 'Vai fechar': F10, 'Voltar para o Closer': F07,
}
NUT_MOTIVO = '5b041428-30b5-4ba3-b9fd-ff6f22f2ad0f'  # Motivo da nutrição
NUT_RETORNO = '55e23aa9-e724-4100-86cd-0058e9ecb1f7'  # Data do retorno


def _valores(card):
    return {v.get('field_id'): v.get('value') for v in card.get('values') or [] if v.get('value') not in (None, '', '[]')}


def _quando(s):
    try:
        return datetime.fromisoformat(str(s).replace('Z', '+00:00'))
    except Exception:
        return None


def _proximo_dia_util_9h():
    d = datetime.now() + timedelta(days=1)
    while d.weekday() >= 5:
        d += timedelta(days=1)
    return d.strftime('%Y-%m-%dT09:00:00')


def saidas_funil(estado):
    """Fases de ida e volta do Funil (01, 03, 06, 08 e 09).
    - Preenche "Veio da fase" (pelo histórico do card) quando o card entra numa fase amarela.
    - Move o card conforme a resposta dada DEPOIS de ele entrar na fase atual:
      01 "Não respondeu" -> 03 (motivo "Sem resposta", retorno no próximo dia útil 9h);
      "Encerrar atendimento"/"Perdido" -> PERDIDO (só com o Motivo da perda preenchido);
      "Voltar para a fase de origem" -> a fase de onde veio; "Ir para 04/03" -> a fase;
      08 "Vai fechar" -> 10. Dados para contrato, "Voltar para o Closer" -> 07.
    - Depois de mover, apaga a resposta, para a pergunta voltar em branco se o card retornar.
    Não marca nenhum "Enviar ... por WhatsApp?" (não dispara mensagem)."""
    memo = estado.setdefault('saidas', {})
    fases = {f['id']: f['name'] for f in I.listar_fases(POP_FUNIL)}
    time.sleep(2.6)
    cards = [c for c in I.listar_cards(POP_FUNIL) if c.get('phase_id') in SAIDAS]
    time.sleep(2.6)
    for c in cards:
        fase, cfg, vals = c['phase_id'], SAIDAS[c['phase_id']], _valores(c)
        entrada = c.get('phase_entered_at') or c.get('created_at')
        m = memo.get(c['id'])
        if not m or m.get('fase') != fase or m.get('entrada') != entrada:
            m = memo[c['id']] = {'fase': fase, 'entrada': entrada}
        resposta = vals.get(cfg['decisao'][0])
        precisa_origem = 'veio' in cfg and 'origem' not in m
        precisa_decidir = resposta in DESTINOS and m.get('falhou') != c.get('updated_at')
        if not (precisa_origem or precisa_decidir):
            continue
        st, j = api('GET', '/cards/%s/history' % c['id'])
        hist = (j.get('data') if isinstance(j, dict) else None) or []
        if st >= 300:
            log('SAÍDAS | erro ao ler histórico de %s: %s' % (c['title'], str(j)[:200]))
            continue
        if 'origem' not in m:
            mov = [e for e in hist if e.get('action') == 'phase_moved' and (e.get('changes') or {}).get('new_phase_id') == fase]
            mov.sort(key=lambda e: e.get('created_at') or '')
            m['origem'] = (mov[-1]['changes'].get('old_phase_id') if mov else None)
            if 'veio' in cfg and m['origem'] and m['origem'] in fases and vals.get(cfg['veio']) != fases[m['origem']]:
                log('SAÍDAS | %s | veio da fase %s' % (c['title'], fases[m['origem']]))
                if not ENSAIO:
                    api('PUT', '/cards/%s' % c['id'], {'organization_id': ORG,
                                                       'values': [{'field_id': cfg['veio'], 'value': fases[m['origem']]}]})
        if not precisa_decidir:
            salvar_estado(estado)
            continue
        # a resposta só vale se foi dada depois que o card entrou nesta fase (evita vaivém com resposta antiga)
        ent = _quando(entrada)
        dada = [_quando(e.get('created_at')) for e in hist if e.get('action') in ('value_filled', 'value_updated')
                and (e.get('changes') or {}).get('field_label') == cfg['decisao'][1]
                and (e.get('changes') or {}).get('phase_id') in (fase, None)]
        if not any(x and ent and x >= ent for x in dada):
            m['falhou'] = c.get('updated_at')
            salvar_estado(estado)
            continue
        destino = DESTINOS[resposta]
        if destino == 'ORIGEM':
            destino = m.get('origem') if m.get('origem') in fases and m.get('origem') != FASE_FUNIL_PERDIDO else F01
        if destino == FASE_FUNIL_PERDIDO and not vals.get(cfg['motivo']):
            log('SAÍDAS | %s | "%s" sem Motivo da perda: card fica onde está' % (c['title'], resposta))
            m['falhou'] = c.get('updated_at')
            salvar_estado(estado)
            continue
        extra = []
        if fase == F01 and destino == F03:
            extra = [(NUT_MOTIVO, 'Sem resposta'), (NUT_RETORNO, _proximo_dia_util_9h()),
                     (SAIDAS[F03]['veio'], fases[F01])]
        elif destino in SAIDAS and 'veio' in SAIDAS[destino]:
            extra = [(SAIDAS[destino]['veio'], fases.get(fase, ''))]
        log('SAÍDAS | %s | %s: "%s" -> %s' % (c['title'], fases.get(fase), resposta, fases.get(destino, destino)))
        if ENSAIO:
            continue
        if extra:
            api('PUT', '/cards/%s' % c['id'], {'organization_id': ORG,
                                               'values': [{'field_id': f, 'value': v} for f, v in extra if v]})
        st2, j2 = api('PUT', '/cards/%s/move' % c['id'], {'phase_id': destino})
        if st2 >= 300:
            log('SAÍDAS | ERRO ao mover %s: %s %s' % (c['title'], st2, str(j2)[:300]))
            m['falhou'] = c.get('updated_at')
            salvar_estado(estado)
            continue
        api('PUT', '/cards/%s' % c['id'], {'organization_id': ORG, 'values': [{'field_id': cfg['decisao'][0], 'value': None}]})
        memo.pop(c['id'], None)
        salvar_estado(estado)


def main():
    estado = carregar_estado()
    for etapa in (onboarding, reunioes, fornecedores, suporte, saidas_funil):
        try:
            etapa(estado)
        except Exception as e:
            log('ERRO em %s: %s' % (etapa.__name__, str(e)[:300]))


if __name__ == '__main__':
    main()
