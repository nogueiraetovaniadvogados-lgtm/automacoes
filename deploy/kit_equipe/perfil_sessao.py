"""Hook SessionStart do Claude Code: carrega o perfil de quem está usando esta máquina.

Procura perfis/<usuario do Windows>.md (e depois perfis/<nome do computador>.md) na raiz do kit.
O que este script imprime entra no contexto da conversa. Os perfis são mantidos pelo Dr. Wagner
no repositório e chegam às máquinas pelo git pull; ninguém precisa configurar nada na máquina.
"""
import os
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
PERFIS = RAIZ / 'perfis'


def saida(texto):
    sys.stdout.buffer.write(texto.encode('utf-8'))


def main():
    usuario = (os.environ.get('USERNAME') or os.environ.get('USER') or '').strip()
    maquina = (os.environ.get('COMPUTERNAME') or '').strip()
    for chave in (usuario, maquina):
        if not chave:
            continue
        arq = PERFIS / f'{chave.lower()}.md'
        if arq.exists():
            saida(f'[Perfil de quem usa esta máquina — perfis/{arq.name}]\n\n' + arq.read_text(encoding='utf-8'))
            return
    saida(
        f'[Perfil] Nenhum perfil cadastrado para o usuário do Windows "{usuario}" (computador "{maquina}").\n'
        'Se o CLAUDE.local.md desta pasta existir, siga o que ele diz. Se não existir, na primeira vez que precisar,\n'
        'pergunte UMA vez o nome e o cargo da pessoa e grave no CLAUDE.local.md (mesmo formato de perfis/_modelo.md),\n'
        f'e diga a ela para pedir ao Dr. Wagner o cadastro em perfis/{usuario.lower() or "<usuario>"}.md.\n'
    )


if __name__ == '__main__':
    main()
