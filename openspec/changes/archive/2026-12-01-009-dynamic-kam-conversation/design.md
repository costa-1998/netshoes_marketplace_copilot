# Design

## Context

Ver `proposal.md` — Why. O que condiciona o desenho, com evidência do código:

- **`ContextoRedacao`** (`ports/llm_port.py:33`) tem só `nome_seller`, `kpis`,
  `recomendacoes` e `detalhe_preco`. `_contexto_redacao` (`agents/graph.py:378`)
  monta exatamente isso: três KPIs arredondados e frases de recomendação. Nenhum
  nome de produto, nenhum SKU, nenhum ranking.
- **`rotear`** (`agents/router.py`) tem quatro intenções; `catalogo_sku` e
  `conversa` não existem, então "qual meu principal produto?" cai em `padrao`,
  que `gargalos_por_especialista` mapeia para `()` — e `()` significa "todos os
  gargalos", não "nenhum" (`graph.py:229`).
- **`no_consolidar`** sempre chama `_redigir` e sempre recebe `top3`; a resposta
  é sempre a redação ou o template de Top 3. Não há caminho de resposta a uma
  pergunta de catálogo.
- **`extrair_numeros`** (`adapters/llm_validation.py:93`) descarta tokens que
  misturam letra e dígito; `206-0246-068-6` não mistura, então vira cinco
  números. Confirmei: `extrair_numeros("SKU 206-0246-068-6")` devolve
  `[206.0, 246.0, 68.0, 6.0]`. Com o LLM real, isso reprova qualquer redação
  que cite esse SKU.
- **A rota** (`api/routes.py:148`) resolve a sessão e passa adiante apenas
  `id_seller`; `executar` (`graph.py:521`) não recebe turnos e não grava nada.
- **Colunas reais** (fixture e BigQuery têm os mesmos nomes — `schema_mapping`):
  `seller_sku_sales` traz `sku_filho`, `nome_produto`, `unidades_vendidas`,
  `receita_faturada`, `preco_por`, `estoque`, `margem`, `rentabilidade`,
  `tem_1p`, `categoria_curva`. `seller_master` traz `nome_seller`,
  `nota_reputacao`. Não há coluna de "título": o nome é `nome_produto`.
- Não existe diretório `data/`; os CSVs de mock vivem em `tests/fixtures/`
  (gitignorados, cobertos pelo guard de testes unitários).

## Goals / Non-Goals

**Goals**

- Responder perguntas de produto, ranking, estoque e 1P com dados reais do
  seller, em prosa natural.
- Manter intacta a fronteira numérica: nada inventado passa.
- Dar memória de curto prazo à conversa.

**Non-Goals**

- Ver proposal — Non-Goals.

## Decisions

### D1 — `catalogo_sku` como intenção e especialista, com `conversa` separada

**Decisão.** Duas intenções novas: `catalogo_sku` (produto específico, ranking,
estoque, 1P) e `conversa` (saudação, dúvida geral, agradecimento). Ambas
entram em `INTENCOES` e no mapa de ferramentas.

**Racional.** O problema é de classificação antes de ser de redação: enquanto
a pergunta cai em `padrao`, nenhum contexto de catálogo ajuda. Separar
`conversa` de `catalogo_sku` evita que "oi" dispare consulta de catálogo e
evita que "qual meu produto mais vendido?" seja tratado como saudação.

**Fallback determinístico.** Regras ampliadas, na ordem: menção a código de SKU
ou a "produto/produtos/catálogo/SKU/estoque/1P/curva" → `catalogo_sku`;
saudação isolada ("oi", "olá", "bom dia", "tudo bem", "obrigado") sem termo de
dados → `conversa`; senão, as regras atuais.

**Ponto de atenção.** "estoque" já é palavra da intenção `estoque`; como
`rotear` devolve a primeira que casar, a ordem importa. Coloco `catalogo_sku`
antes de `estoque` para que "qual o estoque do SKU X" vire consulta de catálogo,
e mantenho `estoque` para "estou com ruptura?" — que é diagnóstico.

### D2 — Contexto de catálogo auditado, não registros brutos

**Decisão.** `ContextoRedacao` ganha `skus: tuple[SkuNoContexto, ...]`, onde
`SkuNoContexto` tem `sku`, `nome`, `gmv_formatado`, `unidades`, `preco`,
`estoque`, `margem_formatada`, `tem_1p`. Os valores formatados convivem com os
brutos numa estrutura só, para que o conjunto auditado cresça junto.

**Racional.** O modelo precisa dos números **e** do texto para escrever
naturalmente. Mandar o `PerformanceSKU` cru violaria o D9 (registros diários
fora do contexto) e convidaria o modelo a recalcular. Um DTO achatado por SKU
consolidado é o menor contexto que responde nome, ranking, estoque e 1P.

**Limite.** O contexto leva no máximo os N SKUs mais relevantes (ordenados por
GMV) mais o SKU citado na pergunta, se houver — para não estourar o prompt num
catálogo grande.

### D3 — Duas representações no conjunto auditado

**Decisão.** Para cada valor monetário/percentual do contexto, entram no
conjunto auditado o valor bruto e o valor como aparece formatado (`R$ 71.388,00`
→ `71388.0`; `1,89%` → `0.0189`).

**Racional.** É a mesma lição da change 005, estendida ao catálogo: o modelo
cita o que vê. Se o contexto mostra `R$ 71.388,00` e o auditado só tem
`71387.99999`, a redação é reprovada por um centavo de arredondamento. Incluir
a forma formatada remove o falso positivo sem afrouxar a fronteira.

### D4 — Validador numérico reconhece SKU numérico

**Decisão.** `_remover_identificadores` passa a descartar também tokens que
sejam códigos de SKU conhecidos do estado, além dos alfanuméricos. A
implementação recebe o conjunto de SKUs auditados; um token que casa um SKU
conhecido é apagado antes da extração.

**Racional.** `206-0246-068-6` é identificador, não valor — o mesmo argumento
que já vale para `C79-1588-010-38`. A diferença é só que o código é
puramente numérico. Passar o conjunto de SKUs do estado é mais seguro que uma
heurística de "parece código", porque não apaga número legítimo.

**Alternativa descartada.** Heurística de formato (dois ou mais hífens). Frágil:
`R$ 1.234,56` e códigos variam. O conjunto explícito é verificável.

### D5 — Memória de turnos na sessão, com limite

**Decisão.** O estado da sessão ganha `turnos: list[{papel, texto}]`. A rota lê
os últimos turnos e injeta no estado; ao final, grava o par pergunta/resposta.
Limite de `MAX_TURNOS_MEMORIA` (ex.: 6 pares), descartando os mais antigos.

**Racional.** Sem gravação, "e qual o estoque dele?" não tem referente. Gravar
na sessão mantém o servidor como fonte de verdade e faz o simulador funcionar
sem depender do histórico do navegador.

**Ponto de atenção.** O turno gravado é a **resposta final**, não o contexto;
e o texto do turno anterior entra no contexto do LLM como referência, não como
instrução. O isolamento por seller da sessão já garante que um seller não lê
turnos de outro.

### D6 — Card sob demanda por intenção

**Decisão.** `no_renderizar` só renderiza quando a intenção está em
`INTENCOES_COM_CARD = {diagnostico, preco, resumo}` e há recomendações.

**Racional.** O card é um artefato de diagnóstico; anexá-lo a "qual o nome do
SKU X" polui a resposta. A decisão fica no grafo, onde a intenção é conhecida,
e não no renderer.

### D7 — Prompts com resposta direta e fallback específico

**Decisão.** O prompt do redator passa a receber a intenção e os turnos
recentes, e instrui: responder a pergunta na primeira frase; usar o template de
Top 3 **somente** quando a intenção for diagnóstico/simulação e o seller não
tiver feito pergunta pontual. O fallback determinístico ganha um texto por
intenção (`_texto_catalogo`, `_texto_conversa`), em vez de cair sempre no Top 3.

**Racional.** O template fixo não é só feio: é a resposta errada. Um fallback
por intenção mantém a resposta correta mesmo quando o LLM falha ou é reprovado.

## Risks / Trade-offs

- **Contexto maior, mais chance de citação fora do auditado.** Mitigado por D3:
  o auditado cresce com o contexto.
- **Memória pode confundir intenção.** Um turno anterior sobre estoque pode
  enviesar o próximo. Mitigado por usar os turnos só como referência de
  pronomes/assunto, e a intenção vem da mensagem atual.
- **SKU citado que não existe no catálogo.** A resposta deve dizer que não
  encontrou, não inventar. Entra como cenário no spec.

## Migration Plan

Aditiva no contrato HTTP. A sessão antiga sem `turnos` é lida como vazia. O
deploy é o `deploy/deploy.sh` de sempre.

## Open Questions

Nenhuma que bloqueie. Card e memória foram decididos com o usuário.