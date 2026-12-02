# Spec Delta

## MODIFIED Requirements

### Requirement: Configuração do seller

A página SHALL permitir escolher o seller cujo contexto a conversa usa,
oferecendo atalhos para os sellers presentes na base de dados e um campo de
entrada livre. A escolha SHALL ser enviada como identificador de seller em toda
mensagem.

Os atalhos SHALL apontar para sellers que tenham dados de performance na base
usada pela demonstração, de modo que a conversa aberta por um atalho produza
diagnóstico em vez de ausência de dado.

Quando o seller escolhido tiver nome de loja conhecido, esse nome SHALL ser
exibido no cabeçalho do aparelho, junto do identificador usado na chamada.

#### Scenario: Seller escolhido por atalho

- **WHEN** o operador seleciona um dos sellers oferecidos
- **THEN** o identificador daquele seller passa a ser usado na conversa
- **AND** a seleção é visível na página

#### Scenario: Atalho aponta para seller com dados

- **WHEN** o operador seleciona um dos sellers oferecidos
- **THEN** aquele seller tem registros de performance na base da demonstração
- **AND** a conversa produz diagnóstico no período

#### Scenario: Seller digitado manualmente

- **WHEN** o operador informa um identificador de seller fora dos atalhos
- **THEN** esse identificador passa a ser usado na conversa