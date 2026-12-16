---
name: sdr-fechamento
description: Fechamento do dia do SDR (17h30). Puxa os números que a SDR marcou no Painel da SDR, marca os compromissos cumpridos, gera o relatório (resultado do dia, acumulado do mês e desempenho, com contratos do ZapSign), salva na pasta do SDR (o sistema central envia por e-mail). Use quando o SDR digitar /sdr-fechamento ou pedir "fechar o dia", "relatório do dia".
---

# sdr-fechamento: fechar o dia do SDR

Leva **5 minutos**. Scripts em `.claude\skills\sdr-manha\`, rodando com `.venv\Scripts\python` na pasta do kit.

## 1. Puxar os números do Painel da SDR
A SDR registra o dia nos botões do painel (https://claude.ai/artifact/AiFt2zUSTq3J6o6owYk1Ye).
- Leia o documento do dia com a ferramenta `db_get` do servidor claude-artifacts:
  slug `4ea4e99e-8b16-4de9-932f-0b55cf3c0893`,
  path `data/users/u_sixNpLSUzH6EbxIBi8UYIw/lists/dias/AAAA-MM-DD` (data de hoje).
  (O id do usuário é o da conta Claude em que o painel é usado; se a SDR passar a usar outra conta,
  descubra o id novo com `db_whoami`.)
- Grave **só** os campos `c`, `m` e `rot` do documento no arquivo `.claude\skills\sdr-manha\painel_hoje.json`
  (sempre esse caminho: ele já está liberado) e rode `diario.py painel @.claude\skills\sdr-manha\painel_hoje.json`.
- Se a ferramenta não estiver disponível ou o documento não existir: peça à SDR para ler os números
  na tela do painel (aba Hoje) e registre com `diario.py corrigir lig=.. atd=.. wpp=.. upd=.. qual=.. ofer=.. agd=.. fup=.. mov=..`.
- Mostre os números em uma linha e pergunte: "Está igual ao painel?".

## 2. Compromissos
Para cada compromisso da manhã, pergunte se foi cumprido (sim / parcial / não) e registre com
`diario.py cumprido N sim|parcial|nao`. Se não houver compromisso (a manhã não foi feita), diga isso sem
julgamento e siga.

## 3. Duas perguntas, uma de cada vez
- "O que funcionou melhor hoje e vale repetir amanhã?"
- "O que travou, ou o que você precisa do Dr. Wagner ou do Dr. Thiago?"
Registre um resumo de até 3 linhas com `diario.py fechamento "Funcionou: ... | Travou: ... | Precisa: ..."`.

## 4. Relatório
Rode `relatorio.py --salvar`. Ele junta o dia, o mês (todos os dias registrados + contratos
assinados no ZapSign, separados em Família e Motoristas pela cláusula do objeto), calcula o desempenho
e salva o .md na pasta do mês. **Não envie e-mail daqui:** o sistema central manda o relatório pelo
Gmail do escritório em até 15 minutos. Diga à SDR que o relatório ficou salvo e mostre o caminho.

## 5. Fechar com ela
Mostre a linha "Metas do dia cumpridas" e a projeção do mês. Diga, em uma frase, qual é o número que mais
importa amanhã. Nada de discurso.

Não altere dias anteriores. O Infinitum e o ZapSign só são lidos; o painel só é lido.
