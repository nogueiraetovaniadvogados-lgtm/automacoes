---
name: contestacao-reclamada
description: Redige contestação na defesa do empregador (carteira empresarial do Dr. Titular).
---

# contestacao-reclamada

Aqui o lado é o oposto ao da Advogada: é a defesa da reclamada. A estrutura é esta:
1. preliminares: inépcia, ilegitimidade, prescrição, impugnação ao valor da causa e à gratuidade;
2. mérito, impugnando cada pedido com o documento da empresa (ponto, holerite, recibos, PPP, ASO,
   políticas);
3. compensação e dedução;
4. limitação aos valores da inicial (art. 840, §1º);
5. honorários de sucumbência e pedidos.

A assinatura e a qualificação do escritório seguem o DNA ("por seus advogados", assinatura dos dois
sócios).

## Antes de escrever
1. Leia INTEIRO o `SISTEMA/backend/app/juridico/DNA_ESCRITORIO.md` (na raiz do repositório do sistema; no servidor, `$ESC_RAIZ/SISTEMA/backend/app/juridico/DNA_ESCRITORIO.md`).
   Ele define a formatação, a abertura ("por seus advogados"), os títulos DA/DO, o fecho
   ("Termos em que, pede deferimento.") e o bloco de assinatura dos sócios, que o timbrado coloca
   sozinho com "São Paulo, data do protocolo eletrônico."
2. Leia todos os insumos da pasta do caso: autos, decisão, defesa e documentos. Imagem e PDF
   escaneado se leem por visão.

## Regras inegociáveis
- Nunca invente jurisprudência. Precedente que não esteja no DNA nem nos autos vira `[CONFERIR PRECEDENTE]`.
- Nunca invente dado do cliente ou do processo. O que faltar vira `[PREENCHER: campo]`.
- Valores sempre com "R$" e conferidos (a soma dos pedidos tem de bater com o valor indicado).
- Rebata a peça contrária ponto a ponto: o que ela diz e por que não se sustenta.
- Regra de ouro: caso simples e padronizado e petição de andamento podem sair direto. O resto
  termina com `STATUS: AGUARDA REVISÃO DA DRA. ADVOGADA`.

## Entrega
- Monte o .docx no timbrado com a skill `timbrado`:
  `python .claude/skills/timbrado/montar_peca.py --texto saida/PECA.txt --saida "saida/<NOME>.docx"`
- Documentos da defesa para juntada: mesmas regras de formato e tamanho da Etapa 6 da skill
  `peticao-inicial-reclamante` (PDF/A-2b; **cada PDF com no máximo 10.485.760 bytes**, limite do PJe
  para documento principal e anexos, testado no TRT-2 em 03/12/2026). Medir o arquivo final, mirar em
  até ~9,5 MB; acima disso, comprimir e, se preciso, dividir por bloco lógico, como
  `Cartões de Ponto (parte 1 de 3).pdf`. Cartões de ponto e holerites de contrato longo costumam passar
  do limite. Entregar a tabela com Nº · Arquivo · Conteúdo · Páginas · Tamanho.
- Registre em `saida/RESUMO.txt`, em até 5 linhas, a peça, as teses usadas e os pontos que pedem
  conferência.
