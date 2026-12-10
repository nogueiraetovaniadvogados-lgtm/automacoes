# -*- coding: utf-8 -*-
"""Cria o usuario ou troca a senha, lendo a SENHA pela entrada padrao (nao vai para a linha de comando nem para
o historico). Usado por deploy/windows/criar_acesso_vps.ps1 pela conexao SSH.

Uso: echo SENHA | python definir_senha.py "Nome" email@dominio      (--teste: so confere, nao grava)
"""
import asyncio
import sys

import seed_admin

if __name__ == '__main__':
    if len(sys.argv) < 3:
        print('uso: definir_senha.py Nome email [--teste]  (senha pela entrada padrao)')
        sys.exit(1)
    # utf-8-sig: o PowerShell do Windows pode por um BOM invisivel no comeco; ele nao pode virar parte da senha
    bruto = sys.stdin.buffer.readline()
    senha = bruto.decode('utf-8-sig').rstrip('\r\n')
    if len(senha) < 8:
        print('senha curta (minimo 8)')
        sys.exit(2)
    if '--teste' in sys.argv:
        print('teste ok: %d caracteres para %s <%s>; bytes recebidos=%d' % (len(senha), sys.argv[1], sys.argv[2],
                                                                            len(bruto)))
        sys.exit(0)
    print(asyncio.run(seed_admin.criar_ou_atualizar(sys.argv[1], sys.argv[2], senha)))
