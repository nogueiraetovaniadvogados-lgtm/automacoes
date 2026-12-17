r"""Fila do dia da SDR, montada a partir do Infinitum (só leitura), para o Painel da SDR.

Ordem: reuniões de hoje, leads novos, retornos vencidos/de hoje, tarefas da SDR no Infinitum,
No Show/Repescagem sem data e um bloco da base parada (01/02 há mais de 2 dias, quentes primeiro).

Uso (na pasta do kit, com .venv\Scripts\python):
  fila.py                 monta a fila e grava .claude\skills\sdr-manha\fila_hoje.json (o Claude copia para o painel)
  fila.py --base 30       tamanho do bloco da base parada (padrão 20)
  fila.py --conferir      fechamento: confere no Infinitum se cada lead da fila do dia teve registro no card
                          e guarda o resultado no diário (vai para o relatório)

Cada geração também é somada em <BASE>\dados\fila-AAAA-MM-DD.json, para a conferência do fim do dia.
"""
import datetime as dt
import json
import os
import re
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
import diario  # noqa: E402
import painel  # noqa: E402

I = painel.I
HOJE = dt.date.today()
SAIDA = os.path.join(AQUI, 'fila_hoje.json')
NOME_SDR = os.getenv('SDR_NOME_INFINITUM', 'RAFAELA')   # responsável das tarefas no Infinitum
CAMPOS_RETORNO = ('Data do retorno', 'Data do retorno com o lead', 'Data da próxima ação')
TEL = 'Qual seu telefone principal (WhatsApp)?'
TIPOS = ['Reunião', 'Novo', 'Retorno', 'Tarefa', 'No Show', 'Repescagem', 'Base']
PROXIMO = {
    'Reunião': 'Confirmar presença (manhã, 30 min e 5 min antes).',
    'Novo': 'Primeiro contato em até 5 minutos: ligação e WhatsApp.',
    'No Show': 'Sem data de retorno: ligar, oferecer nova data e registrar no card.',
    'Repescagem': 'Sem data de retorno: retomar e registrar a próxima ação.',
}


def fone(v):
    d = re.sub(r'\D', '', str(v or ''))
    if d.startswith('55') and len(d) >= 12:
        d = d[2:]
    if len(d) == 11:
        return f'({d[:2]}) {d[2:7]}-{d[7:]}'
    if len(d) == 10:
        return f'({d[:2]}) {d[2:6]}-{d[6:]}'
    return d


def carregar():
    pid = I.achar_pop('Funil de vendas')['id']
    fases = {f['id']: f.get('name') or f.get('title') or '' for f in I.listar_fases(pid)}
    out = {}
    for c in I.listar_cards(pid):
        v = I.valores_por_rotulo(c)
        entrou = painel.data(c.get('phase_entered_at') or c.get('created_at'))
        retornos = [painel.data(v.get(k)) for k in CAMPOS_RETORNO]
        out[c['id']] = {
            'id': c['id'],
            'nome': (c.get('title') or v.get('Qual seu nome completo?') or '(sem nome)').strip(),
            'fone': fone(v.get(TEL)),
            'fase': fases.get(c.get('phase_id'), '?'),
            'area': painel.area(c, v),
            'dias': (HOJE - entrou).days if entrou else 0,
            'criado': painel.data(c.get('created_at')),
            'retorno': min([r for r in retornos if r], default=None),
            'reuniao': painel.data(v.get('Data da reunião')) or painel.data(v.get('Nova data da reunião')),
            'ultimo': painel.data(v.get('Último contato')),
            'temp': str(v.get('Temperatura atual') or v.get('Temperatura do lead') or ''),
            'proxima': str(v.get('Próxima ação') or ''),
        }
    return out


def tarefas_sdr():
    """Tarefas pendentes da SDR na agenda do Infinitum: (vencidas ou de hoje, próximas 7 dias)."""
    oid = I.org_id()
    hoje, prox = [], []
    for t in I._paginar(f'organizations/{oid}/tasks', {'organization_id': oid}):
        if t.get('status') == 'concluida':
            continue
        nomes = ' '.join(str(a.get('name') or '') for a in (t.get('assignees') or []))
        if NOME_SDR.lower() not in nomes.lower():
            continue
        quando = painel.data(t.get('due_date'))
        desc = re.sub(r'\s+', ' ', re.sub(r'(Responsavel\(is\) no ADVBOX|\[ADVBOX).*', '', t.get('description') or '',
                                          flags=re.S)).strip()
        item = {'id': 't-' + t['id'], 'titulo': (t.get('title') or 'Tarefa').strip(), 'desc': desc[:220],
                'quando': quando, 'card': (re.search(r'Card: ([0-9a-f-]{36})', t.get('description') or '') or [None, None])[1]}
        if quando is None or quando <= HOJE:
            hoje.append(item)
        elif (quando - HOJE).days <= 7:
            prox.append(item)
    return hoje, sorted(prox, key=lambda x: x['quando'])


def montar(base_n=20):
    leads = carregar()
    # só as fases em que a SDR atua (01 a 08); de 09 em diante é contratação
    ativos = {k: l for k, l in leads.items() if re.match(r'0[1-8]\.', l['fase'])}
    itens, vistos = [], set()

    def por(l, tipo, nx):
        if l['id'] in vistos:
            return
        vistos.add(l['id'])
        itens.append({'id': l['id'], 'n': l['nome'], 'ph': l['fone'], 't': tipo, 'fase': l['fase'],
                      'temp': 'Quente' if 'Quente' in l['temp'] else 'Morno' if 'Morno' in l['temp']
                      else 'Frio' if 'Frio' in l['temp'] else '', 'area': l['area'], 'nx': nx})

    for l in ativos.values():
        if l['reuniao'] == HOJE:
            por(l, 'Reunião', PROXIMO['Reunião'])
    for l in sorted(ativos.values(), key=lambda x: x['criado'] or HOJE, reverse=True):
        if l['fase'].startswith('01.') and l['criado'] and (HOJE - l['criado']).days <= 1 and not l['ultimo']:
            por(l, 'Novo', PROXIMO['Novo'])
    for l in sorted([x for x in ativos.values() if x['retorno'] and x['retorno'] <= HOJE], key=lambda x: x['retorno']):
        atraso = (HOJE - l['retorno']).days
        nx = 'Retorno de hoje' if not atraso else f'Retorno vencido em {l["retorno"]:%d/%m} ({atraso} dia(s))'
        por(l, 'Retorno', nx + (f'. Próxima ação: {l["proxima"]}' if l['proxima'] else '') +
            '. Terminar com próxima ação e data no card.')

    t_hoje, t_prox = tarefas_sdr()
    for t in t_hoje:
        if t['card'] and t['card'] in ativos:
            por(ativos[t['card']], 'Tarefa', f'Tarefa do Infinitum: {t["titulo"]}. {t["desc"]}'.strip())
        else:
            ph = fone((re.search(r'(?:\+?55)?\s*\(?\d{2}\)?\s*9?\d{4}[-\s]?\d{4}', t['desc'] or '') or [''])[0])
            venc = f'vencida em {t["quando"]:%d/%m}' if t['quando'] and t['quando'] < HOJE else 'de hoje'
            itens.append({'id': t['id'], 'n': t['titulo'], 'ph': ph, 't': 'Tarefa', 'fase': 'Agenda do Infinitum',
                          'temp': '', 'area': '', 'nx': f'Tarefa {venc}. {t["desc"]}'.strip()})

    for chave in ('No Show', 'Repescagem'):
        for l in sorted([x for x in ativos.values() if chave in x['fase'] and not x['retorno']], key=lambda x: -x['dias']):
            por(l, chave, PROXIMO[chave])

    parados = [l for l in ativos.values() if l['fase'].startswith(('01.', '02.')) and l['dias'] > 2]
    ordem = {'Quente': 0, 'Morno': 1}
    parados.sort(key=lambda l: (next((v for k, v in ordem.items() if k in l['temp']), 2), l['dias']))
    for l in parados[:base_n]:
        por(l, 'Base', f'Parado há {l["dias"]} dias em {l["fase"][:3].strip()}: retomar a conversa, preencher '
                       'assunto e temperatura, e decidir 02, 03 ou Perdido.')

    d = diario.carregar()
    doc = {
        'dia': f'{HOJE:%Y-%m-%d}',
        'gerada': dt.datetime.now().strftime('%H:%M'),
        'compromissos': [c['texto'] for c in d.get('compromissos') or []],
        'itens': itens,
        'proximas': [{'n': t['titulo'], 'quando': f'{t["quando"]:%d/%m}', 'nx': t['desc'][:140]} for t in t_prox],
    }
    return doc


def caminho_hist():
    return os.path.join(diario.base(), 'dados', f'fila-{HOJE:%Y-%m-%d}.json')


def guardar_hist(doc, leads_fase):
    p = caminho_hist()
    hist = {}
    if os.path.exists(p):
        with open(p, encoding='utf-8') as f:
            hist = json.load(f)
    for it in doc['itens']:
        if it['id'] not in hist:
            hist[it['id']] = {'n': it['n'], 't': it['t'], 'fase_inicial': leads_fase.get(it['id'], it['fase']),
                              'entrou_na_fila': doc['gerada']}
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, 'w', encoding='utf-8') as f:
        json.dump(hist, f, ensure_ascii=False, indent=1)


def conferir():
    p = caminho_hist()
    if not os.path.exists(p):
        sys.exit('Fila de hoje não foi gerada (sem fila-AAAA-MM-DD.json): nada a conferir.')
    with open(p, encoding='utf-8') as f:
        hist = json.load(f)
    leads = carregar()
    tocados, sem = [], []
    for cid, h in hist.items():
        if cid.startswith('t-'):
            continue  # tarefa avulsa da agenda: a SDR conclui no Infinitum
        l = leads.get(cid)
        if not l:
            tocados.append((h['n'], 'card fora do funil'))
            continue
        motivo = None
        if l['fase'] != h['fase_inicial']:
            motivo = f'{h["fase_inicial"][:3].strip()} -> {l["fase"][:12].strip()}'
        elif l['ultimo'] == HOJE:
            motivo = 'último contato hoje'
        elif l['retorno'] and l['retorno'] > HOJE:
            motivo = f'retorno {l["retorno"]:%d/%m}'
        elif l['reuniao'] and l['reuniao'] > HOJE:
            motivo = f'reunião {l["reuniao"]:%d/%m}'
        (tocados if motivo else sem).append((h['n'], motivo or h['t']))
    total = len(tocados) + len(sem)
    d = diario.carregar()
    d['conferencia'] = {'total': total, 'com_registro': len(tocados),
                        'sem_registro': [f'{n} ({t})' for n, t in sem]}
    diario.salvar(d)
    print(f'Fila do dia: {total} leads · com registro no card: {len(tocados)} · sem registro: {len(sem)}')
    for n, t in sem:
        print(f'  - sem registro: {n} ({t})')


def main():
    if '--conferir' in sys.argv:
        conferir()
        return
    base_n = 20
    if '--base' in sys.argv:
        base_n = int(sys.argv[sys.argv.index('--base') + 1])
    doc = montar(base_n)
    with open(SAIDA, 'w', encoding='utf-8') as f:
        json.dump(doc, f, ensure_ascii=False)
    guardar_hist(doc, {i['id']: i['fase'] for i in doc['itens']})
    cont = {t: sum(i['t'] == t for i in doc['itens']) for t in TIPOS}
    print(f'Fila de {HOJE:%d/%m} às {doc["gerada"]}: {len(doc["itens"])} itens · '
          + ' · '.join(f'{t} {n}' for t, n in cont.items() if n))
    if doc['proximas']:
        print('Próximas tarefas do Infinitum: ' + '; '.join(f'{p["quando"]} {p["n"]}' for p in doc['proximas']))
    print(f'Arquivo para o painel: {SAIDA}')


if __name__ == '__main__':
    main()
