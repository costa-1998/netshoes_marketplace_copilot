# Spec Delta

## ADDED Requirements

### Requirement: Conversa do simulador usa a memória do servidor

A página do simulador SHALL refletir a conversa com memória mantida pelo
servidor: ao reenviar a sessão, o turno seguinte SHALL poder se referir ao
turno anterior sem que a página reenvie o histórico como se fosse contexto
auditado.

A página SHALL exibir o card apenas quando a resposta o incluir; respostas de
consulta pontual de SKU ou saudação, que não trazem card, SHALL ser exibidas
apenas como texto.

#### Scenario: Pergunta de acompanhamento

- **WHEN** o operador pergunta o nome de um SKU e, no turno seguinte, pergunta "e o estoque dele?"
- **THEN** a página envia a segunda mensagem na mesma sessão
- **AND** a resposta trata o SKU do turno anterior

#### Scenario: Resposta sem card

- **WHEN** a resposta não inclui card
- **THEN** a página exibe apenas o texto
- **AND** nenhuma imagem quebrada é mostrada