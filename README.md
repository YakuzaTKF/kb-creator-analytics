# KB Creator Analytics

**Inteligência da operação: criadores, aquisição, SEO, conversão e monetização.**

[Testes](https://github.com/kb-media-tech/kb-creator-analytics/actions/workflows/ci.yml) · [Coleta](https://github.com/kb-media-tech/kb-creator-analytics/actions/workflows/collect.yml) · [Monitor](https://github.com/kb-media-tech/kb-creator-analytics/actions/workflows/monitor.yml) · [Operação](docs/operations.md) · [Tecnologias avaliadas](docs/technology-review.md) · [Identidade de serviço](docs/workload-identity.md) · [Contratos](docs/contracts.md)

Este repositório público executa o código. O armazém **kb-creator-data** é privado e recebe eventos pseudônimos, fechamentos de receita, relatórios e contextos recuperáveis. Não publicar resultados reais em logs, issues, Actions artifacts, caches, releases ou Pages.

| Frente | Implementação inicial | Limite da evidência |
| --- | --- | --- |
| Criadores e jornada | Eventos validados, atribuição por sessão, funil, criadores ativos, erros e latência | Browser não comprova receita; sessão não representa pessoa única |
| SEO / Google | Adaptador oficial Search Console: cliques, impressões de busca, CTR e posição por data/dispositivo | Cobertura limitada pelo provedor; fuso do Pacífico; sem consultas pessoais |
| Aquisição | Adaptador oficial GA4: sessões, canais, páginas, engajamento e eventos principais | Configuração da propriedade e amostragem/limiares permanecem explícitos |
| Publicidade | Contrato de fechamentos confirmados com revisão, moeda e origem confiável | API específica de cada rede depende da rede e do acesso disponíveis |
| Redes sociais | Adaptador oficial YouTube para contadores públicos de canais selecionados | Contadores de vida inteira, com valores ocultos/arredondados; sem atribuição de receita |
| Consulta para agentes | BM25 sobre evidência e tópicos, RRF, validade, integridade, período e citações | Não inclui modelo generativo nem embeddings nesta versão |
| Evolução | Cobertura por frente, lacunas, hipóteses e feedback vinculado | Repetir dados não conta como novo aprendizado; sugestão não aprova mudança |

## Estado inicial

Código executável e testes sintéticos. Ainda não há criadores, fontes reais conectadas ou evidência de receita. O estado inicial do negócio é `awaiting_sources`; dados ausentes não equivalem a zero atividade. Acompanhe [STATUS.md](STATUS.md) para distinguir teste, configuração e execução real.

## Executar

Python 3.11 ou superior, somente biblioteca padrão:

```sh
python3 -B -m unittest discover -s tests -v
python3 -B scripts/check_public.py
python3 -B -m collector.evaluate
python3 -B -m collector.cli collect
python3 -B -m collector.cli monitor
```

No Actions, coleta/monitor recebem `VAULT_TOKEN` temporário por GitHub App com OIDC; não utilizam PAT. O destino privado fica em `VAULT_REPOSITORY`. Para execução local privada, as duas variáveis de ambiente continuam obrigatórias. Sem configuração falham explicitamente. Não cole tokens em comandos, código ou chat. [Configuração completa](docs/operations.md).

## Execução automática

O GitHub Actions tenta coletar nos minutos **17 e 47 de cada hora** e verifica o heartbeat a cada duas horas. Não é um serviço ininterrupto: disparos podem atrasar ou ser omitidos; em repositórios públicos, o GitHub pode desativar a agenda após inatividade. Não gerar commits artificiais para contornar isso. O recebimento contínuo de eventos deve permanecer no backend do produto; o job lê exportações ou lotes no armazém privado.

As rotinas usam apenas leitura do repositório público e uma credencial separada, limitada ao armazém privado, para gravar um commit atômico. Não há mudança automática de anúncios, conteúdo, infraestrutura ou repasses. Sem migrações em produção, SDKs publicitários ou tráfego monetizado de teste.

## Organização

| Caminho | Responsabilidade |
| --- | --- |
| `collector/domain.py` | Contratos, reconciliação, cálculos e critérios de análise |
| `collector/sources.py` | Search Console, GA4 e sinais públicos do YouTube |
| `collector/pipeline.py` | Ingestão, integridade e promoção privada |
| `collector/github_store.py` | Leitura por revisão e gravação atômica no GitHub |
| `collector/retrieval.py` | Contextos locais com fonte e revisão |
| `tests/` | Regressões com dados inteiramente sintéticos |
| `config/` | Exemplos genéricos sem credenciais |
| `docs/` | Instalação, contratos, referências e evolução |

O armazenamento Git é adequado ao piloto limitado. Antes de volume maior ou dados pessoais, mover eventos brutos para armazenamento apropriado e manter no armazém apenas agregados/contextos. Arquivos retirados do índice ativo continuam no histórico Git; este projeto não implementa eliminação definitiva de dados nem pagamentos.
