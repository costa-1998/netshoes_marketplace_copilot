# Design — 017 BigQuery V1 + tom da Nath

## Contexto verificado

Inspeção direta em `pdia0024.netshoes_marketplace_copiloto` (2026-12-02):

| Item | `seller_master` / `seller_sku_sales` | `_V1` |
|---|---|---|
| Sellers | 5 | 4.060 |
| Linhas de performance | 1.050 | 107.159 |
| Datas | 14 (2026-11-14..27) | 1 (2026-11-30) |
| Colunas de prazo | `prazo_medio_envio` | `prazo_medio_de_envio` |
| Colunas de conversão | `taxa_conversao` | `taxa_de_conversao` |
| Tipos de contagem | `FLOAT` | `INTEGER` |
| `nome_fantasia` | ausente | presente, 100% preenchido |
| Percentuais | fração (0,16–0,35) | pontos (0–126) |
| `buybox_win_rate` | fração (0,05–0,90) | pontos (0–100) |

A escala de `percentual_de_comissao` foi confirmada por identidade algébrica,
não por suposição: `valor_de_comissao / receita_captada × 100` reproduz a coluna
em todas as linhas conferidas (ex.: `85,54 / 539,70 × 100 = 15,85`, coluna
`23,77`). O mesmo padrão vale para `rentabilidade` (`margem / receita_faturada`)
e `taxa_de_conversao` (`compras_faturadas / cliques`).

## D1 — Nomes das tabelas e vocabulário de colunas

Os defaults passam a ser `seller_master_V1` e `seller_sku_sales_V1`. O
mapeamento ganha **entradas adicionais** para as duas colunas renomeadas, em vez
de substituir as existentes:

```
prazo_medio_de_envio  → campo prazo_medio_envio
taxa_de_conversao     → campo taxa_conversao
```

Manter as duas grafias custa duas linhas de tabela e compra duas coisas: a
fixture continua servindo o vocabulário antigo, e uma eventual tabela
intermediária com a grafia velha não vira campo ausente em silêncio. O
`EntradaMapeamento.coluna` é o nome na origem; o campo do domínio não muda.

Consequência a registrar: `campos_sem_origem("bigquery")` passa a ser vazio para
esses dois campos, e o teste que compara colunas de `bigquery` com `fixture`
deixa de valer como igualdade — vira continência (a fixture é subconjunto).

## D2 — Unidade normalizada na leitura, declarada por coluna

O domínio trabalha com percentual em fração (`0.2377` = 23,77%): é o que
`PISO_RENTABILIDADE = 0.05`, `BUYBOX_WIN_RATE_MINIMO = 0.50`,
`TAXA_CANCELAMENTO_LIMITE = 0.15` e `delta_percentual` esperam. A V1 entrega
pontos.

**Decisão:** a conversão acontece na leitura, no mesmo funil em que a regra de
`0`/`NULL` da 014 já vive — `converter_registro`. `EntradaMapeamento` ganha
`escala: float = 1.0`; as entradas da origem `bigquery` das colunas
percentuais recebem `escala=0.01`.

Alternativas descartadas:

- **Heurística de valor** ("se > 1, divide por 100"): um percentual legítimo de
  100% (fração `1.0`) é indistinguível de 1% em pontos. Adivinhação silenciosa
  é exatamente o que a 014 proíbe para `0`/`NULL`.
- **Discriminar pela grafia da coluna** (`taxa_de_conversao` presente ⇒ pontos):
  funciona, mas acopla a escala ao nome de uma coluna, e quebra se a V2 mantiver
  a grafia e mudar a escala.
- **Normalizar no motor de diagnóstico**: espalharia a conversão por todas as
  fórmulas e deixaria o modelo de domínio com duas unidades possíveis.

A lista de colunas percentuais vira uma constante única em `schema_mapping`,
usada tanto por `converter_registro` quanto por `_master` do adapter — as três
colunas percentuais do cadastro (`rentabilidade`, `taxa_conversao`,
`percentual_de_comissao`) passam pela mesma regra.

**Por que isso é parte da change e não um ajuste posterior:** com a comissão em
pontos, `custo_unitario_implicito` fica negativo, `calcular_preco_piso` devolve
`0.0` e o guardrail de rentabilidade aprova qualquer redução. Medido no seller
`7863`: 21 SKUs elegíveis, 21 aprovados, 20 com rentabilidade projetada acima
de 100%. O mesmo erro faz `buybox_win_rate < 0.50` ler "714% de vitória" e
desligar o gargalo logístico. Migrar sem normalizar é publicar o motor com dois
guardrails desativados.

## D3 — Nome de exibição: marca, nunca razão social nem documento

`nome_fantasia` existe na V1, mas o conteúdo não é nome de loja:

- 2.435 de 4.060 contêm sufixo societário (`LTDA`, `EIRELI`, `ME`, `EPP`, `S/A`);
- 408 contêm sequência numérica de 8+ dígitos (CPF, e 2 CNPJ);
- 113 são idênticos a `nome_seller`;
- apenas ~632 parecem nome de marca.

**Regra de aceitação**, aplicada sobre o valor normalizado:

1. rejeitar se contiver sequência de 8 ou mais dígitos (CPF/CNPJ);
2. rejeitar se contiver marcador societário: `LTDA`, `EIRELI`, `ME`, `EPP`,
   `S/A`, `S.A.`, `LIMITADA`, `COMERCIO`, `COMÉRCIO`, `INDUSTRIA`, `INDÚSTRIA`,
   `COMERCIAL`, `DISTRIBUIDORA`;
3. rejeitar se for vazio.

Aceito o valor, ele é exibido em Title Case amigável quando vier todo em caixa
alta: `ATIVA ESPORTES` → `Ativa Esportes`. Tokens de até 2 letras e tokens com
dígito são preservados como sigla (`JK SHOES` → `JK Shoes`, `10K SPORTS` →
`10K Sports`), porque rebaixá-los destrói a marca.

Rejeitado o valor, a exibição cai para `nome_seller`, com o mesmo tratamento de
caixa. **O guardrail de documento vale para o resultado final**, não só para o
nome fantasia: existe 1 seller cujo `nome_seller` é `53444522 GABRIEL ORTIZ
TOLLER`. Se ambos os candidatos forem rejeitados, a exibição usa o tratamento
neutro — nunca o identificador, nunca um documento.

O filtro é aplicado em `nome_exibicao`, que já é o ponto único de decisão da
013. Nada acima dele precisa saber da regra.

**Custo aceito:** a heurística não distingue nome de pessoa de nome de marca
(`JESSICA DE ALMEIDA MORAIS` passa). Distinguir exigiria base de pessoas
físicas, e o erro residual é um nome próprio — constrangedor, não vazamento. O
vazamento de documento, que é o que importa, é bloqueado por construção.

## D4 — Presets do simulador

Os presets passam a ser sellers com volume na V1, escolhidos por riqueza de
gargalos medida (diagnósticos com impacto calculado):

| Seller | Nome | SKUs | Diagnósticos com impacto |
|---|---|---|---|
| `10024` | Mary Jane | 3 | 2 |
| `7863` | Ativa Esportes | 1.960 | 703 |
| `1202` | First Down | 1.518 | 843 |
| `14272` | Supergui Esportes | 1.385 | 820 |
| `17036` | Sportlins | 1.470 | 597 |

`10024` é mantido apesar dos 3 SKUs porque é o seller canônico da documentação
e dos testes de integração; trocá-lo obrigaria a mexer em README e em testes
sem ganho para a demo. Os outros quatro cobrem a demonstração rica. `11562` e
`14861` saem: não têm nenhuma linha na V1.

O `data-nome` de cada preset continua sendo o nome de exibição, para o cabeçalho
do aparelho não depender de chamada nova.

## D5 — Diretrizes de tom como documento, não como prompt

`docs/TOM_NATH_NETSHOES.md` é a referência única: relacionamento, gramática,
tabela usar/evitar, emojis e os limites que o tom não pode furar (rigor
numérico, sigilo de métrica, silêncio sobre 1P). Os dois prompts passam a
apontar para as mesmas regras, e o documento é a fonte — quem edita prompt lê o
guia, não o contrário.

## D6 — Verificação de tom na auditoria

`validar_tom_da_redacao(texto)` devolve os termos proibidos encontrados. Roda
nos dois caminhos de redação (`adk_pipeline` e `adk_outreach`), depois do
vazamento e antes dos números, e reprova a redação — o fallback determinístico
assume.

**Correspondência sensível a caixa, só em minúsculas.** É a decisão que evita o
falso positivo real: `Pq` e `VC` aparecem em nomes de produto auditados
(`Camiseta Guess Triangulo Pq Preto`, `Boné Rip Curl Wave Icon VC SB Cap Navy`).
Quem digita informalmente escreve `pq`, `vc`. Casar só a forma minúscula
preserva o nome do produto e ainda pega a abreviação.

Lista bloqueada: `infelizmente`, `poxa`, `sr.`, `sra.`, `senhor`, `senhora`,
`vc`, `pq`, `mto`, `qto`, `bjo`, `vou estar`, `basta`, `pessoal`, `em breve`,
`novamente`, `sugestão`, `conta comigo`, `se liga`, `beijão`, `abraço`.

`verificar` e `checar` ficam **fora** da lista bloqueada, embora o guia os
desaconselhe: são verbos correntes em português e a reprovação automática
derrubaria redação legítima com frequência. O guia orienta; o validador só barra
o que é inequivocamente ruim.

## D7 — Teste de integração re-escopado

`test_bigquery_equivalencia.py` compara fixture e BigQuery **da mesma base**. As
duas tabelas deixam de compartilhar base: a V1 tem outra população e outra data.
Manter o teste comparando-as produziria falha permanente ou, pior, seria
afrouxado até não provar nada.

O teste vira **smoke de dado real da V1**, afirmando as invariantes que a
migração precisa garantir:

- percentuais chegam ao domínio em fração (todo valor em `[0, 1]`);
- nenhum diagnóstico tem impacto negativo (sinal de unidade invertida);
- o guardrail de rentabilidade reprova pelo menos uma simulação (prova que não
  está desligado);
- o Top 3 é produzido e não menciona métrica interna.

A equivalência entre duas implementações da mesma porta continua coberta por
teste unitário com cliente falso — que é onde ela é verificável de forma
determinística.

## Riscos

| Risco | Mitigação |
|---|---|
| Normalização de unidade aplicada duas vezes | `escala` é propriedade da entrada de mapeamento; só a origem `bigquery` a carrega, e há teste que lê o valor convertido |
| Coluna nova da V2 mantém grafia e muda escala | A escala é declarada por coluna, não inferida; a mudança exige editar a tabela, o que é visível em revisão |
| Filtro de nome rejeitar marca legítima | Fallback é o nome do seller, que também é nome de marca; o pior caso é um nome menos específico |
| Nome de pessoa física passar no filtro | Aceito e documentado: o objetivo é impedir documento, não identificar pessoa |
| Janela de 14 dias e snapshot único da V1 | A V1 tem só 2026-11-30; a demo funciona enquanto a data estiver na janela. Fora dela, a resposta é "sem dados no período", não erro |
| Validador de tom derrubar redação boa | Lista restrita ao inequívoco; `verificar`/`checar` fora; correspondência minúscula evita colisão com nome de produto |
| Presets fixos no HTML desatualizam | `10024` e os quatro ricos são estáveis na V1; o campo livre cobre qualquer outro seller |