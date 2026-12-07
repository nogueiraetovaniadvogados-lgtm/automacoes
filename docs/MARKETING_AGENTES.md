# Agência de marketing no Claude — passo a passo da equipe

São 5 agentes, um por função. Todos rodam no **Claude Code aberto na pasta do sistema**
(`C:\AUTOMAÇOES\automacoes`), o mesmo lugar onde ficam as skills das peças.

| Agente | Faz o quê | Como chamar |
|---|---|---|
| `mkt-pauta` | Monta o calendário do mês ou da semana | `/mkt-pauta` |
| `mkt-roteiro` | Escreve o roteiro do Reels, o carrossel, os stories e a legenda | `/mkt-roteiro` |
| `mkt-video` | Prepara a edição: cortes, legenda .srt, textos na tela e capa | `/mkt-video` |
| `mkt-instagram` | Lê os números do Instagram e faz o relatório da semana | `/mkt-instagram` |
| `mkt-revisao-oab` | Confere tudo contra o Provimento 205/2021 antes de postar | `/mkt-revisao-oab` |

## O fluxo de uma semana

1. **Segunda: pauta.** Digite:
   > /mkt-pauta Monte a pauta da semana de 14/12 com 3 vídeos e 2 carrosséis.
2. **Roteiro de cada tema.** Digite:
   > /mkt-roteiro Reels de 60 s, área Trabalho, tema: "fui demitido no período de experiência, tenho direito a quê?"
3. **Gravação** no celular, como já é feito.
4. **Edição.** No Caption ou no CapCut, gere a legenda automática e exporte o arquivo `.srt`. Depois:
   > /mkt-video Edite este vídeo para 50 s. A transcrição está em X:\Marketing\videos\experiencia.srt
   O agente devolve onde cortar, a legenda corrigida, os textos na tela e a capa. A montagem é feita no app.
5. **Aprovação.** Todo texto passa pela revisão, que os agentes já fazem sozinhos. Para conferir algo escrito à mão:
   > /mkt-revisao-oab Confira esta legenda: (cole o texto)
   Só poste com **STATUS: APROVADO**.
6. **Sexta: números.** Digite:
   > /mkt-instagram Faça o relatório desta semana.

## Dicas para pedir bem
- Diga sempre: **formato** (Reels, carrossel, story, legenda), **área** e **tema**.
- Quanto mais real a dúvida, melhor o conteúdo. Por exemplo: "cliente perguntou se pode sacar o FGTS no pedido de demissão".
- Para mudar alguma coisa, peça na mesma conversa: "deixe o gancho mais curto", "troque o slide 3".
- Para salvar o arquivo, peça "salve no X:". Os arquivos seguem o padrão `N&T - AAAA MM DD - ...`.

## O que os agentes NÃO fazem
- Não postam sozinhos: quem publica é a equipe.
- Não cortam o arquivo de vídeo: o ffmpeg ainda não está instalado. Eles entregam o plano de edição.
- Não inventam números. Enquanto o Meta não liberar as permissões do Instagram, só chegam
  seguidores e total de posts. O resto aparece como "sem dado".

## Quer criar um agente novo?
Um agente é só um arquivo de texto: `.claude\skills\<nome>\SKILL.md`. Copie a pasta de um deles
(por exemplo, `mkt-roteiro`), troque o `name` e a `description` do topo e escreva, em português
simples, **quem ele é, o que recebe, as regras e o que entrega**. Na próxima vez que o Claude Code
abrir, o agente aparece como `/<nome>`. Se o agente for publicar conteúdo, mande-o aplicar a
`mkt-revisao-oab` antes de entregar.

## Onde ver os números
Na **Central de Comando** (`/central.html`), aba **Marketing**: seguidores do @nogueiraetovani,
posts da semana, alcance e visualizações, acima dos números dos anúncios do Meta.
