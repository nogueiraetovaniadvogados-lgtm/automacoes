r"""Diário do SDR: compromissos, contadores e anotações do dia.

Guarda um JSON por dia em  <BASE>\\dados\\AAAA-MM-DD.json  e mantém uma cópia legível
em  <BASE>\\AAAA-MM\\N&T - AAAA MM DD - Dia do SDR.md.
BASE = X:\\Comercial NTM\\SDR  (ou Y:\\Comercial NTM\\SDR se não houver X:).

Uso (na pasta do kit, com .venv\Scripts\python):
  diario.py mostrar
  diario.py painel @arquivo.json    (copia os números do Painel da SDR: o JSON do dia salvo num arquivo)
  diario.py corrigir lig=12 agd=2                           (ajuste manual, se o painel não puder ser lido)
  diario.py nota "Fulana pediu proposta até sexta"
  diario.py compromissos "Confirmar 2 reuniões" "40 ligações" "3 reuniões agendadas"
  diario.py cumprido 1 sim|parcial|nao                      (status do compromisso nº 1)
  diario.py manha  "texto do resumo da conversa da manhã"
  diario.py fechamento "texto do resumo do fim do dia"
"""
import datetime as dt
import json
import os
import sys

# Os mesmos indicadores dos botões do Painel da SDR (chave do painel: rótulo)
CONTADORES = {
    'lig': 'Ligações realizadas',
    'atd': 'Ligações atendidas',
    'wpp': 'WhatsApps personalizados',
    'upd': 'Cards atualizados (checklist + resumo)',
    'qual': 'Leads qualificados (score na fase 02)',
    'ofer': 'Reuniões ofertadas',
    'agd': 'Reuniões agendadas (fase 04)',
    'fup': 'Follow-ups de Nutrição/Repescagem',
    'mov': 'Cards movidos ou encerrados',
}
METAS_PADRAO = {'lig': 40, 'atd': 12, 'wpp': 40, 'upd': 30, 'qual': 5, 'ofer': 5, 'agd': 3, 'fup': 20, 'mov': 25}
ROTINA_BLOCOS = 8
APELIDOS = {'ligacoes': 'lig', 'atendidas': 'atd', 'whatsapp': 'wpp', 'cards': 'upd', 'qualificados': 'qual',
            'ofertadas': 'ofer', 'agendadas': 'agd', 'reunioes': 'agd', 'followups': 'fup', 'movidos': 'mov'}


def base():
    if os.getenv('SDR_BASE'):  # só para teste
        return os.getenv('SDR_BASE')
    for raiz in ('X:\\', 'Y:\\'):
        if os.path.exists(raiz):
            return os.path.join(raiz, 'Comercial NTM', 'SDR')
    return os.path.join(os.path.expanduser('~'), 'Comercial NTM', 'SDR')


def caminho_json(dia):
    return os.path.join(base(), 'dados', f'{dia:%Y-%m-%d}.json')


def carregar(dia=None):
    dia = dia or dt.date.today()
    p = caminho_json(dia)
    if os.path.exists(p):
        with open(p, encoding='utf-8') as f:
            return json.load(f)
    return {'data': f'{dia:%Y-%m-%d}', 'contadores': {k: 0 for k in CONTADORES}, 'metas': dict(METAS_PADRAO),
            'rotina': 0, 'compromissos': [], 'notas': [], 'manha': '', 'fechamento': ''}


def salvar(d):
    dia = dt.date.fromisoformat(d['data'])
    p = caminho_json(dia)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, 'w', encoding='utf-8') as f:
        json.dump(d, f, ensure_ascii=False, indent=1)
    pasta = os.path.join(base(), f'{dia:%Y-%m}')
    os.makedirs(pasta, exist_ok=True)
    with open(os.path.join(pasta, f'N&T - {dia:%Y %m %d} - Dia do SDR.md'), 'w', encoding='utf-8') as f:
        f.write(texto(d))


def texto(d):
    dia = dt.date.fromisoformat(d['data'])
    linhas = [f'# Dia do SDR - {dia:%d/%m/%Y}', '', '## Números do dia']
    metas = d.get('metas') or METAS_PADRAO
    linhas += [f'- {rot}: {d["contadores"].get(k, 0)} de {metas.get(k, "-")}' for k, rot in CONTADORES.items()]
    linhas.append(f'- Blocos da rotina marcados: {d.get("rotina", 0)} de {ROTINA_BLOCOS}')
    linhas += ['', '## Compromissos']
    linhas += [f'{i}. {c["texto"]} - {c.get("status") or "em aberto"}' for i, c in enumerate(d['compromissos'], 1)] \
        or ['(nenhum)']
    if d.get('manha'):
        linhas += ['', '## Conversa da manhã', d['manha']]
    conf = d.get('conferencia')
    if conf:
        linhas += ['', '## Fila do dia (conferência no Infinitum)',
                   f'- {conf["total"]} leads · com registro no card: {conf["com_registro"]} · '
                   f'sem registro: {len(conf["sem_registro"])}']
        linhas += [f'- sem registro: {n}' for n in conf['sem_registro']]
    linhas += ['', '## Anotações']
    linhas += [f'- {n["hora"]} {n["texto"]}' for n in d['notas']] or ['(nenhuma)']
    if d.get('fechamento'):
        linhas += ['', '## Fechamento do dia', d['fechamento']]
    return '\n'.join(linhas) + '\n'


def pares(args):
    out = {}
    for a in args:
        k, _, v = a.partition('=')
        k = APELIDOS.get(k.strip().lower(), k.strip().lower())
        if k not in CONTADORES:
            sys.exit(f'Contador desconhecido: {k}. Use: {", ".join(CONTADORES)}')
        out[k] = int(v)
    return out


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    cmd, args = sys.argv[1], sys.argv[2:]
    d = carregar()
    agora = dt.datetime.now().strftime('%H:%M')
    if cmd == 'somar':
        for k, v in pares(args).items():
            d['contadores'][k] = d['contadores'].get(k, 0) + v
    elif cmd == 'painel':
        # JSON do documento do dia no Painel da SDR: {"c": {...}, "m": {...}, "rot": {...}}
        fonte = ' '.join(args)
        if fonte.startswith('@'):
            with open(fonte[1:], encoding='utf-8-sig') as f:
                fonte = f.read()
        elif not fonte:
            fonte = sys.stdin.read()
        pj = json.loads(fonte)
        d['contadores'] = {k: int((pj.get('c') or {}).get(k, 0)) for k in CONTADORES}
        d['metas'] = {k: int((pj.get('m') or {}).get(k, METAS_PADRAO[k])) for k in CONTADORES}
        d['rotina'] = sum(1 for v in (pj.get('rot') or {}).values() if v)
    elif cmd == 'corrigir':
        d['contadores'].update(pares(args))
    elif cmd == 'nota':
        d['notas'].append({'hora': agora, 'texto': ' '.join(args)})
    elif cmd == 'compromissos':
        d['compromissos'] = [{'texto': t, 'status': ''} for t in args]
    elif cmd == 'cumprido':
        n, status = int(args[0]), args[1].lower().replace('não', 'nao')
        d['compromissos'][n - 1]['status'] = {'sim': 'cumprido', 'parcial': 'parcial', 'nao': 'não cumprido'}[status]
    elif cmd in ('manha', 'fechamento'):
        d[cmd] = ' '.join(args)
    elif cmd != 'mostrar':
        sys.exit(__doc__)
    if cmd != 'mostrar':
        salvar(d)
    print(texto(d))


if __name__ == '__main__':
    main()
