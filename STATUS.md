# Estado verificável

## Entrega inicial

- Repositório público `YakuzaTKF/kb-creator-analytics` e armazém privado `YakuzaTKF/kb-creator-data` criados.
- Implementados contratos pseudônimos, replay idempotente, revisão de fechamentos, métricas por criador, comparação de janelas e recuperação lexical local.
- Implementados adaptadores de leitura Search Console, GA4 e YouTube público, além de importação de lotes/exportação de backend no contrato financeiro.
- 31 testes offline cobrem moeda, revisão, privacidade, cobertura, integridade, feedback e evolução sem aprendizado duplicado. Isso não comprova coleta de APIs reais.
- Workflows preparados para CI, coleta a cada 30 minutos e monitor a cada duas horas, com saída pública limitada e escrita privada.

## Dependências de ativação

- Acesso da conexão GitHub liberado para os dois repositórios novos, preservando a lista anterior.
- O job público precisa de uma credencial limitada ao armazém privado (`VAULT_TOKEN`) e do destino (`VAULT_REPOSITORY`).
- As propriedades Search Console/GA4, os canais sociais e as redes publicitárias ainda precisam ser identificados e conectados com credenciais próprias.
- O backend do portal/comercial precisa produzir o contrato de eventos/exportação. Este repositório não altera os frontends ou dispara anúncios para testar.
- Primeira coleta privada, monitor e disparo `schedule` ainda precisam de confirmação no GitHub após ativação.

Sem fonte configurada, o estado do negócio permanece `awaiting_sources`. Sem armazenamento configurado, a coleta falha explicitamente. Não declarar operação de métricas reais em produção a partir dos testes sintéticos.
