"""Relatório do fim do dia do SDR: resultado do dia, acumulado do mês e desempenho.

Uso (na pasta do kit):
  .venv\\Scripts\\python .claude\\skills\\sdr-manha\\relatorio.py              (mostra na tela)
  .venv\\Scripts\\python .claude\\skills\\sdr-manha\\relatorio.py --salvar     (salva o .md na pasta do mês)
  .venv\\Scripts\\python .claude\\skills\\sdr-manha\\relatorio.py --salvar --email   (salva e envia pelo Gmail: só no sistema central)
"""
import calendar
import datetime as dt
import glob
import html
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import diario  # noqa: E402
import painel  # noqa: E402

CONTRATOS_POR_REUNIAO = 3   # estimativa: 1 contrato a cada 3 reuniões
HOJE = dt.date.today()


def dias_uteis(ate=None, desde=1):
    ultimo = calendar.monthrange(HOJE.year, HOJE.month)[1]
    ate = ate or ultimo
    return sum(1 for d in range(desde, ate + 1) if dt.date(HOJE.year, HOJE.month, d).weekday() < 5)


def pct(a, b):
    return f'{100 * a / b:.0f}%' if b else '-'


def montar():
    dia = diario.carregar()
    mes = [json.load(open(p, encoding='utf-8'))
           for p in sorted(glob.glob(os.path.join(diario.base(), 'dados', f'{HOJE:%Y-%m}-*.json')))]
    if not any(m['data'] == dia['data'] for m in mes):
        mes.append(dia)
    soma = {k: sum(m['contadores'].get(k, 0) for m in mes) for k in diario.CONTADORES}

    fonte, aviso_inf, outros_mes = 'ZapSign', '', 0
    try:
        import zapsign
        zm = zapsign.contratos()
        hoje_lista = [x for x in zm['lista'] if x[0] == HOJE]
        outros_mes = zm['Outros'] + zm['Não classificado']
        inf_mes = {'Família': zm['Família'], 'Motoristas': zm['Motoristas'],
                   'nomes': [f'{q:%d/%m} {n} ({a})' for q, a, n in zm['lista']]}
        inf_hoje = {'Família': sum(a == 'Família' for _, a, _ in hoje_lista),
                    'Motoristas': sum(a == 'Motoristas' for _, a, _ in hoje_lista),
                    'Outros': sum(a in ('Outros', 'Não classificado') for _, a, _ in hoje_lista)}
        if zm['Não classificado']:
            aviso_inf = (f'{zm["Não classificado"]} contrato(s) sem área identificada no objeto: contados em Outros. '
                         'Confira na lista.')
        fam, mot = inf_mes['Família'], inf_mes['Motoristas']
    except Exception as e_zap:
        fonte = 'Infinitum'
        try:
            leads = painel.carregar_leads()
            inf_mes, inf_hoje = painel.contratos(leads), painel.contratos(leads, so_hoje=True)
            aviso_inf = f'(ZapSign indisponível: {e_zap}. Contratos pelo Infinitum.)'
        except Exception as e:
            inf_mes = inf_hoje = {'Família': 0, 'Motoristas': 0, 'nomes': []}
            aviso_inf = f'(ZapSign e Infinitum indisponíveis: {e}. Sem contagem de contratos.)'
        fam, mot = inf_mes['Família'], inf_mes['Motoristas']
    du_total, du_feitos = dias_uteis(), dias_uteis(ate=HOJE.day)
    du_rest = du_total - du_feitos
    comp = [c for m in mes for c in m['compromissos']]
    nota_comp = sum({'cumprido': 1, 'parcial': 0.5}.get(c.get('status'), 0) for c in comp)
    c, metas = dia['contadores'], dia.get('metas') or diario.METAS_PADRAO
    R = diario.CONTADORES

    def nota_dia(d):
        m = d.get('metas') or diario.METAS_PADRAO
        return sum(min(1, d['contadores'].get(k, 0) / (m.get(k) or 1)) for k in R) / len(R)

    L = [f'# Relatório do SDR - {HOJE:%d/%m/%Y}', '']
    L += ['## Resultado do dia',
          f'- Metas do dia cumpridas: {nota_dia(dia) * 100:.0f}% · Blocos da rotina: {dia.get("rotina", 0)} de '
          f'{diario.ROTINA_BLOCOS}']
    L += [f'- {R[k]}: {c.get(k, 0)} de {metas.get(k, "-")} ({pct(c.get(k, 0), metas.get(k))})' for k in R]
    L += [f'- Ligações atendidas: {pct(c.get("atd", 0), c.get("lig", 0))} · '
          f'Reuniões agendadas / ofertadas: {pct(c.get("agd", 0), c.get("ofer", 0))}',
          f'- Contratos assinados hoje ({fonte}): Família {inf_hoje["Família"]} · '
          f'Motoristas {inf_hoje["Motoristas"]} · Outros {inf_hoje.get("Outros", 0)}']
    if dia['compromissos']:
        L += ['', 'Compromissos do dia:']
        L += [f'{i}. {x["texto"]} - {x.get("status") or "sem status"}' for i, x in enumerate(dia['compromissos'], 1)]
    else:
        L += ['', 'Compromissos do dia: não registrados (a conversa da manhã não foi feita).']
    conf = dia.get('conferencia')
    if conf:
        L += ['', f'Fila do dia conferida no Infinitum: {conf["total"]} leads · com registro no card: '
                  f'{conf["com_registro"]} ({pct(conf["com_registro"], conf["total"])}) · '
                  f'sem registro: {len(conf["sem_registro"])}']
        if conf['sem_registro']:
            L.append('- Sem registro: ' + ', '.join(conf['sem_registro'][:15])
                     + (f' e mais {len(conf["sem_registro"]) - 15}' if len(conf['sem_registro']) > 15 else ''))
    else:
        L += ['', 'Fila do dia: não conferida no Infinitum (fila não gerada ou conferência não rodou).']

    n = len(mes)
    L += ['', '## Acumulado do mês',
          f'- Contratos Família: {fam} de 20 ({pct(fam, 20)}) · Motoristas: {mot} de 6 ({pct(mot, 6)})'
          f' · Outros (fora da meta): {outros_mes}',
          f'- Ligações: {soma["lig"]} (atendidas {soma["atd"]}) · WhatsApps: {soma["wpp"]} · '
          f'Follow-ups: {soma["fup"]}',
          f'- Leads qualificados: {soma["qual"]} · Reuniões ofertadas: {soma["ofer"]} · '
          f'agendadas: {soma["agd"]}',
          f'- Cards atualizados: {soma["upd"]} · movidos/encerrados: {soma["mov"]}',
          f'- Dias úteis: {du_feitos} de {du_total} (faltam {du_rest}) · Dias registrados: {n}']
    if inf_mes['nomes']:
        L.append(f'- Contratos ({fonte}): {", ".join(inf_mes["nomes"])}')
    if aviso_inf:
        L.append(f'- {aviso_inf}')

    proj_f = round(fam / du_feitos * du_total) if du_feitos else 0
    proj_m = round(mot / du_feitos * du_total) if du_feitos else 0
    falta_f, falta_m = max(20 - fam, 0), max(6 - mot, 0)
    reun_nec = (falta_f + falta_m) * CONTRATOS_POR_REUNIAO
    L += ['', '## Desempenho',
          f'- No ritmo atual o mês fecha com Família {proj_f}/20 e Motoristas {proj_m}/6.',
          f'- Para bater a meta: {falta_f / du_rest:.1f} Família e {falta_m / du_rest:.1f} Motoristas por dia útil'
          if du_rest else '- Mês encerrado.',
          f'- Reuniões ainda necessárias (estimativa, 1 contrato a cada {CONTRATOS_POR_REUNIAO}): {reun_nec}'
          + (f' -> {reun_nec / du_rest:.1f} agendadas por dia útil' if du_rest else '')
          + f' (média atual: {soma["agd"] / n:.1f} por dia)',
          f'- Média por dia: {soma["lig"] / n:.0f} ligações, {soma["atd"] / n:.0f} atendidas, '
          f'{soma["wpp"] / n:.0f} WhatsApps, {soma["agd"] / n:.1f} reuniões agendadas',
          f'- Conversão do mês: ligação atendida {pct(soma["atd"], soma["lig"])} · '
          f'atendida -> reunião agendada {pct(soma["agd"], soma["atd"])} · '
          f'reunião -> contrato {pct(fam + mot + outros_mes, soma["agd"])}',
          f'- Metas diárias cumpridas (média do mês): {sum(nota_dia(m) for m in mes) / n * 100:.0f}%',
          f'- Compromissos cumpridos no mês: {pct(nota_comp, len(comp))} ({len(comp)} assumidos)']
    if dia.get('fechamento'):
        L += ['', '## Comentário da SDR', dia['fechamento']]
    return '\n'.join(L) + '\n'


def salvar(txt):
    pasta = os.path.join(diario.base(), f'{HOJE:%Y-%m}')
    os.makedirs(pasta, exist_ok=True)
    p = os.path.join(pasta, f'N&T - {HOJE:%Y %m %d} - Relatório do SDR.md')
    with open(p, 'w', encoding='utf-8') as f:
        f.write(txt)
    return p


def corpo_html(txt):
    corpo = []
    for linha in txt.splitlines():
        e = html.escape(linha)
        if linha.startswith('# '):
            corpo.append(f'<h2 style="color:#1F3A5F">{e[2:]}</h2>')
        elif linha.startswith('## '):
            corpo.append(f'<h3 style="color:#1F3A5F;margin-bottom:4px">{e[3:]}</h3>')
        elif linha:
            corpo.append(f'<div>{e}</div>')
    return '<div style="font-family:Arial;font-size:11pt">' + ''.join(corpo) + '</div>'


TOKEN_GMAIL = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..', 'config', 'token_gmail_sdr.json')
ESCOPO_GMAIL = ['https://www.googleapis.com/auth/gmail.send']


def _gmail_api():
    """Serviço do Gmail pela autorização do navegador (config/token_gmail_sdr.json, criado por sdr_gmail_autorizar)."""
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build
    cred = Credentials.from_authorized_user_file(TOKEN_GMAIL, ESCOPO_GMAIL)
    if not cred.valid:
        cred.refresh(Request())
        with open(TOKEN_GMAIL, 'w', encoding='utf-8') as f:
            f.write(cred.to_json())
    return build('gmail', 'v1', credentials=cred, cache_discovery=False)


def enviar(txt, anexo, assunto=None):
    """Envia pelo Gmail do escritório. Roda no sistema central, não na máquina da SDR.
    Preferência: autorização do navegador (config/token_gmail_sdr.json); senão, SMTP com SDR_GMAIL_SENHA_APP.
    SDR_GMAIL_USUARIO no config/.env; SDR_EMAIL_PARA (padrão: o próprio Gmail)."""
    import base64
    from email.message import EmailMessage
    usuario, senha = os.getenv('SDR_GMAIL_USUARIO', '').strip(), os.getenv('SDR_GMAIL_SENHA_APP', '').replace(' ', '')
    if not usuario:
        raise RuntimeError('SDR_GMAIL_USUARIO não está no config/.env')
    tem_token = os.path.exists(TOKEN_GMAIL)
    if not tem_token and not senha:
        raise RuntimeError('Gmail não autorizado: rode deploy\\windows\\sdr_gmail_autorizar.bat')
    para = os.getenv('SDR_EMAIL_PARA', '').strip() or usuario
    msg = EmailMessage()
    msg['From'], msg['To'] = usuario, para
    msg['Subject'] = assunto or f'Relatório do SDR - {HOJE:%d/%m/%Y}'
    msg.set_content(txt)
    msg.add_alternative(corpo_html(txt), subtype='html')
    with open(anexo, 'rb') as f:
        msg.add_attachment(f.read(), maintype='text', subtype='markdown', filename=os.path.basename(anexo))
    if tem_token:
        bruto = base64.urlsafe_b64encode(msg.as_bytes()).decode('ascii')
        _gmail_api().users().messages().send(userId='me', body={'raw': bruto}).execute()
    else:
        import smtplib
        with smtplib.SMTP_SSL('smtp.gmail.com', 465, timeout=60) as s:
            s.login(usuario, senha)
            s.send_message(msg)
    return para


def main():
    txt = montar()
    print(txt)
    if '--salvar' in sys.argv or '--email' in sys.argv:
        p = salvar(txt)
        print(f'Salvo em: {p}')
        if '--email' in sys.argv:
            print(f'Enviado para {enviar(txt, p)}')


if __name__ == '__main__':
    main()
