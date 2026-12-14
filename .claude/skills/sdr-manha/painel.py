"""Painel da manhã do SDR: placar do mês contra a meta e o que atacar hoje.

Só LÊ o Funil de vendas do Infinitum (nada é criado, movido ou apagado).

Uso (na pasta do kit):
    .venv\\Scripts\\python .claude\\skills\\sdr-manha\\painel.py
    .venv\\Scripts\\python .claude\\skills\\sdr-manha\\painel.py --placar   (só a linha do placar)
"""
import calendar
import datetime as dt
import os
import re
import sys

# ---- Metas mensais (contratos assinados) ----
META_FAMILIA = 20
META_MOTORISTAS = 6

KIT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..'))
sys.path.insert(0, os.path.join(KIT, 'INTEGRACOES'))
try:
    from dotenv import load_dotenv
    load_dotenv(os.path.join(KIT, 'config', '.env'))
except ImportError:
    pass
import infinitum_integration as I  # noqa: E402

RE_MOTORISTA = re.compile(r'motorist|caminhoneir|carreteir|\buber\b|aplicativo', re.I)
FASES_FECHAMENTO = ('13.', '14.', '15.', 'FECHADO')  # Contrato assinado, Financeiro, Distribuição, FECHADO
HOJE = dt.date.today()


def data(valor):
    """Aceita '2026-12-14T09:00:00', '2026-12-14' ou '14/12/2026'."""
    if not valor:
        return None
    s = str(valor).strip()
    for fmt, n in (('%Y-%m-%d', 10), ('%d/%m/%Y', 10)):
        try:
            return dt.datetime.strptime(s[:n], fmt).date()
        except ValueError:
            pass
    return None


def area(card, vals):
    assunto = str(vals.get('Qual o assunto da sua demanda?') or '')
    texto = card.get('title', '') + ' ' + ' '.join(str(v) for v in vals.values() if v)
    if 'Fam' in assunto:
        return 'Família'
    if RE_MOTORISTA.search(texto):
        return 'Motoristas'
    if 'Trab' in assunto:
        return 'Trabalhista (outros)'
    return 'Sem assunto'


def dias_uteis_restantes():
    ultimo = calendar.monthrange(HOJE.year, HOJE.month)[1]
    return sum(1 for d in range(HOJE.day, ultimo + 1)
               if dt.date(HOJE.year, HOJE.month, d).weekday() < 5)


def carregar_leads():
    pid = I.achar_pop('Funil de vendas')['id']
    fases = {f['id']: f.get('name') or f.get('title') or '' for f in I.listar_fases(pid)}
    leads = []
    for c in I.listar_cards(pid):
        vals = I.valores_por_rotulo(c)
        fase = fases.get(c.get('phase_id'), '?')
        entrou = data(c.get('phase_entered_at') or c.get('created_at'))
        leads.append({
            'nome': (c.get('title') or vals.get('Qual seu nome completo?') or '(sem nome)').strip(),
            'fase': fase, 'area': area(c, vals),
            'dias': (HOJE - entrou).days if entrou else 0,
            'entrou': entrou, 'criado': data(c.get('created_at')),
            'retorno': data(vals.get('Data do retorno')),
            'reuniao': data(vals.get('Data da reunião')),
            'contrato': data(vals.get('Data do contrato')),
            'temp': str(vals.get('Temperatura atual') or vals.get('Temperatura do lead') or ''),
        })
    return leads


def contratos(leads, so_hoje=False):
    """Contratos fechados no mês (ou só hoje), por área, segundo o Infinitum."""
    def conta(l):
        if not l['fase'].startswith(FASES_FECHAMENTO):
            return False
        d = l['contrato'] or l['entrou']
        if not d:
            return False
        return d == HOJE if so_hoje else (d.year, d.month) == (HOJE.year, HOJE.month)
    f = [l for l in leads if conta(l)]
    return {'Família': sum(l['area'] == 'Família' for l in f),
            'Motoristas': sum(l['area'] == 'Motoristas' for l in f),
            'nomes': [f"{l['nome']} ({l['area']})" for l in f]}


def main():
    so_placar = '--placar' in sys.argv
    leads = carregar_leads()
    try:  # fonte oficial: contratos assinados no ZapSign
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import zapsign
        z = zapsign.contratos()
        fam, mot = z['Família'], z['Motoristas']
    except Exception as e:
        print(f'(ZapSign indisponível: {e}. Placar pelo Infinitum.)')
        c = contratos(leads)
        fam, mot = c['Família'], c['Motoristas']
    du = dias_uteis_restantes()
    placar = (f'Placar de {HOJE:%m/%Y}: Família {fam}/{META_FAMILIA} · Motoristas {mot}/{META_MOTORISTAS} '
              f'· {du} dias úteis restantes')
    if so_placar:
        print(placar)
        return

    print(f'=== MANHÃ DO SDR - {HOJE:%d/%m/%Y} ===\n')
    print(placar)
    for nome, feito, meta in (('Família', fam, META_FAMILIA), ('Motoristas', mot, META_MOTORISTAS)):
        falta = max(meta - feito, 0)
        ritmo = f'{falta / du:.1f} contrato(s) por dia útil' if du else 'mês encerrado'
        print(f'  {nome}: faltam {falta} -> {ritmo}')

    ativos = [l for l in leads if l['fase'] not in ('FECHADO', 'PERDIDO')]

    def lista(titulo, itens, mostrar=8, extra=lambda l: ''):
        print(f'\n{titulo}: {len(itens)}')
        for l in itens[:mostrar]:
            print(f"  - {l['nome']} | {l['area']} | {l['fase']}{extra(l)}")
        if len(itens) > mostrar:
            print(f'  ... e mais {len(itens) - mostrar}')

    lista('REUNIÕES HOJE', [l for l in ativos if l['reuniao'] == HOJE])
    lista('RETORNOS PARA HOJE OU ATRASADOS',
          sorted([l for l in ativos if l['retorno'] and l['retorno'] <= HOJE], key=lambda l: l['retorno']),
          extra=lambda l: f" | retorno {l['retorno']:%d/%m}")
    lista('NOVOS (últimas 24h) - contato em até 5 minutos',
          [l for l in ativos if l['criado'] and (HOJE - l['criado']).days <= 1 and l['fase'].startswith('01.')])

    parados = [l for l in ativos if l['fase'].startswith(('01.', '02.')) and l['dias'] > 2]
    print(f'\nBASE PARADA em Acolhimento/Dados complementares há mais de 2 dias: {len(parados)}')
    por_area = {}
    for l in parados:
        por_area.setdefault(l['area'], []).append(l)
    for a in ('Família', 'Motoristas', 'Trabalhista (outros)', 'Sem assunto'):
        grupo = sorted(por_area.get(a, []), key=lambda l: ('Quente' not in l['temp'], l['dias']))
        if grupo:
            print(f'  {a}: {len(grupo)}')
            for l in grupo[:5]:
                print(f"    - {l['nome']} | {l['dias']} dias{' | ' + l['temp'] if l['temp'] else ''}")

    for chave, nome in (('No Show', 'NO SHOW'), ('Repescagem', 'REPESCAGEM'), ('Nutrição', 'NUTRIÇÃO')):
        grupo = [l for l in ativos if chave in l['fase']]
        sem = [l for l in grupo if not l['retorno']]
        print(f'\n{nome}: {len(grupo)} (sem data de retorno: {len(sem)})')
        for l in sem[:5]:
            print(f"  - {l['nome']} | {l['area']} | {l['dias']} dias")

    perd = [l for l in leads if l['fase'] == 'PERDIDO' and l['entrou'] and (HOJE - l['entrou']).days <= 60]
    cont = {}
    for l in perd:
        cont[l['area']] = cont.get(l['area'], 0) + 1
    print(f'\nPERDIDOS nos últimos 60 dias: {len(perd)} '
          + ' · '.join(f'{a} {n}' for a, n in sorted(cont.items())))


if __name__ == '__main__':
    main()
