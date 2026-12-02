# Design

## Context

Ver `proposal.md` — Why. O que condiciona o desenho:

- **O formato `Nome (SKU)` já existe num lugar só.** `proativo._estrategia`
  monta `f"{nome} (SKU {identidade})"`; todo o resto do sistema escreve
  `SKU {codigo}` ou o código solto. Não há uma função de identidade de produto —
  cada sítio improvisa, e é por isso que o card e a ficha divergem.
- **O simulador tem uma regex de ênfase com defeito.**
  `formatar()` aplica `/\*([^*\n]+)\*/g`, que casa o `**` de abertura pelo
  primeiro asterisco e deixa o segundo no texto: `**Caneca**` vira
  `<strong>*Caneca</strong>`. Como o prompt passa a pedir `**negrito**`, a
  correção do cliente é pré-requisito da mudança de prompt, não consequência.
- **O Top 3 é uma tupla de `Recomendacao`, uma por SKU.** `consolidar_top3`
  corta em três por impacto. Agrupar é uma camada **de apresentação**: os
  mesmos três SKUs continuam sendo os três, mas três ações iguais viram uma
  linha com três produtos.
- **O motor só sabe apontar defeito.** `classificar_gargalo` devolve
  `NENHUM` para SKU saudável, e o diagnóstico com `NENHUM` recebe
  `impacto_mensal_estimado=0.0` e ação `NENHUMA` — nenhuma informação de
  oportunidade. A Curva B precisa de um caminho próprio, porque oportunidade
  não é gargalo e não pode herdar o formato de impacto.
- **A 014 fixou o vocabulário permitido:** percentual frente ao vencedor,
  variação percentual e participação na receita. O percentual de ajuste de
  preço é derivado do mesmo `delta_percentual` — nenhuma régua nova.
- **`POST /outreach` hoje não tem corpo.** A rota lê apenas headers. Adicionar
  ocasião significa acrescentar um corpo opcional sem quebrar quem não envia
  nada — e o simulador atual envia `fetch` sem corpo.
- **A categoria do produto já está no consolidado** (`categoria_do_produto`) e
  no nome (`Camiseta`, `Tênis`, `Bola`). O cruzamento sazonal não precisa de
  coluna nova.

## Goals / Non-Goals

**Goals**

- Uma função única de identidade de produto, usada por todo texto e pelo card.
- Ação agrupada por tipo, com impacto individual e combinado, preservando o
  limite de três SKUs.
- Percentual de ajuste de preço na orientação de competitividade.
- Alavanca de ascensão para Curva B, sem impacto em reais inventado.
- Abertura proativa com nome e cargo, e calendário comercial determinístico.

**Non-Goals**

- Ver `proposal.md` — Non-Goals.

## Decisions

### D1 — Identidade do produto é uma função, não uma convenção

**Decisão.** `apresentacao.identidade_produto(nome, sku)` devolve
`"Caneca Térmica Inox Palmeiras 1200ml (D41-0914-060-UN)"`. Quando o nome é
ausente ou vazio, devolve `"(D41-0914-060-UN)"` — nunca o código nu, nunca
`None`.

O código exibido é o **SKU filho** quando existe; o SKU pai é o fallback. A
identidade é a mesma em todos os sítios: ficha, catálogo, estratégia proativa,
`RecomendacaoCard`, linha de recomendação e contexto do modelo.

**Racional.** Três sítios escreviam o identificador de três formas diferentes;
um deles (`proativo`) já acertava o formato. Centralizar é o único jeito de o
card e o texto não divergirem de novo. `Nome (SKU)` é também a forma que o
seller reconhece no WhatsApp — e é a única em que a busca por nome e por
código funciona ao mesmo tempo.

**Nota.** O prefixo `SKU ` sai. `Caneca Térmica Inox Palmeiras 1200ml
(SKU D41-0914-060-UN)` gasta quatro caracteres a mais por produto em mensagem
limitada a 700, e o parêntese já diz que aquilo é um código.

### D2 — Ênfase é marcador de texto, e o simulador precisa entendê-lo

**Decisão.** A redação usa `**...**` em: percentual, valor em reais, ação
principal (o verbo do comando) e o nome do produto na abertura. O fallback
determinístico segue a mesma regra, para o mock e o real não divergirem.

O cliente do simulador troca `\*([^*\n]+)\*` por `\*\*([^*\n]+)\*\*`. A
substituição é feita **depois** do escape de HTML, sobre texto já seguro, e
continua recusando aninhamento (`[^*\n]`).

**Racional.** Marcar ênfase em texto que o seller recebe por WhatsApp só faz
sentido se o canal renderiza. O defeito atual é de uma linha, e sem corrigi-lo
o `**` apareceria literal na tela — pior que não usar negrito. O validador não
olha marcadores: `extrair_numeros` já ignora `*`, e a auditoria numérica não
muda.

**Risco aceito.** A ênfase pode ser usada para embrulhar texto longo e poluir a
mensagem. A mitigação é de prompt (limite explícito: no máximo uma ênfase por
linha), não de validador — regular isso em código engessaria a redação.

### D3 — Agrupamento é apresentação, e o corte de três continua sendo do domínio

**Decisão.** `domain/agrupamento.py` expõe
`agrupar_recomendacoes(recomendacoes) -> tuple[AcaoAgrupada, ...]`, onde
`AcaoAgrupada` carrega: tipo de ação, rótulo, itens (identidade + impacto
individual), impacto combinado e a severidade máxima do grupo.

O agrupamento roda **depois** de `consolidar_top3`: recebe até três SKUs e
devolve de uma a três ações. `consolidar_top3` não muda.

A chave de agrupamento é o **tipo de ação** (`TipoRecomendacao`), não o gargalo.
Dois SKUs com `AJUSTE_FRETE_PRAZO` vão juntos ainda que um seja
`logistica_prazo_frete` e o outro `atrito_checkout` rebaixado — a ação que o
seller executa é a mesma.

**Racional.** O limite de três é guardrail de negócio (spec `guardrails`) e não
pode virar quatro porque a apresentação agrupou. Ao mesmo tempo, gastar as três
vagas com a mesma frase é desperdício de atenção: o seller decide melhor com
"ajuste frete e prazo em **A (SKU-1)** e **B (SKU-2)** — juntos custam **R$
X/mês**" do que com dois comandos idênticos.

**Impacto combinado.** Soma dos impactos individuais medidos. Se algum item do
grupo não tem impacto medido, o combinado é ausente — somar `None` como zero
seria repetir o defeito da 014 numa camada nova.

**Determinismo.** Grupos ordenados por impacto combinado decrescente (ausente
por último), depois pelo tipo em ordem lexicográfica; itens dentro do grupo por
impacto decrescente e identidade. Estável entre execuções.

### D4 — Percentual de ajuste é derivado do delta já auditado

**Decisão.** Para gargalo de preço, a orientação passa a incluir o percentual
necessário para igualar o vencedor, calculado como
`delta_percentual(preco_por, winner_avg_price)` — o mesmo valor que o
diagnóstico já expõe em `delta_percentual_preco`. Nenhum cálculo novo:

- delta `+0.075` → "reduza o preço em **7,5%** para igualar a oferta vencedora";
- delta `0.0` → "seu preço já está alinhado com o vencedor" (não "reduza 0,0%");
- delta ausente → a frase de percentual não é emitida.

**Restrição preservada.** A frase descreve o **tamanho do ajuste**, não autoriza
o corte. Quando a simulação não aprova o preço-piso, o texto não emite o
percentual de redução e mantém a orientação de disponibilidade/prazo — o
guardrail continua sendo quem decide. O percentual entra no conjunto auditado
pela via que já existe (o plano e `_valores_auditados` absorvem o número
formatado).

**Racional.** "Você está 8,5% acima do vencedor" descreve; "reduza 8,5% para
igualar" decide. É a diferença entre o copiloto que relata e o que orienta — e
o número é exatamente o mesmo, então não há risco de fronteira numérica nova.

### D5 — Ascensão de Curva B é alavanca, com sinais medidos e sem impacto em reais

**Decisão.** `domain/ascensao.py` expõe
`avaliar_ascensao(consolidado, *, participacao_receita, variacao_navegacao)
-> OportunidadeAscensao | None`.

Um SKU de **Curva B** é candidato quando **não tem gargalo** e atende ao menos
dois dos três sinais:

| Sinal | Regra | Medição |
| --- | --- | --- |
| Demanda em alta | variação de sessões da janela > `ASCENSAO_CRESCIMENTO_MINIMO` (10%) | percentual, metades da janela |
| Peso na receita | participação na receita ≥ `ASCENSAO_PARTICIPACAO_MINIMA` (5%) | fração da receita da janela |
| Gap de preço pequeno | `0 < delta_percentual_preco ≤ ASCENSAO_GAP_MAXIMO` (5%) | delta frente ao vencedor |

O objeto devolvido carrega os sinais **medidos** (quais, com que valor) e uma
frase de alavanca. **Não** carrega impacto em reais: não existe fórmula
declarada para "quanto se ganha subindo de curva", e inventar uma seria pior
que não ter número — o mesmo raciocínio que a 014 aplicou a impacto `R$ 0,00`.

A alavanca é apresentada como **oportunidade**, em seção própria, e nunca ocupa
vaga do Top 3 de gargalos: ela não é correção, é crescimento.

**Racional.** O catálogo é majoritariamente B e C; um copiloto que só fala de
defeito perde a maior parte do valor. Mas "potencial de ascensão" é justamente
o tipo de grandeza em que um LLM inventa número — por isso ela nasce no domínio,
com sinal explícito e sem estimativa monetária.

**Por que dois de três sinais.** Exigir os três deixaria a alavanca quase
invisível; exigir um transformaria qualquer SKU B saudável em "oportunidade".
Dois sinais exigem convergência: crescimento **e** peso, ou peso **e** gap
pequeno, ou crescimento **e** gap pequeno.

### D6 — Calendário comercial é tabela local e a ocasião é explícita ou inferida

**Decisão.** `domain/calendario_comercial.py` define:

- `OcasaoComercial` (StrEnum): `rotina_semanal`, `data_dupla`, `dia_das_maes`,
  `dia_dos_pais`, `black_friday`, `natal`, `dia_do_consumidor`;
- `ocasiao_para_data(data) -> OcasaoComercial | None`: dia útil de segunda-feira
  devolve `rotina_semanal`; datas fixas (Dia das Mães = 2º domingo de maio, Dia
  dos Pais = 2º domingo de agosto, Dia do Consumidor = 15/03, Natal = 25/12) e a
  janela da Black Friday (última sexta de novembro ± 7 dias) devolvem a ocasião
  correspondente; data dupla (11/11) devolve `data_dupla`;
- `produtos_sazonais(consolidados, ocasiao) -> tuple[ProdutoSazonal, ...]`:
  cruza `categoria_do_produto` e `nome_produto` com as palavras-chave da ocasião
  e devolve os SKUs com aderência, ordenados por receita.

**Precedência.** Quando mais de uma regra casa (Black Friday cai numa
segunda-feira), a ocasião **promocional** vence a rotina semanal: o pico de
demanda é mais específico e mais acionável que a cadência.

**Ocasião explícita vence a inferência.** Se o corpo traz `ocasiao`, ela é
usada como está — inclusive para desligar a sazonalidade numa data que casaria
(`ocasiao: null` explícito não existe no contrato; para não sazonal, o cliente
envia a ocasião de rotina). Valor inválido é rejeitado com 422 pelo schema
Pydantic, e não silenciosamente ignorado.

**Racional.** Inferir pela data é o que faz o disparo de segunda-feira funcionar
sem configuração; aceitar a ocasião explícita é o que permite o operador do
simulador testar Black Friday em junho. As duas coisas convivem com precedência
clara.

**Tabela local, sem serviço.** Um calendário externo traria dependência de rede,
latência e imprevisibilidade para um dado que muda uma vez por ano.

### D7 — A apresentação da Nath é conteúdo fixo, não decisão do modelo

**Decisão.** A abertura proativa ganha um preâmbulo determinístico com nome e
cargo, e a instrução do modelo recebe o mesmo texto como restrição:

```
Oi, {nome_fantasia}! Aqui é a **Nath**, sua **Gerente de Contas** na **Netshoes**.
```

O preâmbulo é montado em código (`proativo.apresentacao_nath(nome)`) e prefixado
ao texto final — redação do modelo ou fallback. O gancho de escolha continua
obrigatório e verificado.

**Racional.** A persona já era "Nath" no prompt desde a 013, mas a primeira
mensagem real do `POST /outreach` não a apresentava. Deixar a apresentação
inteira a cargo do modelo significa que ela some quando a redação reprova e cai
no fallback — e é justamente a primeira impressão. Fixar em código garante que
toda abertura se apresente; o modelo continua livre para o corpo.

**Limite de caracteres.** `LIMITE_CARACTERES_PROATIVO` passa a ser verificado
sobre o texto **sem** o preâmbulo fixo, e o limite total sobe para 800
(700 de corpo + preâmbulo). Assim a apresentação nunca é a razão de um gargalo
ser cortado.

## Riscos e mitigações

| Risco | Mitigação |
| --- | --- |
| Ênfase polui a mensagem | Prompt limita a uma ênfase por linha; auditoria numérica é indiferente a `*` |
| Agrupamento esconde um SKU de alto impacto | O impacto individual de cada item é sempre exibido; o combinado não substitui |
| Alavanca de Curva B vira promessa de receita | Sem impacto em reais; a frase nomeia o sinal, não o ganho |
| Sazonalidade errar a data | Tabela local testada por data; ocasião explícita sempre vence |
| Corpo novo quebrar o simulador atual | Corpo é opcional; ausência preserva o comportamento da 013 |
| Preâmbulo fixo estourar o limite | Limite conta só o corpo; preâmbulo tem tamanho constante e é testado |