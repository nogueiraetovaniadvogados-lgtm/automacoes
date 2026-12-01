# -*- coding: utf-8 -*-
"""CAPI do Meta a partir do Funil de vendas do INFINITUM (01/12/2026).

Desde 23/11/2026 o WhatsApp do escritorio roda no Infinitum. A CAPI antiga (SYNC/capi_meta.py)
dependia do `ctwa_clid` que o webhook da D-API capturava; o Infinitum nao guarda esse codigo,
entao ela ficou sem nada para mandar.

Esta versao conta ao Meta o que cada lead do Funil de vendas virou, casando pelo TELEFONE
(sempre preenchido no card) criptografado em SHA-256, como manda a Conversions API. Nada de
nome, CPF ou texto da conversa sai daqui: so o hash do telefone, o hash do id do card e o evento.

Eventos (pela FASE atual do card no POP "01. Funil de vendas"):
  Lead      -> passou do "01. Acolhimento e qualificacao" (a SDR qualificou)
  Schedule  -> chegou em "04. Agendamento" ou alem (reuniao marcada)
  Purchase  -> "12. Contrato assinado" ou alem, FECHADO, ou negocio ganho (valor = honorarios)
PERDIDO nao manda nada. Cada evento sai uma vez so por card (estado em config/capi_infinitum_state.json)
e leva event_id fixo, para o Meta descartar repeticao.

A CAPI so aceita evento de ate 7 dias: card que entrou na fase antes disso fica marcado como
"fora da janela" e nao e enviado.

Uso:
  python SYNC/capi_infinitum.py                 -> previa, nao manda nada
  python SYNC/capi_infinitum.py --teste TEST123 -> manda para a aba "Eventos de teste" do pixel
  python SYNC/capi_infinitum.py --enviar        -> manda de verdade (agendador, de hora em hora)
"""
import hashlib
import json
import os
import re
import sys
import unicodedata
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests
from dotenv import load_dotenv

RAIZ = Path(__file__).resolve().parent.parent
load_dotenv(os.getenv('ESC_CONFIG_ENV') or str(RAIZ / 'config' / '.env'))
sys.path.insert(0, str(RAIZ / 'INTEGRACOES'))
if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')

import infinitum_integration as I  # noqa: E402

PIXEL = os.getenv('META_PIXEL_ID', '')
TOKEN = os.getenv('META_CAPI_TOKEN') or os.getenv('META_ADS_TOKEN', '')
API = 'https://graph.facebook.com/v21.0/%s/events' % PIXEL
POP_FUNIL = os.getenv('INFINITUM_POP_FUNIL', '238b6e51-9271-4838-9a33-c4f437d381a9')
VALOR_CONTRATO = float(os.getenv('META_VALOR_CONTRATO') or 3500)
ESTADO = Path(os.getenv('CAPI_INFINITUM_ESTADO') or RAIZ / 'config' / 'capi_infinitum_state.json')
JANELA_DIAS = 6          # a CAPI recusa evento com mais de 7 dias; 1 de folga

ENVIAR = '--enviar' in sys.argv
TESTE = sys.argv[sys.argv.index('--teste') + 1] if '--teste' in sys.argv else ''

# posicao minima da fase para cada evento (00 = Acolhimento ... 13 = Distribuicao, 14 = FECHADO)
FASE_LEAD, FASE_AGENDA, FASE_CONTRATO = 1, 3, 11
VALOR_CAMPOS = ('Honorários iniciais - Totais', 'Preço do produto pela tabela')


def sa(s):
    return ''.join(c for c in unicodedata.normalize('NFD', (s or '').lower()) if unicodedata.category(c) != 'Mn')


def sha(v):
    return hashlib.sha256(v.encode('utf-8')).hexdigest()


def telefone(card):
    for v in card.get('values') or []:
        if v.get('field_type') == 'phone' and 'telefone principal' in sa(v.get('field_label')):
            d = re.sub(r'\D', '', str(v.get('value') or ''))
            if len(d) in (10, 11):
                d = '55' + d
            return d if len(d) >= 12 else ''
    return ''


def campo(card, rotulo):
    for v in card.get('values') or []:
        if v.get('field_label') == rotulo and v.get('value') not in (None, ''):
            return v.get('value_label') or v.get('value')
    return None


def epoch(iso):
    try:
        return int(datetime.fromisoformat(str(iso).replace('Z', '+00:00')).timestamp())
    except Exception:
        return int(datetime.now(timezone.utc).timestamp())


def eventos(card, posicao, nome_fase):
    """[(evento, epoch, valor)] que a fase atual do card ja garante."""
    if sa(nome_fase) == 'perdido':
        return []
    ganho = (card.get('deal_status') == 'won') or sa(nome_fase) == 'fechado'
    quando = epoch(card.get('phase_entered_at') or card.get('updated_at'))
    fora = []
    if posicao >= FASE_LEAD or ganho:
        fora.append(('Lead', quando, None))
    if posicao >= FASE_AGENDA or ganho:
        fora.append(('Schedule', quando, None))
    if posicao >= FASE_CONTRATO or ganho:
        valor = None
        for r in VALOR_CAMPOS:
            try:
                valor = float(campo(card, r))
                break
            except (TypeError, ValueError):
                pass
        fora.append(('Purchase', quando, valor or VALOR_CONTRATO))
    return fora


def montar(card, evento, quando, valor, tel):
    ev = {'event_name': evento, 'event_time': quando, 'event_id': '%s-%s' % (card['id'], evento),
          'action_source': 'chat',
          'user_data': {'ph': [sha(tel)], 'external_id': [sha(card['id'])], 'country': [sha('br')]}}
    produto = campo(card, 'Selecione o produto')
    cd = {}
    if produto:
        cd['content_category'] = produto
    if evento == 'Purchase':
        cd.update({'value': round(valor, 2), 'currency': 'BRL'})
    if cd:
        ev['custom_data'] = cd
    return ev


def carregar():
    try:
        return json.loads(ESTADO.read_text(encoding='utf-8'))
    except Exception:
        return {}


def guardar(d):
    ESTADO.parent.mkdir(parents=True, exist_ok=True)
    tmp = ESTADO.with_suffix('.tmp')
    tmp.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding='utf-8')
    os.replace(tmp, ESTADO)


def main():
    if not (PIXEL and TOKEN):
        print('faltam META_PIXEL_ID e/ou META_ADS_TOKEN no .env'); return 1
    fases = {f['id']: (int(f.get('position') or 0), f.get('name') or f.get('title') or '')
             for f in I.listar_fases(POP_FUNIL)}
    estado = carregar()
    limite = int((datetime.now(timezone.utc) - timedelta(days=JANELA_DIAS)).timestamp())
    lote, chaves = [], []
    sem_tel = velhos = 0
    for card in I.listar_cards(POP_FUNIL):
        pos, nome = fases.get(card.get('phase_id'), (0, ''))
        evs = eventos(card, pos, nome)
        if not evs:
            continue
        tel = telefone(card)
        if not tel:
            sem_tel += 1
            continue
        ja = estado.setdefault(card['id'], {})
        for evento, quando, valor in evs:
            if evento in ja:
                continue
            if quando < limite:
                velhos += 1
                if ENVIAR:
                    ja[evento] = 'fora da janela'
                continue
            lote.append(montar(card, evento, quando, valor, tel))
            chaves.append((card['id'], evento, nome))
    print('eventos novos: %d | sem telefone: %d | fora da janela: %d' % (len(lote), sem_tel, velhos))
    for cid, evento, nome in chaves:
        print('  %-9s card %s  (%s)' % (evento, cid[:8], nome))
    if not lote or not (ENVIAR or TESTE):
        if lote:
            print('(previa: rode com --enviar, ou --teste CODIGO para a aba de teste do pixel)')
        if ENVIAR:
            guardar(estado)
        return 0
    falhas = 0
    for i in range(0, len(lote), 500):
        corpo = {'data': lote[i:i + 500], 'access_token': TOKEN}
        if TESTE:
            corpo['test_event_code'] = TESTE
        r = requests.post(API, json=corpo, timeout=60)
        if r.status_code == 200:
            print('  Meta recebeu: %s' % r.text[:200])
            if ENVIAR and not TESTE:
                agora = datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S')
                for cid, evento, _ in chaves[i:i + 500]:
                    estado[cid][evento] = agora
        else:
            falhas += 1
            print('  FALHOU %s %s' % (r.status_code, r.text[:400]))
    if ENVIAR and not TESTE:
        guardar(estado)
    return 1 if falhas else 0


if __name__ == '__main__':
    sys.exit(main())
