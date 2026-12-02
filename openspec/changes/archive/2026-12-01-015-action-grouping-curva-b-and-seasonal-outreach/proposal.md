# Proposal: Agrupamento de Ações, Curva B e Contato Proativo Sazonal

## Why

A 014 ensinou o copiloto a **não** vazar a régua interna. Falta agora a outra
metade: fazer o que sobra chegar ao seller no formato em que ele consegue agir.
Quatro lacunas concretas, todas visíveis na conversa de hoje:

1. **O produto aparece só como código.** O fallback escreve
   `SKU D41-0914-060-UN`, o card mostra `D41-0914-060-UN` no lugar do nome, e a
   abertura proativa cita `Caneca Térmica Inox Palmeiras 1200ml — Reposição de
   estoque`. No WhatsApp, entre um pedido e outro, o seller não reconhece
   `D41-0914-060-UN`. Além disso, nada é destacado: uma resposta com cinco
   números em sequência tem a mesma aparência de uma sem nenhum, e o simulador
   hoje **quebra** `**negrito**` (a regex de ênfase consome um asterisco e
   imprime o outro).

2. **Três SKUs com o mesmo problema viram três ações repetidas.** Quando três
   itens precisam de ajuste de frete, o Top 3 gasta as três vagas dizendo a
   mesma coisa três vezes, e o seller lê três comandos iguais em vez de uma
   decisão com o impacto somado. Na orientação de preço, o motor sabe que o
   item está 8,5% acima do vencedor — mas diz só isso; não diz que **reduzir
   8,5%** é o que iguala a oferta.

3. **Curva B não tem porta de entrada.** O motor só sabe apontar defeito. Um
   SKU de Curva B que cresce em demanda, que já responde por uma fatia
   relevante da receita e que está a 4% do preço vencedor é a melhor
   oportunidade da loja — e não aparece em lugar nenhum, porque não é gargalo.
   O copiloto fica só corretivo num catálogo onde a maior parte do crescimento
   está fora da Curva A.

4. **A Nath se apresenta como "KAM Virtual" e ignora o calendário.** A primeira
   mensagem do `POST /outreach` não diz o nome nem o cargo dela; e a rotina
   semanal de segunda-feira, o Dia das Mães, a Black Friday e o Natal não
   existem no plano — o mesmo texto sai em novembro e em março, e nenhum
   produto sazonal é destacado no pico de procura.

## What Changes

1. **Identificação amigável e ênfase.** Todo produto passa a ser referido como
   **`Nome (SKU)`** — na abertura proativa, no diagnóstico, na ficha técnica,
   nas simulações, no contexto do modelo e no card PNG. Percentuais, valores
   financeiros e a ação principal vão em negrito. O simulador passa a renderizar
   `**negrito**` corretamente.

2. **Agrupamento de ações idênticas.** Recomendações que compartilham a mesma
   ação são apresentadas como **uma ação única**, listando os produtos
   envolvidos, o impacto individual de cada um e o impacto combinado. O corte de
   três vagas continua valendo: agrupar é apresentar melhor o que já foi
   selecionado, não recomendar mais. Na orientação de preço entra o percentual
   exato de ajuste — "reduza o preço em **7,5%** para igualar a oferta
   vencedora" — sempre sujeito à trava de preço e ao piso.

3. **Oportunidades de ascensão na Curva B.** O motor determinístico passa a
   avaliar SKUs de Curva B **sem gargalo** que reúnam sinais de ascensão:
   crescimento percentual de demanda, participação relevante na receita e gap
   percentual pequeno frente ao vencedor da Buy Box. O resultado é uma alavanca
   de crescimento — não um gargalo, e sem impacto em reais inventado.

4. **Nath, rotina semanal e inteligência sazonal.** A abertura do contato
   proativo passa a se apresentar pelo nome e cargo, mantendo a trilha enxuta e
   o gancho de escolha. `POST /outreach` aceita opcionalmente a ocasião
   (`rotina_semanal`, `data_dupla`, `dia_das_maes`, `dia_dos_pais`,
   `black_friday`, `natal`, `dia_do_consumidor`) e, sem ela, infere pela data.
   A ocasião ativa cruza categoria e nome dos SKUs para destacar os produtos com
   maior potencial no pico de procura.

## Capabilities

### Modified Capabilities

- `guardrails`: o limite de três recomendações continua valendo, e passa a
  existir a regra explícita de agrupamento — recomendações de ação idêntica são
  apresentadas juntas, com impacto combinado.
- `diagnostic-engine`: o motor avalia ascensão de Curva B e expõe a alavanca de
  crescimento com os sinais que a sustentam.
- `llm-orchestration`: o contexto e a redação passam a usar `Nome (SKU)`, a
  ênfase em dado crítico e a ação agrupada, com o percentual de ajuste de preço.
- `proactive-outreach`: a abertura se apresenta como Nath, Gerente de Contas, e
  o plano carrega o calendário comercial com os produtos sazonais.
- `card-rendering`: o card identifica o produto por nome e SKU, agrupa por ação
  e destaca nome, impacto e ação.
- `chat-api`: `POST /outreach` aceita ocasião opcional, validada, e a inferência
  por data quando ela não vem.
- `whatsapp-simulator`: a página renderiza `**negrito**` e permite escolher a
  ocasião do disparo proativo.

## Impact

- **Arquivos novos:** `domain/agrupamento.py`, `domain/ascensao.py`,
  `domain/calendario_comercial.py`.
- **Arquivos alterados:** `apresentacao.py`, `agents/graph.py`,
  `agents/proativo.py`, `agents/outreach.py`, `agents/contexto.py`,
  `adapters/adk_llm.py`, `adapters/card_renderer.py`,
  `ports/renderer_port.py`, `templates/recommendation_card.html`,
  `templates/whatsapp_simulator.html`, `api/schemas.py`, `api/routes.py`,
  `prompts/kam_consultative_instructions.txt`,
  `prompts/outreach_instructions.txt`, `docs/ARQUITETURA_TECNICA.md`,
  `README.md`.
- **Contratos externos:** `POST /outreach` ganha corpo **opcional** — sem corpo,
  o comportamento atual é preservado. `POST /chat`, `GET /health` e os schemas
  de resposta não mudam de forma.
- **Contrato interno:** `CardViewModel.recomendacoes` passa a ser uma lista de
  ações agrupadas. É contrato da porta de renderização, coberto por teste
  próprio.
- **Regras de negócio preservadas:** a trava de preço, o piso de rentabilidade,
  o sigilo de métricas internas e o silêncio sobre estoque próprio (014)
  continuam idênticos. O percentual de ajuste é diagnóstico; a autorização para
  cortar continua sendo do guardrail.

## Non-Goals

- Mudar qualquer limiar de negócio (piso, cobertura mínima, limite de
  cancelamento, janela de 14 dias).
- Estimar impacto financeiro em reais para a alavanca de Curva B: sem fórmula
  declarada, o valor seria inventado. A alavanca expõe os sinais medidos.
- Ampliar o Top 3 para além de três SKUs: o agrupamento é de apresentação.
- Criar série histórica nova para medir crescimento: usa-se a variação entre as
  duas metades da janela já lida, como na 014.
- Buscar calendário em serviço externo: a tabela de datas é local e
  determinística.
- Redesenhar o card como imagem ou trocar o canal do simulador.