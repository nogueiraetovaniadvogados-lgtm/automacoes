# Kit da equipe — Nogueira & Tovani

Esta pasta é a versão da equipe do repositório do escritório. Ela tem só o que se usa no dia a dia
com o Claude Code e o Infinitum:

- as skills de peças, revisão e marketing (`.claude/skills/`);
- o motor do timbrado (`SISTEMA/backend/app/juridico/peca_engine.py` + `modelos/TIMBRADO.docx`);
- o DNA do escritório (`SISTEMA/backend/app/juridico/DNA_ESCRITORIO.md`);
- a integração com o Infinitum e com o SYNC (`INTEGRACOES/`).

**Não existe painel nesta pasta.** O painel (Central, localhost:8000, VPS, rotinas automáticas) é só do
Dr. Wagner e do Dr. Thiago. Se alguém pedir algo do painel, do banco `sistema_esc.db`, da VPS, do
WhatsApp do robô, do Asaas, da ZapSign ou do Meta, responda que isso fica com eles.

## Quem está usando esta máquina

No começo de cada conversa, um hook carrega o perfil da pessoa (`perfis/<usuario do Windows>.md`): nome, cargo,
drives e como abrir arquivos. Siga esse perfil e não pergunte o que ele já responde. O `CLAUDE.local.md`, se
existir, é um ajuste só desta máquina e vale por cima do perfil. Os perfis são mantidos pelo Dr. Wagner.
Para abrir um documento, use `start "" "<caminho completo>"`, que abre no programa padrão, sem perguntar qual programa.

## Regras do escritório

- **Infinitum é o sistema oficial** (crm.infinitum.app.br): processos, cards, tarefas, agenda e financeiro.
  O ADVBOX está só em conferência até ~04/01/2027; nada novo vai para ele.
- **Nome de arquivo:** `CLIENTE - AAAA MM DD - DOCUMENTO` (ex.: `MARIA DA SILVA - 2026 12 08 - Réplica.docx`).
  Documento interno usa `N&T` no lugar do cliente.
- **Onde salvar:** documentos do escritório ficam no drive **X:** (OneDrive do escritório); pastas de processo
  no **Y:\processos\<cliente>**. Nunca no Desktop nem em Downloads.
- **Peça sempre termina no timbrado** (skill `timbrado`). Nunca recriar cabeçalho ou rodapé.
- **Infinitum pela API:** se `config/.env` tiver o token, só ler. Criar, mover ou apagar card, tarefa ou cadastro
  pela API só com ordem expressa do Dr. Wagner ou do Dr. Thiago. Nunca mover card para fase de outro quadro.
- **Sigilo (LGPD):** não colar dado de cliente em site externo; não mandar `config/.env` por e-mail ou WhatsApp;
  não abrir nem mostrar o conteúdo do `config/.env` na conversa.
- **Processo em segredo de justiça:** não copiar o conteúdo para fora da pasta do cliente.
- Nada de `git push` desta máquina: o kit é atualizado pelo Dr. Wagner.

## Comandos úteis

```
.venv\Scripts\python .claude\skills\timbrado\montar_peca.py --texto PECA.txt --saida "CLIENTE - AAAA MM DD - Peça.docx"
```
