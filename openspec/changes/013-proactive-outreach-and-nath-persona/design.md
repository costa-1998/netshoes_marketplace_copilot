# Design

## Context

Ver `proposal.md` — Why. O que condiciona o desenho:

- **`nome_fantasia` não existe hoje.** `SellerMaster` (`domain/models.py`) tem
  `id_seller`, `nome_seller`, `nota_reputacao`, `contato_nome`,
  `contato_telefone`, `contato_email`, `rentabilidade`, `taxa_conversao`,
  `percentual_de_comissao`. A fixture `tests/fixtures/seller_master.csv` tem
  exatamente essas 9 colunas, e a tabela real
  `pdia0024.netshoes_marketplace_copilot.seller_master` também — verificado ao
  vivo: 9 colunas, 5 linhas, nenhuma delas `nome_fantasia`. O requisito da
  change assume o campo; o desenho precisa lidar com a ausência.
- **A sessão já é o canal de estado.** `SessionStorePort` guarda um `dict`
  livre por `(chave_sessao, id_seller)`, com TTL e isolamento por seller.
  `POST /chat` já grava `turnos` ali; `agents/adk_session.py` lê e escreve o
  mesmo dicionário. Não é preciso armazenamento novo.
- **O diagnóstico é determinístico e barato.** `diagnosticar_catalogo` +
  `consolidar_top3` produzem, por SKU filho, gargalo, severidade, ação,
  impacto em R$/mês e guardrails. É a mesma conta nos dois turnos.
- **A redação é um `LlmAgent` com `after_model_callback`.** `auditar_redacao`
  valida termos internos e números antes de o evento ser emitido, e substitui
  a resposta reprovada. O caminho proativo precisa da mesma fronteira, com
  regras próprias (comprimento e gancho).
- **`MockKamLlm` decide o texto pelo `response_schema`.** Um segundo uso de
  `RedacaoResposta` cairia no template consultivo; é preciso distinguir o modo.

## Goals / Non-Goals

**Goals**

- Abrir a conversa com o seller sem ele ter perguntado nada, citando o nome
  fantasia e os 2–3 gargalos mais caros, terminando com um gancho de escolha.
- Não recalcular no turno seguinte: o plano já foi computado e está na sessão.
- Manter a auditoria numérica intacta nos dois turnos — proativo e
  aprofundamento.
- Degradar sem quebrar quando a origem não tem `nome_fantasia`.

**Non-Goals**

- Ver `proposal.md` — Non-Goals.

## Decisions

### D1 — `nome_fantasia` opcional, com fallback declarado para `nome_seller`

**Decisão.** `SellerMaster` ganha `nome_fantasia: str | None = None`. A
exibição usa `nome_fantasia or nome_seller`; quando os dois faltam, usa
"seu seller" (nunca `id_seller`, que é identificador, não nome).

**Racional.** A coluna não existe na origem real. Adicioná-la como obrigatória
faria toda leitura do BigQuery falhar; como opcional, o caminho remoto
degrada para `nome_seller` — que na prática já é o nome comercial da loja — e
o caminho local exibe o fantasia de verdade, porque a fixture e o gerador
ganham a coluna.

**Propagação.** `_CAMPOS_MASTER` (`adapters/mock_seller_data.py`) ganha a
coluna; o BigQuery já itera `SellerMaster.model_fields` e `_valor_coluna`
devolve `None` para coluna ausente, então nada quebra. `scripts/
generate_synthetic_data.py` passa a emitir a coluna.

### D2 — O plano vai para a sessão como JSON serializável, não como objetos

**Decisão.** O contato proativo grava em `estado["proativo"]` um dicionário
puro (serializável, compatível com Firestore):

```
{
  "data_referencia": "2026-12-01",
  "nome_fantasia": "Futebol Shop Oficial",
  "kpis": {"gmv": ..., "conversao": ..., "rentabilidade": ...},
  "gargalos": [
    {
      "ordem": 1,
      "gargalo": "ruptura_curva_a",
      "sku_pai": "...", "sku_filho": "...", "nome_produto": "...",
      "severidade": "critica",
      "acao_recomendada": "reposicao_estoque",
      "impacto_mensal_estimado": 1234.56,
      "motivo": "...",
      "estrategia": ["frase acionável 1", "frase acionável 2"],
      "guardrails": [{"guardrail": "...", "resultado": "aprovado", "motivo": "..."}],
      "simulacao_preco": {...} | null
    }
  ],
  "valores_auditados": [1234.56, ...],
  "mensagem_inicial": "texto enviado pela Nath"
}
```

**Racional.** O `SessionStorePort` guarda `dict`; Firestore exige JSON. Guardar
`DiagnosticoSKU`/`Recomendacao` como objetos obrigaria a ressuscitar o tipo na
leitura e a manter um caminho de serialização por objeto. Guardar o dicionário
cru e reconstruir na leitura (`DiagnosticoSKU(**d)`) mantém uma única
representação persistida e testável.

**Estratégia pré-computada.** Cada gargalo recebe `estrategia`, uma lista de
frases acionáveis montadas no momento do contato a partir do diagnóstico e da
simulação já auditados (`_detalhe_preco`, `formatar_moeda`,
`ROTULO_ACAO`). É o "plano detalhado" que o turno seguinte entrega — calculado
uma vez, citado depois.

### D3 — Dois agentes de redação, um contrato, a mesma auditoria

**Decisão.** O contato proativo monta um `Workflow` mínimo — `START → redigir
_proativo` — com `LlmAgent(name="redigir_proativo", instruction=instrucao
_proativo, output_schema=RedacaoResposta, output_key="redacao",
after_model_callback=auditar_contato_proativo, on_model_error_callback=
ao_falhar_modelo_proativo)`. O `Runner` e a ponte de sessão são os mesmos do
pipeline de chat.

**Racional.** Um prompt separado (`outreach_instructions.txt`) permite
instruir um formato que o prompt consultivo não deve produzir: mensagem
curta, sem lista numerada de plano de ação, terminando em pergunta. Reusar
`RedacaoResposta` mantém um só contrato de saída — o validador e o mock já
sabem lidar com `{"texto": ...}`.

**Distinção no mock.** `ContextoRedacao` ganha `modo: Literal["consultivo",
"proativo"] = "consultivo"`. `MockKamLlm` redige por `redigir_proativo` quando
`modo == "proativo"`, e por `redigir_por_template` nos demais casos. Sem isso o
modo local devolveria a resposta consultiva na rota proativa e divergiria do
real.

### D4 — Gancho obrigatório e mensagem curta: validação, não instrução

**Decisão.** `auditar_contato_proativo` reprova a redação que: (a) ultrapasse
`LIMITE_CARACTERES_PROATIVO = 700`; (b) não termine com pergunta (o gancho);
(c) cite termo interno; (d) cite número fora do conjunto auditado do plano.
Reprovada, a resposta é **substituída** pelo texto determinístico de
`texto_proativo_deterministico(proativo)`, escrito no mesmo tom e sempre
terminando com "Em qual desses gargalos você quer focar primeiro?".

**Racional.** O mesmo argumento da fronteira numérica: instrução de prompt não
é verificável, comparação é. O gancho é o que transforma mensagem proativa em
conversa; se o modelo o omitir, o texto vira relatório — e o fallback
determinístico garante que a promessa da capability não dependa do modelo.

**Comprimento.** 700 caracteres cabem em duas telas de WhatsApp sem rolagem
longa. O fallback também respeita o limite: entra com no máximo 3 gargalos,
e corta os que não couberem em vez de truncar frase.

### D5 — Aprofundamento por seleção determinística do gargalo

**Decisão.** `resolver_gargalo_proativo(mensagem, proativo) -> int | None`
resolve a escolha do seller por três critérios, nesta ordem:

1. **Ordinal** — "primeiro", "segundo", "terceiro", "1", "2", "3", "o de
   estoque" quando há um só de estoque;
2. **Tipo de gargalo** — palavras-chave por gargalo ("ruptura"/"estoque",
   "preço"/"buybox", "frete"/"prazo", "funil"/"checkout", "cancelamento");
3. **SKU ou nome do produto** — código citado, ou token do `nome_produto`.

Sem correspondência, devolve `None` e o turno segue o caminho normal do chat.

**Racional.** O seller responde em linguagem natural e curta ("vamos focar no
primeiro"). A resolução tem de ser determinística — o modelo não escolhe qual
plano aplicar, do mesmo modo que não escolhe o SKU da simulação. Ambíguo (dois
gargalos de estoque e a mensagem só diz "estoque") cai no de maior impacto,
que é a ordem em que o plano foi apresentado.

**No pipeline.** `no_mapear` chama o resolvedor; com resultado, grava
`ctx.state["gargalo_foco"] = ordem` e roteia para `diagnostico` (ou `preco`
quando o gargalo é de preço). `no_especialista` vê `gargalo_foco` e, em vez de
ler a porta, **reconstrói** `diagnosticos`, `recomendacoes`, `consolidados`
vazios e `simulacao_preco` do plano armazenado. `registros` fica vazio, e a
nota 1P não se aplica — ela já está dentro da estratégia armazenada.

**Por que não reler a porta.** O seller escolheu um gargalo de um diagnóstico
que já foi feito; reler poderia trazer números diferentes dos que a mensagem
proativa citou, e a conversa contradiria a si mesma. A sessão é a fonte de
verdade do plano até o próximo contato.

### D6 — `POST /outreach` é aditivo e não altera `POST /chat`

**Decisão.** `POST /outreach` aceita `X-Seller-Id` e opcionalmente `X-Sessao`,
resolve a sessão com o mesmo `_resolver_sessao` do chat e devolve
`RespostaOutreach` (`id_sessao`, `resposta`, `gargalos_resumo`,
`card_png_base64`, `correlation_id`, `id_seller`). `gargalos_resumo` é uma
lista de `{ordem, gargalo, sku, nome_produto, impacto_formatado}` — o que o
simulador precisa para nada, mas o cliente tipado usa para telemetria.

**Racional.** Um endpoint próprio deixa o disparo explícito e separa o
orquestrador proativo do reativo. Reutilizar `_resolver_sessao` garante as
mesmas quatro regras de dono de sessão, sem duplicar a lógica de isolamento.

**Erros.** Mesmo mapeamento do chat: erro de domínio → 422, inesperado → 500
com `correlation_id`, sem vazar detalhe.

### D7 — O simulador dispara o contato e continua na mesma sessão

**Decisão.** Botão "Contato proativo" ao lado de "Nova conversa". Aciona
`POST /outreach` com o seller selecionado (sem `X-Sessao`), exibe o balão da
Nath com o card quando houver, guarda o `id_sessao` devolvido e passa a
reenviá-lo nos turnos seguintes — é o que faz "vamos focar no primeiro"
encontrar o plano.

**Racional.** O botão precisa iniciar uma conversa **nova** (senão herda
`turnos` e `proativo` de uma conversa anterior), mas a conversa seguinte tem
de ser a mesma da mensagem proativa. Limpar `estado.sessao` antes do disparo e
adotar o devolvido resolve os dois.

### D8 — Prompt consultivo ganha a Nath sem perder nenhuma regra

**Decisão.** `kam_consultative_instructions.txt` troca a abertura ("KAM Sênior")
pela identidade Nath da Netshoes e adiciona uma seção de tom (próxima, leve,
esportiva, WhatsApp, cumprimento pelo nome fantasia quando pertinente). As
seções `PERSONALIDADE E TOM` (com a Regra Antivaguidão e o par ruim/bom),
`COMO LER O DADO`, `FORMATO POR INTENÇÃO` e `REGRAS INVIOLÁVEIS` (incluindo
CAIXA PRETA e a trava 1P) permanecem — o tom muda, as regras não.

**Racional.** Persona é camada de superfície. Se o tom e a fronteira numérica
morassem no mesmo parágrafo, ajustar o tom arriscaria afrouxar a fronteira. A
separação de seções deixa a mudança auditável por leitura.

**`nome_fantasia` no contexto.** `ContextoRedacao` ganha `nome_fantasia`; o
prompt pede o cumprimento por ele "quando pertinente". Sem o campo, o fallback
é `nome_seller`, então o prompt funciona nos dois casos.

## Risks / Trade-offs

- **`nome_fantasia` ausente na origem real.** Aceito e mitigado por D1: o
  caminho BigQuery exibe `nome_seller`. Quando a coluna existir, passa a
  valer sem mudança de código.
- **Mensagem proativa longa demais.** Mitigado por D4 (limite + fallback). O
  risco residual é o fallback ser mais seco que o texto do modelo; aceito,
  porque a alternativa é enviar um relatório.
- **Plano armazenado envelhece.** O plano é do momento do contato. Um seller
  que responde três dias depois recebe o plano daquele dia. Aceito: o TTL da
  sessão limita a janela, e um novo `POST /outreach` recalcula.
- **Sessão maior.** O plano completo de até 3 gargalos com estratégias
  adiciona alguns KB por sessão. Aceito: é o que evita reler o BigQuery no
  aprofundamento.
- **Ambiguidade na escolha.** "Quero resolver o estoque" com dois gargalos de
  estoque escolhe o de maior impacto. Aceito: é a ordem em que a Nath os
  apresentou, e o seller pode corrigir no turno seguinte.