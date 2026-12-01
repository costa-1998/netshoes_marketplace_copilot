# Proposal: Simulador Visual de WhatsApp

## Why

O copiloto já responde por `POST /chat` com texto, especialista e o card PNG em
`card_png_base64` — mas só é observável por `curl` ou pelo `/docs`. Testar uma
conversa multi-turno hoje significa montar à mão os headers `X-Seller-Id` e
`X-Sessao`, decodificar base64 num arquivo e abrir a imagem: nada disso mostra
se o turno seguinte reaproveitou a sessão, nem se o card chegou junto da
resposta.

Isso encarece duas coisas que são o próprio produto:

- **Demonstração.** O valor do copiloto é a conversa com card visual. Enquanto
  ela só existir como JSON, cada demo depende de quem sabe decodificar base64.
- **Verificação de integração.** O contrato de sessão (`X-Sessao` ecoado e
  reenviado no turno seguinte) e a renderização do card só são exercitados de
  ponta a ponta por um cliente que faça o segundo turno. Nenhum teste de
  unidade substitui ver a segunda mensagem ser aceita na mesma sessão.

> **Escopo real da sessão.** Hoje o servidor usa a sessão para resolver o
> *dono* (`id_seller`); o grafo **não** consome o histórico dos turnos
> anteriores — cada mensagem é processada isoladamente. O simulador reenvia
> `X-Sessao` e exibe a conversa inteira no cliente, mas não promete memória
> conversacional no servidor. Fazer o agente usar o histórico é trabalho de
> outra change.

## What Changes

1. **Página estática autocontida** `src/kam_agent/templates/whatsapp_simulator.html`
   — HTML5 + CSS + Vanilla JS, sem CDN nem passo de build. Servida pela própria
   API, ela é o cliente que fecha o ciclo: escolhe o seller, mantém o
   `sessao_id` entre turnos, mostra "digitando..." enquanto o `/chat` responde,
   renderiza o PNG do card e permite abri-lo em tamanho cheio.
2. **Rota `GET /simulador`** em `src/kam_agent/api/app.py`, com `GET /`
   redirecionando para ela. As rotas existentes (`/health`, `/chat`, `/docs`)
   permanecem intactas.
3. **Template no wheel por declaração.** O `pyproject.toml` já declara
   `src/kam_agent/templates/*.html` em `artifacts`; o novo arquivo herda a
   garantia, e um teste passa a cobri-lo explicitamente.
4. **Testes.** `GET /simulador` responde 200 `text/html` com os elementos
   principais, e o wheel contém o novo template.

## Capabilities

### New Capabilities

- `whatsapp-simulator`: a interface web de demonstração — configuração de
  seller, conversa multi-turno com reenvio da sessão, exibição do card visual e
  reinício de conversa.

### Modified Capabilities

- `chat-api`: passa a servir a página do simulador e a redirecionar a raiz para
  ela, sem alterar o contrato de `/chat` nem de `/health`.

## Impact

- **Arquivos novos:** `src/kam_agent/templates/whatsapp_simulator.html`,
  `tests/unit/test_whatsapp_simulator.py`, e os artefatos OpenSpec desta change.
- **Arquivos alterados:** `src/kam_agent/api/app.py` (rota e redirecionamento),
  `pyproject.toml` (só se a declaração de `artifacts` precisar de ajuste),
  `tests/unit/test_packaging.py` (novo caso para o template do simulador).
- **Sem mudança de contrato HTTP:** `/chat` e `/health` seguem idênticos; a
  rota nova é aditiva.
- **Sem dependência nova:** nada de CDN, Node, bundler ou biblioteca de front.
- **Sem mudança de dados:** nenhum adaptador ou consulta é tocado.

## Non-Goals

- Substituir o WhatsApp real ou implementar o webhook do canal. O simulador é
  uma página de demonstração, não um gateway.
- Autenticação de seller. O `X-Seller-Id` é escolhido livremente na tela, como
  já acontece na API — a change não introduz nem resolve autorização.
- Persistência da conversa no navegador entre recarregamentos. A sessão vive no
  servidor; recarregar a página começa uma conversa nova.
- Streaming token a token. O indicador de "digitando..." cobre a espera; o
  `/chat` continua uma chamada única.
- Responsividade fina ou acessibilidade completa de produto. O alvo é uma
  tela de demonstração legível em desktop e celular.