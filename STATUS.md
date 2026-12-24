# Estado verificável

## Entrega inicial

- Repositório público `YakuzaTKF/kb-creator-analytics` e armazém privado `YakuzaTKF/kb-creator-data` criados.
- Implementados contratos pseudônimos, replay idempotente, revisão de fechamentos, métricas por criador, comparação de janelas e recuperação lexical local.
- Implementados adaptadores de leitura Search Console, GA4 e YouTube público, além de importação de lotes/exportação de backend no contrato financeiro.
- 31 testes offline cobrem moeda, revisão, privacidade, cobertura, integridade, feedback e evolução sem aprendizado duplicado. Isso não comprova coleta de APIs reais.
- Workflows publicados para CI, coleta a cada 30 minutos e monitor a cada duas horas, com saída pública limitada e escrita privada. Workflow de coleta confirmado como ativo.
- Código publicado no commit `ec699dba3c0602fb516d7f320ecf7e6b92ab47d9`; [CI de push aprovado](https://github.com/YakuzaTKF/kb-creator-analytics/actions/runs/51509747816). O armazém foi inicializado no commit `29387a34d1cca591684f99d78cb61975b0947f9a`, sem dados de produção.
- Fluxo de evolução documentado em [continuous-improvement.md](docs/continuous-improvement.md), aproveitando padrões conferidos do Code Radar Lab.

## Dependências de ativação

- Acesso da conexão GitHub liberado para os dois repositórios novos, preservando a lista anterior.
- `VAULT_REPOSITORY` e `VAULT_TOKEN` configurados e validados por execução. Credencial limitada a Contents read/write em `kb-creator-data`, com expiração em 23/01/2027; renovar antes do vencimento para manter a gravação automática.
- As propriedades Search Console/GA4, os canais sociais e as redes publicitárias ainda precisam ser identificados e conectados com credenciais próprias.
- O backend do portal/comercial precisa produzir o contrato de eventos/exportação. Este repositório não altera os frontends ou dispara anúncios para testar.
- [Primeira coleta manual](https://github.com/YakuzaTKF/kb-creator-analytics/actions/runs/51510507180) aprovada em 24/12/2026: gravação privada verificada, relatórios e heartbeat salvos com estado `awaiting_sources` / `no_external_sources`.
- [Primeiro monitor manual](https://github.com/YakuzaTKF/kb-creator-analytics/actions/runs/51510620681) aprovado: heartbeat privado acessível e recente.
- Disparo com evento `schedule` ainda não observado nesta validação. Agenda habilitada e execução manual aprovada não comprovam funcionamento ininterrupto.

Sem fonte configurada, o estado do negócio permanece `awaiting_sources`. Sem armazenamento configurado, a coleta falha explicitamente. Não declarar operação de métricas reais em produção a partir dos testes sintéticos.

## Reforços integrados e identidade preparada

O [PR #2](https://github.com/YakuzaTKF/kb-creator-analytics/pull/2) foi integrado: checkpoints por fonte, cache verificável, backoff/Retry-After, BM25/RRF sobre evidências, citações e avaliação local. 49 regressões offline passaram e o [CI do commit integrado](https://github.com/YakuzaTKF/kb-creator-analytics/actions/runs/51513267090) foi aprovado. Oito casos sintéticos de recuperação tiveram zero falso aceite nas três perguntas negativas, sem comprovar eficácia geral.

A [coleta da versão integrada](https://github.com/YakuzaTKF/kb-creator-analytics/actions/runs/51513368328) foi aprovada e gravou checkpoints e cartões verificados no armazém privado. Usou o acesso por PAT existente: a etapa OIDC foi explicitamente ignorada por ainda não estar configurada. As fontes reais continuam desabilitadas; a execução comprova persistência e compatibilidade, não leitura comercial.

A troca real de identidade ainda depende da confirmação para transferir somente os dois novos repositórios à organização e configurar a aplicação privada. O código preparado não remove sozinho a expiração do PAT atual. O inventário de metadados de credenciais foi salvo exclusivamente no armazém privado; acessos de outros produtos não foram alterados.
