"""Sistema central da rotina do SDR (roda neste PC, a cada 15 minutos, pelo Agendador).

1. ZapSign: grava <BASE>\\contratos_zapsign.json com os contratos assinados do mês (de hora em hora).
   A máquina da SDR lê esse arquivo quando não tem a chave do ZapSign.
2. Relatório: quando o /sdr-fechamento salva "N&T - AAAA MM DD - Relatório do SDR.md" na pasta do mês,
   envia pelo Gmail do escritório (uma vez; se a SDR refizer o relatório, envia a versão nova).

BASE = X:\\Comercial NTM\\SDR (mesma regra do diario.py).
Uso: python INTEGRACOES\\sdr_central.py [--forcar-zapsign] [--so-email] [--so-zapsign]
"""
import datetime as dt
import glob
import json
import os
import sys
import time

RAIZ = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
SKILL = os.path.join(RAIZ, '.claude', 'skills', 'sdr-manha')
sys.path.insert(0, SKILL)
try:
    from dotenv import load_dotenv
    load_dotenv(os.path.join(RAIZ, 'config', '.env'))
except ImportError:
    pass

import diario  # noqa: E402

INTERVALO_ZAPSIGN = 55 * 60      # segundos
ESPERA_ARQUIVO = 2 * 60          # o relatório precisa estar parado há 2 min antes de sair


def agora():
    return dt.datetime.now().strftime('%d/%m %H:%M')


def zapsign(forcar=False):
    import zapsign as Z
    if not os.getenv('ZAPSIGN_API_TOKEN'):  # sem a chave, o zapsign.py leria o próprio arquivo central
        raise RuntimeError('ZAPSIGN_API_TOKEN vazio: copie o zapsign.env da máquina da SDR para a pasta config deste PC')
    destino = os.path.join(diario.base(), 'contratos_zapsign.json')
    if not forcar and os.path.exists(destino):
        try:
            with open(destino, encoding='utf-8') as f:
                mes = json.load(f).get('mes')
        except (OSError, ValueError):
            mes = None
        recente = time.time() - os.path.getmtime(destino) < INTERVALO_ZAPSIGN
        if recente and mes == f'{dt.date.today():%Y-%m}':
            return
    d = Z.gravar_central(destino)
    print(f"{agora()} ZapSign gravado: Família {d['familia']} · Motoristas {d['motoristas']} · "
          f"Outros {d['outros']} · Não classificado {d['nao_classificado']}")


def relatorios():
    import relatorio
    controle = os.path.join(diario.base(), 'dados', 'relatorios_enviados.json')
    try:
        with open(controle, encoding='utf-8') as f:
            enviados = json.load(f)
    except (OSError, ValueError):
        enviados = {}
    hoje = dt.date.today()
    pastas = {f'{hoje - dt.timedelta(days=n):%Y-%m}' for n in range(4)}
    for pasta in sorted(pastas):
        for p in sorted(glob.glob(os.path.join(diario.base(), pasta, 'N&T - * - Relatório do SDR.md'))):
            mtime = os.path.getmtime(p)
            if time.time() - mtime > 4 * 86400 or time.time() - mtime < ESPERA_ARQUIVO:
                continue
            nome = os.path.basename(p)
            if enviados.get(nome) == int(mtime):
                continue
            with open(p, encoding='utf-8') as f:
                txt = f.read()
            data = nome.split(' - ')[1]  # AAAA MM DD
            assunto = f"Relatório do SDR - {data[8:10]}/{data[5:7]}/{data[:4]}"
            if nome in enviados:
                assunto += ' (atualizado)'
            para = relatorio.enviar(txt, p, assunto)
            enviados[nome] = int(mtime)
            os.makedirs(os.path.dirname(controle), exist_ok=True)
            with open(controle, 'w', encoding='utf-8') as f:
                json.dump(enviados, f, ensure_ascii=False, indent=1)
            print(f'{agora()} Relatório enviado para {para}: {nome}')


def main():
    erros = 0
    if '--so-email' not in sys.argv:
        try:
            zapsign(forcar='--forcar-zapsign' in sys.argv)
        except Exception as e:
            erros += 1
            print(f'{agora()} ERRO ZapSign: {e}')
    if '--so-zapsign' not in sys.argv:
        try:
            relatorios()
        except Exception as e:
            erros += 1
            print(f'{agora()} ERRO envio do relatório: {e}')
    sys.exit(1 if erros else 0)


if __name__ == '__main__':
    main()
