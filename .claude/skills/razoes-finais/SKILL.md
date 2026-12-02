---
name: razoes-finais
description: Redige razões finais trabalhistas (reclamante ou reclamada) depois da instrução, a partir da ata, da gravação dos depoimentos e dos autos, explorando confissões, divergências entre depoimento e inicial/defesa e o que cada testemunha disse a favor e contra. Use quando a ata encerrar a instrução com prazo de razões finais, ou quando o Dr. Thiago pedir razões finais.
---

# razoes-finais

Razões finais não repetem a inicial nem a defesa: mostram **o que a instrução provou**, tópico por tópico, com a
prova citada pelo minuto da gravação ou pela folha/ID da ata. O polo muda o pedido final (procedência ou
improcedência); o método é o mesmo.

## 1. Juntar o material

1. **Autos pelo SYNC** (`INTEGRACOES/sync_integration.py`, com `load_dotenv('config/.env')`):
   `autos(numero)` lista os documentos; `documento_texto(id)` dá o texto. Ler a **ata**, a **certidão das
   gravações**, a inicial, a contestação, a réplica e o laudo, se houver.
   Se a ata ainda não aparece, `ressincronizar(numero)` (releitura completa, **não conta no plano**) e aguardar
   os documentos baixarem com um loop em segundo plano. Nunca `sincronizar()` em processo já monitorado.
2. **Pasta do caso no Y:** (`Y:\processos\<cliente>\...`): a nossa peça (inicial ou contestação), atas de reunião
   com o cliente, planilhas, documentos juntados.
3. **Gravação dos depoimentos.** O link do Zoom vem na certidão, quebrado em linhas: juntar tirando os espaços e
   trocar `\_` por `_`. Abrir no Chrome (skill `chrome-browser`) e ler com `get_page_text`: a página traz a
   transcrição do Zoom com **quem fala e o minuto**. Não tentar baixar o vídeo por script (é bloqueado).
   - O rótulo do Zoom é o do microfone, não da pessoa: se a parte depõe ao lado do advogado, a fala dela aparece
     com o nome dele. Identificar quem fala pelo contexto (perguntas do juiz, conteúdo).
   - A certidão costuma trazer também um resumo dos depoimentos feito por IA; havendo divergência, vale a gravação.
   - **Ouvir a gravação e confrontar com a transcrição (obrigatório quando há gravação).** Na mesma página do
     Zoom, baixar a mídia pelo botão "Fazer download" — de preferência só o áudio (.m4a), que é menor. Baixar
     arquivo exige a autorização do Dr. Thiago no chat: dizer nome, origem e tamanho antes. Salvar numa pasta
     própria do rascunho e transcrever localmente:
     `python .claude/skills/razoes-finais/scripts/transcrever_audiencia.py <arquivo> <saida.txt>`
     (venv próprio com faster-whisper, imageio-ffmpeg e numpy; rodar em segundo plano).
     Depois, confrontar as três versões (Zoom, whisper e resumo da certidão) e registrar as divergências.
     **Toda frase que for citada entre aspas na peça tem de bater com o áudio**; se as transcrições divergirem
     num trecho citado, vale o que se ouve: recortar o trecho e transcrever de novo com o modelo maior, ou
     citar sem aspas. Divergência relevante entre a certidão e o áudio (ex.: a certidão atribuiu fala a quem
     não disse) vai no resumo da entrega, porque pode merecer impugnação.
4. **Sem gravação** (depoimentos reduzidos a termo, ou link indisponível): trabalhar **pela ata**, citando
   "ata, fl./ID". Não inventar minuto nem fala que não está escrita.
5. Na ata, anotar: matérias de prova fixadas, confissões registradas pelo juízo, perguntas indeferidas e
   protestos, prazo das razões, data da sentença, propostas de acordo.

## 2. Analisar antes de escrever

Monte, para cada matéria controvertida, o quadro: **ônus de quem, o que cada depoente disse (com minuto), o que
isso prova**. E faça sempre estas verificações:

- **Depoimento x peça da própria parte.** Compare o que a parte contrária declarou (motivo da saída, período,
  jornada, função, quem fazia o quê) com o que ela escreveu na inicial ou na defesa. Divergência é **confissão**
  (arts. 389 e 391 do CPC) e merece tópico próprio, na abertura do tema, com três frentes:
  (a) o que a peça alegou e a parte não confirmou deixa de ser causa do pedido (ex.: na rescisão indireta, falta
  sem nexo com a ruptura); (b) o que a parte limitou no tempo ou no alcance limita o pedido; (c) fato novo trazido
  só no depoimento é inovação da causa de pedir (art. 840, § 1º, da CLT; arts. 141 e 492 do CPC) e, de todo modo,
  sem prova.
- **Confissões da parte contrária:** frase literal + minuto. Confissão real registrada em ata vale ouro: dizer o
  que ela derruba e o que ela confirma (ex.: ponto correto derruba a jornada da inicial e confirma as folgas e o
  banco de horas anotados).
- **Testemunhas — ressaltar sempre:**
  - o que as **nossas** disseram de **positivo** para a nossa tese;
  - o que as **da parte contrária** disseram de **negativo** para a tese dela: o que não viram, o que confirmaram
    a nosso favor, quanto tempo conviveram, contradições com a própria parte que as trouxe.
  - O que a nossa testemunha ou o nosso preposto disse **contra** nós não vai na peça: vai como alerta no resumo.
  - **Depoimento da própria parte não prova a favor dela** (só vale como confissão). Defendendo a reclamada,
    nunca citar o preposto/sócio como prova; defendendo o reclamante, nunca citar o depoimento do cliente.
    A prova positiva sai das testemunhas, dos documentos e da confissão da parte contrária.
- **Ônus da prova** de cada pedido (art. 818 da CLT) e quem se desincumbiu.
- **Pedidos documentais** (não foram objeto de prova oral): resolver pelos documentos, em poucas linhas.
- **Indeferimentos contra nós:** renovar o protesto só se o tema ainda for relevante para o resultado.
- **Números** (horas, valores, dias): recalcular na fonte antes de citar; planilha de terceiros pode somar errado
  (ex.: contar como débito a folga que compensou um domingo trabalhado). Na dúvida, usar o número conservador.

## 3. Regras de conteúdo

- **Jornada:** toda descrição de jornada diz o **dia de descanso semanal** (e a folga compensatória de domingo).
  Se a folga cair depois do 7º dia seguido (OJ 410 da SDI-1), descrever como é, sem dizer "dentro da semana", e
  alertar no resumo.
- **Não criar confissão contra o cliente:** não trazer fato desfavorável que a parte contrária não explorou
  (ex.: pagamento informal, sequência de dias sem folga). Temas que o advogado decidiu deixar fora ficam fora.
- **Postura em audiência** (parte lendo algo, advogado soprando resposta, advertência do juiz): só entra se o
  Dr. Thiago aprovar. Na dúvida, deixe fora e pergunte.
- **Tom:** firme e técnico; nada de "premissa falsa" ou adjetivos contra a parte. Pedido sem objeto é "pedido
  superado" ou "sem interesse".
- Nunca invente jurisprudência: o que não estiver conferido vira `[INSERIR PRECEDENTE CONFERIDO]`. Fato que falta,
  `[CONFERIR: ...]`. Número de processo sempre completo (CNJ).

## 4. Estrutura

1. Endereçamento e número do processo (formato do timbrado).
2. Abertura: "[PARTE], já qualificada nos autos da reclamação trabalhista [...], vem, respeitosamente, por seus
   advogados, no prazo fixado na ata de [data], apresentar suas" + título **RAZÕES FINAIS**.
3. **Síntese da instrução:** um parágrafo (quem depôs, confissões registradas, o resultado em uma frase).
4. Um tópico por **matéria de prova da ata**, na ordem dela, começando pelo de maior peso. Dentro do tópico:
   confissão/divergência da parte → testemunhas → conclusão com os pedidos afetados (letras da inicial).
5. Tópicos curtos para os pedidos documentais e acessórios (multas, dano moral, honorários).
6. **Conclusão:** reitera a inicial ou a defesa, pedidos principais, pedidos sucessivos (limitação aos valores,
   dedução, parâmetros) e honorários. Fecho `[fecho]`.

Tamanho: o necessário para cobrir as matérias de prova (em geral 5 a 9 páginas no sumaríssimo); remeter à peça
anterior em vez de repetir doutrina.

## 5. Entrega

**Modo automático (esteira do servidor):** siga o contrato de saída que vem no pedido (PECA.txt/PECA.md,
RESUMO.md, TIPO.txt). Sem navegador: use a ata e a certidão (que traz o resumo dos depoimentos); escreva no
RESUMO, como pendência, que a gravação não foi ouvida nem confrontada e que as citações precisam ser
conferidas no áudio antes do protocolo.

**Modo interativo (com o Dr. Thiago):**
1. Corpo em `.md` e timbrado pela skill `timbrado-nogueira-tovani`
   (`aplicar_timbrado.py corpo.md -o "<Cliente> - aaaa mm dd - Razões Finais.docx"`), salvo na pasta do caso no
   Y:. Exportar PDF pelo Word, conferir páginas e olhar a primeira e a última.
2. **Card no Infinitum**, POP Controladoria, fase **4. Revisão** (rodar com `.venv/Scripts/python.exe`,
   `sys.path` com `INTEGRACOES`, `SYNC` e a raiz; datas pelo motor em `SISTEMA/backend`):
   - `I, pid, fases = controladoria_pecas._inf()`; `link, aviso = CP.link_onedrive(caminho_y, caminho_y)`;
   - equipe: `CP._equipe_do_card(proc, CP._responsavel_do_processo(proc)[0])`;
   - fatal = prazo da ata; interno = `feriados.prazo_interno(fatal, 2)`; `due_date` = interno (`CP._dt`);
   - campos: Tese jurídica (linhas da peça), Anotações da elaboração (fontes usadas), Anotações da revisão
     (prazos, link, o que conferir), Prazo fatal, Prazo interno, Número do Processo, Tribunal, Órgão,
     Tipo de publicação = Prazo, Link da petição pronta e Anexe a petição (= link);
   - título `Razões Finais | Proc. <CNJ> | <Cliente>`. Se já houver card da audiência aberto, usar esse.
3. Card da peça anterior (ex.: contestação) parado em Revisão depois de protocolada: **perguntar antes** de mover.
   Para sair da fase 4, o Infinitum exige "Resultado da revisão" = "Aprovado para protocolo".
4. Mensagem final: o que a peça explora (confissões, divergências, testemunhas), números usados, o que ficou fora
   e por quê, e as decisões que dependem do advogado.
