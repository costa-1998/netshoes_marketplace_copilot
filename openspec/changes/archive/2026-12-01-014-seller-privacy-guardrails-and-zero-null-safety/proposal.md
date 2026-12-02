# Proposal: Guardrails de Privacidade do Seller e Zeros/Nulos como Dado Não Preenchido

## Why

Três defeitos concretos, todos com o mesmo sintoma: **o copiloto fala ao seller
coisas que não deveria falar, e acusa gargalo com dado que ninguém mediu.**

1. **Zero e nulo viram medição.** O motor determinístico trata `0.0` como valor
   legítimo em campos de estado. Um `winner_avg_price` zerado faz o guardrail
   de Buy Box comparar preço com zero; uma `cobertura` zerada acusa ruptura de
   Curva A imediata; um `delta_prazo` nulo é lido como "sem desvio" por causa
   de `registro.delta_prazo or 0.0`. O efeito é o pior possível num copiloto
   auditado: gargalo inventado a partir de campo vazio, e a confiança do seller
   quebrada no primeiro contato. A spec `sku-aggregation` já proíbe "ausência
   tratada como zero"; a regra existe no papel e não vale no motor.

2. **O estoque 1P vaza para o texto.** A trava anti-canibalização é uma regra
   interna correta — não se reduz preço de SKU em que a própria Netshoes
   compete. Mas ela **aparece** no texto entregue ao seller: nota de fallback
   ("SKUs com estoque 1P ativo... não disputar a Buy Box contra a própria
   Netshoes"), selo em listagem de catálogo, campo "Status 1P" na ficha
   técnica, e um rótulo de gargalo "Estoque 1P ativo". Isso expõe a operação
   interna da plataforma ao seller — que passa a saber que a Netshoes compete
   com ele — e é justamente o que a regra queria evitar. Pior: o gargalo
   `trava_1p` chega ao motor de diagnóstico e **estoura** (`KeyError`) porque
   não existe fórmula de impacto para ele.

3. **Métricas internas da plataforma aparecem no card e na redação.** O card
   PNG exibe `CONVERSÃO` e `RENTABILIDADE` da loja, e o contexto entregue ao
   modelo carrega `margem`, `rentabilidade`, `taxa_conversao`, `sessoes` e
   `cliques`. São números que a Netshoes usa para decidir, não indicadores que
   o seller contratou para ver — e o modelo, tendo o número à mão, o repete.
   A orientação comercial correta é a mesma sem eles: **delta percentual**
   contra o vencedor da Buy Box, **variação percentual** de navegação contra o
   período anterior e **participação percentual** do SKU na receita do seller.

## What Changes

1. **Zero, `0.0` e nulo deixam de ser medição no motor determinístico.**
   Campos de medição passam a ser avaliados com uma regra única: valor ausente,
   zero ou negativo é **dado não preenchido**, e o guardrail que depende dele
   resulta em `NAO_AVALIAVEL` — nunca em bloqueio, nunca em aprovação. Vale
   para preço praticado, preço vencedor, prazo, cobertura, receita e volume de
   navegação. `schema_mapping` marca como `zero_e_ausencia` as colunas de
   preço/prazo da view, e o domínio reforça a regra para toda origem.

2. **Silêncio total sobre 1P.** A trava continua idêntica — redução de preço
   segue proibida para SKU com 1P ativo, e a simulação segue rejeitando — mas
   **nenhuma palavra sobre 1P chega ao seller**: sai do fallback determinístico,
   dos dois prompts, da ficha técnica, do selo de catálogo, da nota de
   guardrail e do rótulo de gargalo. `classificar_gargalo` deixa de emitir
   `TRAVA_1P` como gargalo (era a origem do `KeyError` e do vazamento):
   presença de 1P é trava de ação, não diagnóstico. O validador passa a
   reprovar qualquer redação que mencione "1P", "estoque 1P", "estoque próprio"
   ou a disputa de Buy Box contra a própria Netshoes.

3. **Sigilo das métricas internas e deltas percentuais.**
   `rentabilidade`, `margem`, `comissão`/`take_rate`, `taxa de conversão`/`CVR`
   e contagens absolutas de `visitas`/`sessões` saem do card, do contexto
   entregue ao modelo e da ficha técnica — e o validador reprova quem os citar.
   O card troca `CONVERSÃO` e `RENTABILIDADE` por `RECEITA (GMV)`,
   `UNIDADES VENDIDAS` e `PARTICIPAÇÃO TOP 3`. As comparações passam a ser
   percentuais: `8,5% acima do preço vencedor`, `2,4% acima do prazo vencedor`,
   `−12,0% de sessões vs. período anterior` e `responsável por 14,5% da receita
   do período`.

## Capabilities

### Modified Capabilities

- `guardrails`: zero/nulo/negativo em campo de medição resulta em não
  avaliável em toda regra que decide gargalo; a trava 1P permanece
  bloqueante na ação e deixa de ser sinalizada ao seller.
- `diagnostic-engine`: gargalo, severidade e impacto só com insumo medido; a
  ação recomendada não menciona 1P; o diagnóstico expõe delta percentual e
  participação na receita.
- `card-rendering`: os KPIs do card passam a ser receita, unidades vendidas e
  participação do Top 3 — sem conversão nem rentabilidade.
- `llm-orchestration`: o contexto auditado perde as métricas internas; a
  redação só pode citar delta percentual, variação percentual e participação;
  o filtro de caixa preta passa a reprovar 1P e métricas da plataforma.
- `seller-data`: zero em coluna de medição é normalizado como ausência também
  na origem, e não apenas no domínio.
- `proactive-outreach`: a estratégia pré-computada de cada gargalo é reescrita
  sem métrica interna e com delta percentual, preservando a auditoria numérica.

## Impact

- **Arquivos alterados:** `domain/guardrails.py`, `domain/price_simulation.py`,
  `domain/diagnostic_engine.py`, `domain/aggregation.py`,
  `adapters/schema_mapping.py`, `adapters/llm_validation.py`,
  `adapters/adk_llm.py`, `adapters/card_renderer.py`,
  `ports/renderer_port.py`, `templates/recommendation_card.html`,
  `apresentacao.py`, `agents/graph.py`, `agents/proativo.py`,
  `agents/contexto.py`, `agents/adk_pipeline.py`, `agents/router.py`,
  `prompts/kam_consultative_instructions.txt`,
  `prompts/outreach_instructions.txt`, `docs/ARQUITETURA_TECNICA.md`,
  `README.md`.
- **Contratos externos preservados:** `POST /chat`, `POST /outreach`,
  `GET /health` e os schemas de resposta não mudam de forma. O
  `CardViewModel` muda de campos (dois saem, dois entram) — é contrato interno
  da porta de renderização, coberto por teste próprio.
- **Regras de negócio preservadas:** a trava 1P continua bloqueando redução de
  preço e a simulação continua exigindo o piso de rentabilidade. Nada disso é
  afrouxado; o que muda é o que o seller **vê**.

## Non-Goals

- Mudar o piso de rentabilidade, o limite de cancelamento, a cobertura mínima
  de Curva A ou qualquer limiar de negócio.
- Recalcular gargalo ou impacto com dado ausente por imputação, média ou
  estimativa: ausência continua sendo ausência.
- Criar série histórica nova para "período anterior": a variação percentual de
  navegação usa as duas metades da janela já lida.
- Alterar o contrato do card como imagem: continua sendo PNG, mesma largura.
- Reescrever a persona da Nath ou o desenho do contato proativo (change 013).