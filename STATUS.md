# Estado verificável

## Operação atual — 24/12/2026

- [kb-media-tech/kb-creator-analytics](https://github.com/kb-media-tech/kb-creator-analytics): código e execução públicos.
- `kb-media-tech/kb-creator-data`: configuração, eventos, métricas, evidências e relatórios privados.
- Os dois repositórios foram transferidos com autorização, mantendo os IDs, nomes, históricos e visibilidades. A conexão de manutenção recebeu os mesmos dois repositórios na organização.
- GitHub App privado instalado somente no armazém: Contents write e Metadata read; monitor solicita Contents read. Sem client secret e sem chave privada.
- Federação OIDC limitada aos arquivos `collect.yml` e `monitor.yml`, branch `main`, eventos `schedule` e `workflow_dispatch`.
- Versão `fe925c6a73249555a51dd679b696dd1c37fff28d`: workflows exclusivamente OIDC, sem referência a `secrets.VAULT_TOKEN` ou fallback para PAT. O secret antigo continua armazenado sem uso; não precisa ser renovado para estes workflows.

## Validação

- 49 testes offline e política da árvore pública aprovados.
- [CI da versão final](https://github.com/kb-media-tech/kb-creator-analytics/actions/runs/51603216207): sucesso.
- [Coleta OIDC final](https://github.com/kb-media-tech/kb-creator-analytics/actions/runs/51603249453): troca de identidade, gravação privada e encerramento do token temporário aprovados.
- [Monitor OIDC final](https://github.com/kb-media-tech/kb-creator-analytics/actions/runs/51603282060): troca por token de leitura, heartbeat privado e encerramento aprovados.
- [Primeira coleta OIDC](https://github.com/kb-media-tech/kb-creator-analytics/actions/runs/51602676526): sucesso antes da retirada do caminho antigo no código.
- [Coleta agendada anterior à migração](https://github.com/kb-media-tech/kb-creator-analytics/actions/runs/51580141358): sucesso. [Monitor agendado anterior](https://github.com/kb-media-tech/kb-creator-analytics/actions/runs/51579552496): falhou; logs sanitizados não permitem atribuir a causa exata. Monitor atual aprovado.
- Agendas ativas: coleta a cada 30 minutos e monitor a cada duas horas. Evento agendado da versão exclusivamente OIDC ainda não observado nesta validação; disparos manuais não comprovam funcionamento ininterrupto.

## Dados e qualidade

Contratos pseudônimos, replay idempotente, revisão financeira, moedas separadas, janelas e cobertura; checkpoints/cache verificável por fonte e backoff/Retry-After. Recuperação local BM25/RRF, validade e integridade dos cartões, citações por revisão Git. Os oito casos sintéticos de recuperação são avaliação de desenvolvimento, sem eficácia comercial comprovada.

Padrões avaliados em Haystack, LlamaIndex, dlt e Ragas estão em [technology-review.md](docs/technology-review.md), sem novas dependências ou código externo copiado. O [PR #2](https://github.com/kb-media-tech/kb-creator-analytics/pull/2) preserva a revisão desses reforços.

## Pendências de fontes e demais credenciais

As fontes Search Console, GA4 e YouTube permanecem desabilitadas; propriedades/canais e autorizações ainda não configurados. Redes publicitárias precisam de seleção e adaptador próprios. O backend precisa fornecer eventos/exportações no contrato. O estado privado continua `awaiting_sources` / `no_external_sources`; uma coleta vazia prova persistência, não métricas comerciais reais.

A migração OIDC elimina a renovação manual do PAT **destes dois workflows**. Os tokens do outro RAG e do CircleCI continuam no inventário privado com seus prazos anteriores; não foram renovados ou revogados. A validade das chaves Cloudflare/Discord e de outros provedores não está comprovada. Detalhes em [workload-identity.md](docs/workload-identity.md).
