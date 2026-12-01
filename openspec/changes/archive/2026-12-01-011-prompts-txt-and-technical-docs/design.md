# Design

## Context

Ver `proposal.md` — Why. O que condiciona o desenho:

- `_INSTRUCAO_INTERPRETAR` e `_INSTRUCAO_REDIGIR` são constantes de módulo em
  `adapters/vertex_ai_adapter.py`, usadas apenas em `interpretar` e `redigir`.
- Ambas usam `str.format` com placeholders: a de interpretação recebe
  `{intencoes}` e `{mensagem}`; a de redação recebe `{intencao}`, `{pergunta}`
  e `{contexto}`. O texto contém chaves literais? Não — mas contém `R$` e
  símbolos que não afetam `format`. O ponto de atenção é que o conteúdo inclui
  chaves de formatação legítimas, então o arquivo **precisa** manter
  exatamente os mesmos `{...}`.
- `pyproject.toml` já declara `artifacts = ["src/kam_agent/templates/*.html"]`
  e há teste provando que a declaração vence a exclusão por VCS.
- `.gitignore` não ignora `*.txt` hoje, mas o teste de empacotamento precisa
  reproduzir o cenário de exclusão para que a garantia seja real, não acidental.

## Goals / Non-Goals

**Goals**

- Prompts legíveis e editáveis sem tocar em Python.
- Garantia verificável de que os `.txt` viajam no pacote.
- Documentação técnica fiel ao código atual.

**Non-Goals**

- Ver proposal — Non-Goals.

## Decisions

### D1 — `importlib.resources`, não caminho relativo ao arquivo

**Decisão.** O loader usa `importlib.resources.files("kam_agent.prompts")` e
lê o recurso por nome.

**Racional.** Funciona igual no checkout, em instalação editável e dentro de um
wheel — inclusive em zipimport. Um `Path(__file__).parent / "x.txt"` funciona
no checkout e quebra em empacotamentos que não preservam o sistema de arquivos.

### D2 — Falha explícita em recurso ausente ou vazio

**Decisão.** `carregar(nome)` levanta `PromptIndisponivel` quando o recurso não
existe ou quando o conteúdo, após `strip()`, é vazio.

**Racional.** Um prompt vazio não falha na hora — ele faz o modelo responder
qualquer coisa, e o defeito aparece como "resposta ruim" longe da causa. Falhar
na carga nomeia o problema no lugar onde ele nasceu. É o mesmo princípio da
pré-checagem do `deploy.sh`.

### D3 — Texto preservado, com cabeçalhos de seção; placeholders validados

**Decisão.** Os arquivos recebem o texto atual sem reescrita de conteúdo. A
única adição são cabeçalhos de seção (`=====` + título) na instrução
consultiva, pedidos para legibilidade. O loader valida que os placeholders
esperados existem em cada arquivo, para que remover um `{contexto}` numa edição
futura falhe na carga, não na primeira chamada ao modelo.

**Racional.** O objetivo da change é extrair, não melhorar o conteúdo. Os
cabeçalhos não alteram instrução alguma: são texto neutro entre blocos, e o
modelo os lê como parte da formatação. A validação de placeholder protege a
extração de erros de cópia silenciosos, que é o risco real de mover texto entre
formatos.

**Ponto de atenção.** `str.format` com chaves não escapadas lançaria
`KeyError`. A validação de placeholders é feita por conjunto esperado, não por
`format` cego, para a mensagem de erro apontar o arquivo e o placeholder.

### D4 — `artifacts` cobre templates e prompts na mesma declaração

**Decisão.** `artifacts = ["src/kam_agent/templates/*.html", "src/kam_agent/prompts/*.txt"]`.

**Racional.** Mesma garantia, mesmo mecanismo, um lugar para auditar. O teste
de empacotamento reproduz a exclusão por VCS com `*.txt`, provando que a
declaração é o que sustenta a presença.

### D5 — Documentação em um único documento, com seções numeradas

**Decisão.** `docs/ARQUITETURA_TECNICA.md`, com as sete seções pedidas, cada
uma citando nomes reais de classe, arquivo e variável.

**Racional.** Um documento único é navegável e versionável; seções numeradas
permitem link âncora. A exigência de nomes reais evita o modo de falha mais
comum de documentação técnica: descrever a arquitetura que se gostaria de ter.

## Risks / Trade-offs

- **Duplicação de texto entre código e arquivo durante a migração.** Mitigado
  por teste que compara o conteúdo carregado com o esperado (placeholders e
  trechos-chave), não por leitura manual.
- **Documento fica desatualizado.** Mitigado em parte por citar arquivo e
  símbolo; desatualização é risco aceito e explícito.
- **`importlib.resources` e editable install.** Coberto por teste que carrega
  os dois prompts a partir do pacote instalado no venv.

## Migration Plan

Sem migração de dados. Deploy é o `deploy/deploy.sh` de sempre; a imagem passa
a conter os `.txt`.

## Open Questions

Nenhuma.