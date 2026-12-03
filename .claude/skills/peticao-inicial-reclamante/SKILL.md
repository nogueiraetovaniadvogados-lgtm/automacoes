---
name: peticao-inicial-reclamante
description: Redige a petição inicial trabalhista do reclamante (Nogueira & Tovani) a partir do roteiro, da transcrição e dos documentos do cliente, com o banco de teses do escritório, os cálculos da inicial e os documentos para juntada em PDF/A. Use quando o Dr. Thiago pedir uma inicial (ou emenda) e na esteira automática de produção da inicial.
---

# peticao-inicial-reclamante

Dois modos, o mesmo padrão de peça:
- **Interativo (com o Dr. Thiago):** fluxo das Etapas 0 a 6, com **duas travas**: o roteiro finalizado
  (Etapa 2) e o quadro de direitos (Etapa 3). Nada de redigir antes dessas aprovações.
- **Automático (esteira do servidor):** sem humano na hora; ver a seção "Modo automático" no fim.

## Antes de tudo

1. Ler INTEIRO o `SISTEMA/backend/app/juridico/DNA_ESCRITORIO.md` (no servidor,
   `$ESC_RAIZ/SISTEMA/backend/app/juridico/DNA_ESCRITORIO.md`): quem assina, abertura "por seus advogados",
   títulos DA/DO, tom, teses recorrentes, fecho. **Onde o DNA e esta skill divergirem, vale esta skill**
   (ex.: Juízo 100% Digital no TRT-2, rito).
2. Ler as memórias do projeto que tocam a inicial (banco de teses, jornada com dia de descanso, pasta do
   cliente no Y:, número de processo completo).

## Arquivos de referência (drive Y:)

Raiz: `Y:\Modelos\Peças e Teses\Trabalhista`

| O quê | Caminho a partir da raiz |
|---|---|
| Índice de teses (oficial) | `Teses\Teses separadas por tema\_Índice de Teses.xlsx` |
| Teses (pasta oficial) | `Teses\Teses separadas por tema\<tema>\...` |
| Banco gerado das peças reais (nov/2026) | `Teses\Banco de Teses (gerado 2026-11-13)\` — `Banco de Teses.xlsx` e modelos por tema (lado Reclamante) |
| Esqueleto da inicial | `Peças - Petições\Inicial - Esqueleto Reclamação Trabalhista.docx` |
| Planilha de cálculos (modelo) | `Peças - Petições\Inicial - Calculos e Pedidos da Inicial.xlsx` (ler a aba Notas) |
| Modelo do roteiro | `Teses\Ações de caminhoneiros\Entrevistas\Roteiro Completo - Informações para Ações Trabalhistas.docx` |
| Guia passo a passo | `Como fazer a Reclamação trabalhista\` (competência, qualificação, rito, justiça gratuita) |
| Normas coletivas de motoristas | `Teses\Teses separadas por tema\Convenções Acordos e acórdãos Coletivos\Motoristas` |

- As pastas em `Teses` se repetem umas dentro das outras (cópias em loop). **Nunca listar `Teses` de forma
  recursiva** — trava. Listar subpasta por subpasta.
- Ordem de uso das teses: pasta oficial (índice) primeiro; o banco gerado entra para tema que a pasta
  oficial não cobre (aba Lacunas) ou como segunda redação. O acervo solto em `Teses` (2010–2015) é anterior
  à Reforma: só com a aba "Acervo antigo" do índice como guia.
- Word se lê pelo caminho com python-docx (`.venv/Scripts/python.exe`); planilha com openpyxl.

## Etapa 0 — Preparação

1. **Pasta do cliente:** `Y:\processos\<Nome completo do cliente>` (procurar antes: há homônimos
   parciais; criar se não existir). Sem acesso ao Y:, parar e avisar.
2. **Insumos.** Identificar o cenário:
   - roteiro + transcrição → seguir normalmente;
   - só roteiro → avisar que não há transcrição e confirmar com o Dr. Thiago; dá para seguir;
   - só transcrição → gerar o roteiro no modelo do escritório (Etapa 2);
   - nenhum dos dois → parar e pedir.

   A pasta de documentos do cliente vem **desde o início**.
3. **Sincronizar o índice de teses:**
   - listar cada subpasta de `Teses separadas por tema` e comparar caminho + modificação com a coluna
     "Modificado (ms)" da aba Teses;
   - arquivo novo ou alterado: ler inteiro e incluir/atualizar a linha (tema, pedidos, fatos exigidos,
     provas, liquidação, jurisprudência citada, status, alertas);
   - arquivo removido: excluir a linha;
   - gravar o índice de volta (com o mtime de controle) e informar em uma linha: "índice: X novas,
     Y alteradas".

## Etapa 1 — Leitura integral

Ler **tudo**, inteiro: o roteiro e a transcrição; cada documento do cliente (CTPS, TRCT, holerites,
extrato analítico do FGTS, CNIS, cartões de ponto, atestados e laudos, comunicados, prints, PDF de
assinaturas). PDF escaneado e imagem se leem por visão.

Montar uma tabela interna de fatos, cada um com a fonte: item do roteiro, minuto da transcrição ou
documento e página. **Nenhum fato sem fonte.**

## Etapa 2 — Roteiro finalizado (aprovação 1)

- **Base:** cópia do modelo do roteiro (mesma tabela, perguntas, ordem e layout). Se o roteiro chegou
  preenchido, partir dele.
- **Marcação:**
  - **vermelho** = conflito, no formato `[Roteiro: X | Transcrição (mm:ss): Y | Doc. tal, fl. N: Z]`;
  - **azul** = informação que veio só da transcrição ou dos documentos, com a fonte;
  - **amarelo é exclusivo do Dr. Thiago** — nunca usar;
  - pergunta sem resposta = "Não informado".
- **Jornada:** registrar sempre o **dia de descanso semanal** e a folga compensatória de domingo, como o
  cliente relatou. Se não havia folga ou ela vinha depois do 7º dia seguido, marcar como fato que gera
  direito (DSR em dobro; OJ 410 da SDI-1).
- **Ao final, "Perguntas pendentes ao cliente":** só o que as teses do caso exigem e o roteiro não
  respondeu (ex.: CIDs, afastamentos e CAT; sanitário na rota; estado do veículo; advertências; tempo de
  espera, carga e descarga, pernoite; sindicato e norma coletiva).
- Salvar na pasta do cliente como `Nome do Cliente - AAAA MM DD - Roteiro Finalizado.docx` e entregar.
- **Parar.** Pedir que ele marque em amarelo o que entende que gera direito.

## Etapa 3 — Análise dos amarelos (aprovação 2)

1. Reler o arquivo que ele devolveu (puxar de novo da pasta — ele editou). Detectar o amarelo tanto por
   marca-texto (`w:highlight`) quanto por sombreamento de célula (`w:shd`).
2. Devolver um quadro curto: Direito · Marcado? · Posição (Concordo / Discordo / Sugiro incluir) · Por quê ·
   Tese do banco (arquivo + status no índice) · Prova que temos / que falta · Risco.
3. Na análise:
   - sugerir direitos que ele não marcou e que o roteiro sustenta;
   - discordar com motivo concreto: prescrição (bienal a partir da rescisão, quinquenal a partir do
     ajuizamento), falta de prova, tese superada, risco de sucumbência (art. 791-A);
   - tese com status "Revisar" ou "Não usar": dizer o que muda;
   - tema sem tese (aba Lacunas): avisar que a fundamentação será nova.
4. Estimar o rito de forma preliminar.
5. **Parar** até ele aprovar o quadro.

## Etapa 4 — Cálculos

- **Arquivo do caso:** copiar o modelo para a pasta do cliente como
  `Nome do Cliente - AAAA MM DD - Cálculos da Inicial.xlsx`. **Nunca preencher o modelo.**
- **Fontes:** documentos primeiro, roteiro depois. Cada premissa leva comentário com a fonte
  (ex.: "média de 2 feriados/mês — roteiro, item 14").
- **Jornada e base:** divisor em `Dados Gerais!B18` (jornada contratual ou norma coletiva); jornada que
  passa da meia-noite em notação contínua (25:45:00), com linha de médias por ano; horas extras já pagas
  saem dos holerites.
- **Regras de mérito:**
  - intervalo intrajornada: separar antes e depois de 11/11/2017 (depois, só o tempo suprimido, sem
    reflexos); usar o adicional convencional quando a CCT prevê percentual maior;
  - insalubridade: estimar pelo grau provável (frio = 20%), não pelo teto;
  - dano moral: valor da tese, coerente com o art. 223-G;
  - reversão de justa causa: incluir a multa do art. 477, § 8º (Tema 71 de RR repetitivos do TST,
    vinculante); **não** pedir a multa do art. 467 (com controvérsia sobre a modalidade, não há verba
    incontroversa);
  - honorários sucumbenciais: 15% sobre a liquidação, **sem valor e fora do valor da causa** (arts. 322,
    § 1º, e 292 do CPC; IN 41/2018 do TST, art. 12, § 2º). Nunca usar os honorários para passar do teto do
    sumaríssimo.
- **Fechamento:** excluir as linhas de pedido que não se aplicam (as alíneas se refazem sozinhas);
  recalcular com o `recalc.py` da skill xlsx — zero erros — e conferir se os totais são plausíveis.
- **Trava aritmética:** soma dos pedidos = valor da causa = total da planilha. Valores sempre com "R$".
- **Rito:** comparar o total com 40 salários mínimos **do valor vigente** (pesquisar; nunca o número do
  guia). Empresa pequena, fechada ou de citação difícil → considerar o ordinário (regra do guia).
- **Justiça gratuita:** escolher a tese pelo limite de 40% do teto do RGPS **vigente**, também pesquisado.

## Etapa 5 — Redação

1. **Estrutura:** a ordem do Esqueleto (o DNA resume: PRELIMINAR → MÉRITO com síntese fática e tópicos →
   DOS PEDIDOS → DOS REQUERIMENTOS FINAIS → DAS PUBLICAÇÕES → valor da causa → fecho). Corpo em `.md` com a
   marcação da skill `timbrado-nogueira-tovani` (`[end]`, `[proc] Para distribuição`, `#`, `##`, `[s]`,
   `>`, `[fecho]`) e `.docx` pelo script dela:
   `python <skill timbrado-nogueira-tovani>/scripts/aplicar_timbrado.py corpo.md -o "<pasta do cliente>/Nome do Cliente - AAAA MM DD - Reclamação Trabalhista.docx"`.
   Cuidado: sublinhado (`__`) vira traço; lacuna se escreve com pontos.
2. **Qualificação:**
   - reclamante: dados da procuração; CTPS e PIS da CTPS digital ou do TRCT (campos 10 e 17); nome em
     negrito na abertura;
   - abertura do escritório como no DNA: "devidamente representado por seus advogados (instrumento de
     mandato anexo) que abaixo subscrevem, todos com escritório na Rua Antônio da Costa Dias, 311, Vila
     Friburgo, São Paulo – SP, CEP 04782-050, onde deverão receber as notificações e intimações, vem,
     respeitosamente, a presença de Vossa Excelência, propor" → `# RECLAMAÇÃO TRABALHISTA` → `[s]` "pelo
     rito [sumaríssimo/ordinário], em face de" + cada reclamada (razão social, CNPJ, sede, do cartão CNPJ,
     da JUCESP ou do TRCT), nomes em negrito;
   - competência: conferir o CEP do local da prestação na consulta oficial do TRT (TRT-2:
     `aplicacoes8.trt2.jus.br/sis/competenciaTerritorial` — Ruy Barbosa, Zona Leste ou Zona Sul). **O fórum
     vai sempre no endereçamento** (ex.: `EXCELENTÍSSIMO JUÍZO DA ... VARA DO TRABALHO DE SÃO PAULO – SP –
     FÓRUM TRABALHISTA RUY BARBOSA.`), e o tópico da competência cita endereço, CEP, fórum e a portaria
     informada pela consulta.
3. **Preliminares:** as do Esqueleto, com uma exceção: **no TRT da 2ª Região, NÃO incluir "DO JUÍZO 100%
   DIGITAL" nem qualquer requerimento de tramitação 100% digital** (regra do Dr. Thiago, nov/2026). Nos
   demais TRTs, manter. Justiça gratuita: o texto da tese certa entre as três. Juros e correção: ADC 58 +
   Lei 14.905/2024, nunca "a partir da citação". Segredo de justiça quando houver dado sensível.
4. **Síntese fática:** curta, só com os fatos do roteiro finalizado. Jornada sempre com o dia de descanso
   (ou a falta dele).
5. **Mérito:** um tópico por direito aprovado, com a tese do banco como base: trocar os fatos do caso de
   origem (o índice lista quais), aplicar os alertas do índice, manter a voz do escritório (DNA, seção 5),
   texto enxuto, sem repetir argumento. Cada tópico: fato, fundamento (dispositivo, súmula/OJ, precedente
   vinculante) e pedido. Incluir "DA NÃO LIMITAÇÃO DOS VALORES DA INICIAL" (art. 840, § 1º, CLT; IN
   41/2018).
6. **Remissão a documentos:** `(doc. NN)` seguindo a numeração da Etapa 6: 01 Procuração, 02 Declaração,
   03 CTPS e depois na ordem da primeira menção.
7. **Jurisprudência:** só a que está nas teses, transcrita como está, ou ementa nova verificada em fonte
   oficial (número, relator e data conferidos). **Nunca inventar.** Sem verificação: `[CONFERIR
   PRECEDENTE]`. Toda ementa não verificada vai listada no relatório final.
8. **Pedidos:** a tabela da planilha em alíneas `a)`, `b)`… com valor (ponto e vírgula; a última com
   ponto), com a ressalva de que os valores são estimativa. Honorários de 15% (art. 791-A) sem valor.
9. **DAS PUBLICAÇÕES:** texto do DNA (em nome de THIAGO TOVANI, OAB/SP 299.424, sob pena de nulidade).
   Depois: `Dá-se à causa o valor de R$ ... (por extenso).` — total da planilha, sem honorários.
10. **Fecho:** `[fecho]` (Termos em que, pede deferimento / São Paulo, data do protocolo eletrônico / os
    dois sócios).
11. **Dado que falta:** `[PREENCHER: campo]`; peça com marcador aberto não sai para protocolo.
12. **Conferência:** exportar PDF pelo Word (COM, `ExportAsFixedFormat(caminho, 17)`), olhar as páginas e
    corrigir o layout. No TRT-2, buscar "100%" no texto: deve dar zero. Conferir a trava aritmética de novo.
13. **Entrega:** salvar na pasta do cliente e mandar um relatório curto com: teses usadas e o que mudou em
    cada uma; ementas não verificadas; pontos de atenção; sugestões de evolução do banco de teses (a pasta
    de teses só é alterada com o ok explícito do Dr. Thiago).

## Etapa 6 — Documentos para juntada

Feita depois da petição; os documentos já foram lidos na Etapa 1.

- **Destino:** subpasta `Para distribuição` dentro da pasta do cliente. Nunca mexer nos originais.
- **PDF assinado (procuração + declaração + contrato em arquivo único):** separar por conteúdo em
  `01 - Procuração.pdf` e `02 - Declaração de Hipossuficiência.pdf`, **cada um com as páginas do
  comprovante de assinatura digital** (relatório, logs, hashes) ao final. **O contrato de honorários não
  vai para os autos.**
- **Demais arquivos:** `03 - CTPS.pdf`, depois na ordem da primeira menção na inicial; um arquivo por tipo
  (ex.: `04 - TRCT.pdf`, `05 - Holerites.pdf`); documentos que significam coisas diferentes ficam
  separados; **não juntar documento que só supre falta da empresa e não traz ganho ao cliente** (ex.:
  acordo de compensação sem assinatura). Nunca juntar nem recortar controle de jornada da reclamada.
- **Formato e tamanho:**
  - **todo PDF de `Para distribuição` sai em PDF/A-2b** (o PJe recusa PDF comum). Converter como último
    passo, depois de separar, juntar e comprimir, com Ghostscript:
    `gs -dPDFA=2 -dBATCH -dNOPAUSE -dNOOUTERSAVE -sColorConversionStrategy=RGB -sDEVICE=pdfwrite -dPDFACompatibilityPolicy=1 -sOutputFile=saida.pdf PDFA_def.ps entrada.pdf`,
    com uma cópia do `PDFA_def.ps` apontando o `/ICCProfile` para o sRGB (`iccprofiles/default_rgb.icc`).
    No Windows o executável é `gswin64c`; se não estiver instalado, pedir autorização ao Dr. Thiago antes
    de instalar;
  - conferir cada arquivo: `pdfaid:part = 2` e `conformance = B` no XMP, OutputIntent presente, fontes
    embutidas, sem criptografia, mesmo número de páginas do original, páginas legíveis (pymupdf serve para
    tudo isso);
  - imagens viram PDF; várias imagens do mesmo documento viram um PDF só (também em PDF/A);
  - vídeo MP4 pode ser juntado direto no PJe do TRT-2; antes, alguém do escritório precisa ter ouvido o
    áudio;
  - limite do PJe por PDF (documento principal e anexos): **10.485.760 bytes (10 MiB, "10.240 KB" no
    Windows)**, testado no TRT-2 em 03/12/2026; 1 byte a mais é recusado. Medir o arquivo **final**, já em
    PDF/A (a conversão pode aumentar o tamanho), e mirar em até ~9,5 MB por folga. Se passar, comprimir
    primeiro; se ainda passar, dividir por bloco lógico (meses, períodos), nunca no meio de um documento:
    `05 - Holerites (parte 1 de 2).pdf`;
  - MP3/MP4 não têm esse limite na hora de anexar, mas o limite do servidor para mídia não foi testado;
    vídeo grande → avisar o Dr. Thiago antes do protocolo.
- **Conferência cruzada:** todo `(doc. NN)` da petição existe; documento sem menção na peça → perguntar se
  entra no fim ou fica de fora.
- **Entrega:** tabela Nº · Arquivo · Conteúdo · Páginas · Formato (PDF/A-2b) · Onde é citado.

## Regras gerais

- Ler documentos inteiros e citar página. Sem análise parcial.
- Nunca inventar jurisprudência nem dado do cliente.
- Entregar arquivo, não texto picotado no chat. Nada de "vou fazer" sem entrega.
- **Nomes de arquivo:** `Nome do Cliente - AAAA MM DD - Nome do Documento` — nome próprio com iniciais
  maiúsculas e conectivos (de, da, do, das, dos, e) em minúscula; data da produção.
- **PDF para protocolo é sempre PDF/A-2b** — qualquer PDF que o escritório vá juntar no PJe.
- **Teses:** têm prioridade, mas não são imutáveis. Sugerir evolução no relatório; só gravar na pasta de
  teses com ok, e o índice se atualiza na próxima execução.

## Modo automático (esteira do servidor)

Quando chamada pela esteira (motor de tarefas ou vigia da produção), não há quem aprove as Etapas 2 e 3:
- siga o **contrato de saída que vem no pedido** (ele prevalece sobre esta seção: pasta `saida/`, nomes
  dos arquivos, dossiê, parecer da Revisora IA);
- faça as Etapas 1 a 5 sem parar: a análise das Etapas 2 e 3 vai por escrito (ex.: `saida/PASSO1_ANALISE.md`),
  usando só direitos que os fatos com fonte sustentam;
- valores pela skill `liquidacao-previa`; timbrado pela skill `timbrado`
  (`python .claude/skills/timbrado/montar_peca.py --texto saida/PECA.txt --saida "saida/<NOME>.docx"`);
- mesmas regras de conteúdo (TRT-2 sem 100% digital, honorários fora do valor da causa, trava aritmética,
  `[PREENCHER]` e `[CONFERIR PRECEDENTE]`, jornada com dia de descanso);
- registre em `saida/RESUMO.txt`, em até 5 linhas, a peça, as teses usadas e os pontos que pedem
  conferência. A inicial nunca sai para protocolo sem revisão humana.
