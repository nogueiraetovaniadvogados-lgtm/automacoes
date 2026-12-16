"""Autoriza, uma vez, o envio do relatório do SDR pelo Gmail do escritório (sem senha de app).

Antes: salvar o cliente OAuth do Google Cloud (tipo "App para computador") em config/oauth_sdr_cliente.json.
Rodar com deploy\\windows\\sdr_gmail_autorizar.bat: o navegador abre, entre com a conta do escritório e clique
em "Permitir". O token fica em config/token_gmail_sdr.json (fora do git) e só pode ENVIAR e-mail (gmail.send).
"""
import os
import sys

RAIZ = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
CLIENTE = os.path.join(RAIZ, 'config', 'oauth_sdr_cliente.json')
TOKEN = os.path.join(RAIZ, 'config', 'token_gmail_sdr.json')
ESCOPO = ['https://www.googleapis.com/auth/gmail.send']

try:
    from dotenv import load_dotenv
    load_dotenv(os.path.join(RAIZ, 'config', '.env'))
except ImportError:
    pass


def main():
    if not os.path.exists(CLIENTE):
        sys.exit(f'Falta o cliente OAuth do Google em {CLIENTE}')
    from google_auth_oauthlib.flow import InstalledAppFlow
    fluxo = InstalledAppFlow.from_client_secrets_file(CLIENTE, ESCOPO)
    cred = fluxo.run_local_server(
        port=0, open_browser=True, login_hint=os.getenv('SDR_GMAIL_USUARIO') or None,
        authorization_prompt_message='Abra este endereço, entre com a conta do escritório e clique em Permitir:\n{url}\n',
        success_message='Pronto: o relatório do SDR já pode sair pelo Gmail. Pode fechar esta aba.')
    with open(TOKEN, 'w', encoding='utf-8') as f:
        f.write(cred.to_json())
    print(f'Autorizado. Token salvo em {TOKEN}')


if __name__ == '__main__':
    main()
