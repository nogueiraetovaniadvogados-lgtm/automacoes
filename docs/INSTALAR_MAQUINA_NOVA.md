# Instalar o sistema numa máquina nova (Windows)

O `git pull` traz o código. **Não traz** (de propósito, segredo e LGPD):

| O que | De onde copiar (pendrive ou OneDrive, nunca e-mail/WhatsApp) |
|---|---|
| `config\.env` (tokens e senhas) | `C:\AUTOMACOES\automacoes\config\.env` da máquina do Thiago |
| Modelos de peça | `SISTEMA\backend\app\juridico\modelos\` |
| Banco do sistema (usuários, login) | `SISTEMA\backend\sistema_esc.db` (só se for usar a mesma tela/login) |
| Memória do Claude (regras do escritório) | `C:\Users\<usuario>\.claude\projects\c--AUTOMACOES-automacoes\memory\` |

## Passos

1. Python 3.11+ (python.org, marcar "Add to PATH") e Git instalados.
2. `git clone https://github.com/nogueiraetovaniadvogados-lgtm/automacoes.git C:\AUTOMACOES\automacoes`
   (ou `git pull` se a pasta já existir).
3. Copiar os itens da tabela acima.
4. Duplo clique em `deploy\windows\instalar_tarefas.bat`:
   - **[1] completo**: servidor + rotinas (controladoria, peças, vigia, sync ADVBOX, CAPI Meta).
   - **[2] servidor**: só a tela em http://localhost:8000.
   - **[3] remover**: apaga as tarefas desta máquina.

**Só UMA máquina pode estar no modo completo.** Duas rodando as rotinas = cards em dobro no
Infinitum e eventos em dobro no Meta. Para trocar de máquina: `instalar_tarefas.bat remover` na
antiga, `instalar_tarefas.bat completo` na nova, e copiar junto `config\capi_infinitum_state.json`.

## Dependências fora do repositório

- Unidades **Y:** (arquivo do escritório) e **Z:** (financeiro) pelo RaiDrive.
- **Microsoft Word** (conversão .docx → PDF das peças).
- **rclone** com o remote `ntm` (links do OneDrive nos cards do Infinitum).
