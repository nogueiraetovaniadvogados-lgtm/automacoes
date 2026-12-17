---
name: sdr-fila
description: Monta (ou renova) a fila do dia da SDR a partir do Infinitum e grava no Painel da SDR - reuniões de hoje, leads novos, retornos vencidos, tarefas do Infinitum, No Show/Repescagem sem data e o bloco da base parada, com os compromissos da manhã no topo. Roda sozinha às 13h e às 16h e no fim da conversa da manhã. Use quando a SDR digitar /sdr-fila ou pedir "atualiza a fila", "renova a fila", "fila do painel".
---

# sdr-fila: a fila do dia no Painel da SDR

Leva 1 minuto e não tem conversa. O Infinitum só é **lido**.

1. Rode, na pasta do kit: `.venv\Scripts\python .claude\skills\sdr-manha\fila.py`
   (se a conversa da manhã combinou outro tamanho para a base parada, use `--base N`; sem isso, 20).
   Ele grava `.claude\skills\sdr-manha\fila_hoje.json`.
2. Descubra o id da SDR no painel com `db_whoami` do servidor claude-artifacts,
   slug `4ea4e99e-8b16-4de9-932f-0b55cf3c0893`.
3. Leia o documento `data/users/<id>/lists/fila/AAAA-MM-DD` (data de hoje) com `db_get`, só para saber se ele
   existe e qual é a versão.
4. Leia `fila_hoje.json` e grave o conteúdo **inteiro, sem mudar nada**, com `db_write`, op `set`, no mesmo
   caminho (com `ifVersion` = versão lida no passo 3, se o documento já existia).
5. Diga em uma linha: quantos itens e de que tipo (a linha que o `fila.py` imprimiu) e
   "O painel atualiza sozinho em até 2 minutos (ou recarregue a página)". Se for a renovação das 13h ou das 16h,
   termine com "Pode fechar esta janela."

Se o `db_write` falhar ou a ferramenta não existir, diga que a fila não chegou ao painel e mostre a lista
do `fila.py` na conversa (nome, telefone, tipo e próximo passo), para a SDR trabalhar por ela.

## Regras
- Não edite nem resuma o JSON antes de gravar: o painel depende dos campos `id`, `n`, `ph`, `t`, `fase`, `nx`.
- Não grave em outro caminho nem no documento do dia (`lists/dias/...`): ali ficam os cliques da SDR.
- Não crie, mova nem altere cards ou tarefas no Infinitum.
