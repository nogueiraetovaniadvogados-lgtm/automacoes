# Kit da equipe — como instalar numa máquina do escritório

O que a pessoa vai usar: **VS Code + Claude Code** (com as skills do escritório) e o **Infinitum** no navegador.
Não tem painel, banco, VPS nem rotinas automáticas.

## 1. Programas (uma vez por máquina)

1. **Python 3.11 ou mais novo** — python.org. Na instalação, marcar **"Add python.exe to PATH"**.
2. **VS Code** — code.visualstudio.com.
3. No VS Code, aba Extensões: instalar **Claude Code** (Anthropic) e entrar com a conta Claude da pessoa.
4. **Microsoft Word** (para gerar o PDF da peça).
5. Drives **X:** e **Y:** do OneDrive do escritório conectados.

## 2. Pasta do kit

1. Instalar o **Git** (git-scm.com) e, no Prompt de Comando:
   `git clone https://github.com/nogueiraetovaniadvogados-lgtm/automacoes-equipe.git C:\AUTOMACOES\equipe`
   (o repositório é privado: o GitHub pede o login na primeira vez).
2. Duplo clique em **`instalar.bat`**. Ele cria o ambiente Python, instala o necessário e cria o `config\.env`.
3. Conferir se existe `SISTEMA\backend\app\juridico\modelos\TIMBRADO.docx`. Se não existir, copiar da máquina
   do Dr. Thiago (mesmo caminho).
4. No VS Code: **Arquivo > Abrir pasta** > `C:\AUTOMACOES\equipe` e abrir o Claude Code.

## 3. Chaves (opcional)

O `config\.env` vem vazio: as skills de peça funcionam sem chave nenhuma.
Só preencha, com o Dr. Wagner, se a pessoa precisar que o Claude leia:
- **Infinitum** (`INFINITUM_API_TOKEN`, `INFINITUM_ORG_ID`) — leitura de cards e tarefas;
- **SYNC** (`SYNC_API_TOKEN`) — autos do processo para réplica, razões finais e recursos.

## 4. Atualizar

O Dr. Wagner gera uma pasta nova com `python deploy\montar_kit_equipe.py` no repositório principal.
Depois, na pasta gerada (`C:\AUTOMAÇOES\automacoes-equipe`): `git add -A`, `git commit -m "..."` e `git push`.
Em cada máquina basta `git pull` dentro de `C:\AUTOMACOES\equipe`
(o `config\.env` e o `TIMBRADO.docx` não vão pelo git e ficam como estão).
