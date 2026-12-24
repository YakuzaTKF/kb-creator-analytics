# Contratos de dados e métricas

## Eventos de primeira parte

Cada lote tem `schema_version: 1`, `events: []` e `settlements: []`. Os produtores são backends autorizados do produto, não um endpoint de escrita público. Campo desconhecido rejeita o lote; um erro não promove um relatório novo.

Evento obrigatório: `event_id`, `occurred_at` com fuso, `event_type`, `environment` (`production`/`test`), `source` (`browser`/`server`) e `session_id`. Opcionais: `creator_id`, `link_id`, `content_id` e `latency_ms`. IDs devem ser opacos; sem nomes, emails, IPs, user agents, senhas, query strings, perfis pessoais ou URLs completas. A ausência de `creator_id` permite medir tráfego próprio/orgânico sem atribuí-lo a um criador.

Tipos aceitos: cadastro iniciado/concluído, ativação, `visit`, `page_view`, `ad_opportunity`, `ad_request`, `sdk_ready`, `ad_presented`, `ad_completed`, `access_confirmed` e `session_error`, conforme os nomes em `EVENT_TYPES`. O produtor deve criar IDs estáveis para reenvios. Reuso de ID com conteúdo diferente é conflito. Fonte `server` exige evidência do backend; não basta renomear um relato do navegador.

Atribuição por sessão deve ser estabelecida no servidor e preservada: creator/link não mudam durante a sessão. Sessões não identificam pessoas. Consentimento, bloqueio e políticas do produto devem ser respeitados na origem; o coletor não implanta rastreamento no navegador.

## Financeiro

Fechamento obrigatório: `settlement_id`, `provider_id`, `creator_id`, `revision`, `period_start`, `period_end`, `currency`, `net_revenue_minor`, `creator_share_minor`, `operating_cost_minor`, `valid_impressions`, `status: confirmed`.

Valores monetários são inteiros na menor unidade (centavos em BRL/USD/EUR). `net_revenue_minor` representa a receita líquida confirmada pela rede, antes do repasse e dos custos operacionais informados. Margem = receita líquida − repasse − custo. Não descontar novamente taxas já incorporadas no líquido. Ajustes negativos são permitidos em receita/repasse; custos e impressões são não negativos. Moedas ficam separadas, sem câmbio implícito. `provider_id` precisa constar em `trusted_revenue_providers`.

A chave é rede + ID do fechamento. Revisão mais recente substitui a anterior; não soma novamente. Mesma revisão com valores diferentes é erro. Não mudar criador/moeda da identidade do fechamento. O responsável pela fonte deve impedir sobreposição de múltiplos fechamentos para o mesmo saldo; esta versão não reconcilia extratos sobrepostos de fornecedores diferentes.

Somente fechamentos totalmente contidos na janela entram no total. Período parcialmente sobreposto é excluído e sinalizado, sem rateio inventado. RPM por visita fica indisponível até existir prova de cobertura compatível entre receita e tráfego. Eventos de anúncio do navegador não criam impressões válidas nem dinheiro.

## Análise

Janela atual: sete dias UTC completos; comparação: sete dias anteriores. Funil ordenado da mesma sessão: visita → página → acesso confirmado pelo servidor. Taxa sem denominador é `null`. A taxa de uma única página não é chamada de rejeição. P95 usa nearest rank dos eventos que fornecem latência; não certifica todas as visitas.

Um alerta de queda relativa maior que 20% exige ao menos 100 sessões com visita nas duas janelas. É um critério operacional configurado no código, não significância estatística ou causalidade. Retenção D7 usa primeira visita no histórico retido, identificada assim; não é retenção vitalícia de cadastro. Criadores ativos são os que originaram visita; cadastro e sucesso comercial são conceitos distintos.

SEO, GA4, contadores sociais e publicidade mantêm suas unidades, fusos, períodos e origem. Não somar impressões de busca com anúncios nem tratar views sociais como visitas ao portal. Receita não é atribuída a buscas individuais ou pessoas por correlação.

## Limites do piloto

Até 30 mil eventos no índice ativo de 31 datas, 2 mil eventos por dia/lote, mil fechamentos, 500 criadores, 12 fontes externas e quatro exportadores de primeira parte. Arquivos JSON limitados a 600 kB. Exceder um limite bloqueia a promoção sem descartar silenciosamente. Histórico e arquivos antigos permanecem privados no Git e precisam de política própria de retenção.
