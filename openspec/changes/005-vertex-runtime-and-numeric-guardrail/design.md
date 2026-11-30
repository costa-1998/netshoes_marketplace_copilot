# Design

## Context

Ver `proposal.md` — Why. O que importa para o desenho é **por que a suíte atual
não pegou nenhuma das duas falhas**, porque isso determina onde os testes novos
precisam morar.

O caminho `LLM_BACKEND=mock` usa `MockLLMAdapter`, que:

- interpreta por `rotear(mensagem)` — nunca chama rede, então um modelo 404 é
  invisível;
- redige por `_redigir_por_template`, que lista SKU, gargalo e impacto em reais
  formatados (`R$ 5.270,00`) e **nunca cita KPI fracionário**.

Logo, nenhum teste com o mock jamais exercitou um número como
`0.018377065422352904` chegando ao extrator. O defeito estava no ponto cego
entre os dois adapters, não dentro de um deles.

O extrator (`llm_validation.py`) é a única barreira que impede o modelo de
introduzir número não auditado — a spec `llm-orchestration` exige que a saída
divergente seja descartada. Por isso a correção precisa ser **cirúrgica**: o
objetivo é reconhecer mais *formas de escrever o mesmo número*, jamais aceitar
mais *números*.

## Goals / Non-Goals

**Goals**

- O extrator reconhece qualquer forma em que o próprio sistema possa exibir um
  valor auditado (moeda pt-BR, decimal de muitas casas, notação científica).
- O conjunto auditado cobre as duas formas (bruta e arredondada) de cada KPI,
  para que a redação não seja descartada por escolher a forma "errada".
- A configuração padrão executa de fato o caminho generativo no ambiente
  provisionado.

**Non-Goals**

- Aumentar a precisão do que o modelo pode citar: o conjunto auditado continua
  fechado.
- Reescrever o prompt de redação. O problema era de verificação, não de
  instrução.
- Tornar o `gemini-2.5-pro` disponível: isso é provisionamento de GCP, fora do
  escopo do código.
- Introduzir retry ou fallback entre modelos: um modelo 404 é erro de
  configuração, e degradar para o determinístico com log é o comportamento
  correto já especificado.

## Decisions

### D1 — Estender o padrão do extrator em vez de reescrever o parser

**Decisão.** `_PADRAO_NUMERO` passa de
`\d{1,3}(?:\.\d{3})+(?:,\d+)?|\d+(?:[.,]\d+)?` para uma alternação que aceita
grupos de milhar repetidos e múltiplos grupos decimais, mais um sufixo de
expoente opcional.

**Racional.** O padrão atual tem duas limitações independentes: (a) o ramo
decimal aceita **um** separador, então `0.018377065422352904` casa só até
`0.018`; (b) o ramo de milhar exige exatamente o formato `1.234.567`, então
`142,304.12` (en-US) não é reconhecido como milhar e vira `142` + `304.12`.

**Alternativas consideradas.**

- *Parsear com `decimal.Decimal` e uma gramática própria.* Mais robusto, mas
  reescreve o que funciona e amplia a superfície de erro de um guardrail de
  segurança. Descartado: o formato de entrada é produzido pelo próprio sistema.
- *Arredondar o texto antes de validar.* Mascararia a divergência em vez de
  medi-la — o extrator deixaria de ver o que o modelo realmente escreveu.
  Descartado por enfraquecer o guardrail.
- *Proibir o modelo de citar KPI.* Simplifica o extrator, mas empobrece a
  redação consultiva que a spec `llm-orchestration` exige. Descartado.

**Ponto de atenção.** A ordem dos ramos importa: o ramo de milhar precisa ser
tentado antes do ramo decimal simples, senão `142.304,12` casa como `142.304`
e sobra `,12`. A âncora de borda (não casar no meio de um token maior) é
preservada.

### D2 — Limitar a precisão no contexto e ampliar o conjunto auditado, não o padrão

**Decisão.** Os KPIs em `_contexto_redacao` são arredondados para exibição
(4 casas) **e** o valor bruto continua indo para `_valores_auditados`; o
arredondado é adicionado ao conjunto auditado.

**Racional.** São dois problemas distintos que se resolvem em dois lugares:
o contexto é sobre **o que o modelo vê** (ruído de IEEE 754 convida o modelo a
copiar 17 casas, que é feio e instável), e o conjunto auditado é sobre **o que
é aceito** (o modelo pode citar tanto a forma exibida quanto a bruta). Corrigir
só o extrator deixaria a resposta correta porém ilegível; corrigir só o
contexto deixaria a redação frágil a qualquer valor fora do arredondamento.

**Alternativas consideradas.**

- *Arredondar só no contexto.* Se o modelo recomputar ou citar o valor bruto
  que já estava no prompt anterior, a validação reprova. Frágil. Descartado.
- *Arredondar só o conjunto auditado.* Aproximaria demais: um número inventado
  a 4 casas de distância passaria. Descartado por afrouxar o guardrail.
- *Serializar KPI como string formatada pt-BR no contexto.* Melhora a
  legibilidade, mas muda o contrato de `ContextoRedacao.kpis` (hoje
  `dict[str, float]`) e quebraria consumidores. Descartado nesta change.

### D3 — Default do orquestrador para `gemini-2.5-flash`

**Decisão.** `llm_model_orchestrator: str = "gemini-2.5-flash"`, mantendo
`LLM_MODEL_ORCHESTRATOR` como override.

**Racional.** O `gemini-2.5-pro` responde 404 em `us-central1` no projeto
`pdia0024`. Sondei também `gemini-3-pro-preview`, `gemini-3.1-pro-preview`,
`gemini-3.5-flash`, `gemini-3.6-flash` e `gemini-3.8-flash`: todos 404. Só
`gemini-2.5-flash` e `gemini-2.5-flash-lite` respondem. Um default que não
funciona é pior que um default mais modesto: o modo `vertexai` promete
generativo e entrega determinístico.

**Nota sobre `models.list()`.** A listagem do SDK inclui o catálogo de modelos,
não o que o projeto tem liberado — `gemini-2.5-pro` aparece nela e ainda assim
responde 404. A verificação de disponibilidade tem de ser uma chamada real, não
uma consulta ao catálogo. É por isso que o `/health` continua checando ADC e
não "existe o modelo".

**Alternativas consideradas.**

- *Trocar para `gemini-2.5-flash-lite`.* Mais barato, mas a interpretação de
  intenção se beneficia do modelo maior. Descartado como default; segue
  disponível por configuração.
- *Detectar o modelo em runtime e escolher o primeiro que responder.*
  Não-determinístico, esconde erro de provisionamento e faz uma chamada extra
  por requisição. Descartado.

### D4 — Onde os testes de regressão moram

**Decisão.** Os quatro casos novos ficam em
`tests/unit/test_llm_validacao_numerica.py` (extrator puro) e o par
contexto↔auditado em `tests/unit/test_llm_contexto_redacao.py`; o default do
modelo em `tests/unit/test_config.py`.

**Racional.** O defeito só se manifesta na composição "contexto produz KPI
fracionário → redação repete → extrator valida". Testar só o extrator deixaria
a composição descoberta; testar só a composição deixaria o formato individual
descoberto. Por isso os dois níveis.

## Risks / Trade-offs

- **[Extrator frouxo aceita número inventado]** → Todo afrouxamento vem com
  teste de que valor fora do conjunto ainda reprova, inclusive ao lado de SKU.
  O conjunto auditado permanece fechado; só a forma de escrita é ampliada.
- **[Precisão de 4 casas é arbitrária]** → 4 casas cobrem conversão,
  rentabilidade e percentuais com folga de exibição, e a forma bruta continua
  aceita. Se um KPI legítimo precisar de mais casas, o valor bruto ainda passa.
- **[Default `flash` reduz qualidade da interpretação]** → O roteamento é uma
  classificação entre cinco intenções com fallback determinístico; o custo de
  errar é cair no caminho já testado. Aceito.
- **[O ambiente pode ganhar o tier Pro depois]** → A variável permanece; trocar
  é configuração, não código.
- **[Regressão silenciosa se o modelo mudar de nome]** → O smoke test do
  fechamento verifica nos logs que interpretação e redação **não** caíram no
  fallback. Sem essa verificação, o modo `vertexai` pode parecer saudável
  entregando texto determinístico.

## Migration Plan

1. Deploy do código com os novos defaults.
2. Ambientes que fixam `LLM_MODEL_ORCHESTRATOR=gemini-2.5-pro` em `.env`
   continuam com o valor antigo e seguem degradando — a correção é trocar a
   variável. O `.env.example` passa a documentar o valor que funciona.
3. Rollback: reverter o commit restaura o comportamento anterior sem migração
   de dados nem mudança de contrato de API.

## Open Questions

Nenhuma. A precisão de exibição (4 casas) e o modelo padrão (`gemini-2.5-flash`)
foram decididos aqui; ambos são configuráveis, então não bloqueiam a
implementação.