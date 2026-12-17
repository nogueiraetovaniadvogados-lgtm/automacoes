"""Abre uma janela do Claude Code na pasta do kit, já rodando um comando.

Usado pelo Agendador de Tarefas:
  pythonw abrir_claude.py /sdr-manha        (dias úteis 9h10)
  pythonw abrir_claude.py /sdr-fila         (dias úteis 13h e 16h: renova a fila do painel)
  pythonw abrir_claude.py /sdr-fechamento   (dias úteis 17h30)

Usa o Claude que vem dentro da extensão do VS Code (a versão mais nova instalada).
"""
import ctypes
import glob
import os
import shutil
import subprocess
import sys

KIT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..'))
COMANDO = sys.argv[1] if len(sys.argv) > 1 else '/sdr-manha'
TITULOS = {'/sdr-manha': 'Manhã do SDR', '/sdr-fila': 'Fila do painel - SDR', '/sdr-fechamento': 'Fechamento do dia - SDR'}


def achar_claude():
    exe = shutil.which('claude')
    if exe:
        return exe
    padrao = os.path.join(os.path.expanduser('~'), '.vscode', 'extensions', 'anthropic.claude-code-*',
                          'resources', 'native-binary', 'claude.exe')
    achados = sorted(glob.glob(padrao), key=os.path.getmtime)
    return achados[-1] if achados else None


exe = achar_claude()
if not exe:
    ctypes.windll.user32.MessageBoxW(
        0, 'Não encontrei o Claude Code neste computador.\n\nAbra o VS Code na pasta do kit e digite '
           f'{COMANDO} no Claude Code.', 'SDR - N&T', 0x30 | 0x40000)
    sys.exit(1)

titulo = TITULOS.get(COMANDO, 'Claude - SDR')
subprocess.Popen(['cmd', '/c', 'start', titulo, '/D', KIT, '/MAX', exe, COMANDO])
