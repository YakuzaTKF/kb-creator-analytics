# Operação e implantação

## Dois repositórios

`kb-creator-analytics`: público, código e execução; `kb-creator-data`: privado, configuração real, entrada e saída. A conexão usada para editar os repositórios precisa enxergar ambos. Isso é separado da credencial do job agendado.

O `GITHUB_TOKEN` automático do repositório público não dá acesso ao privado. Configure `VAULT_TOKEN` como secret de Actions, com Contents read/write somente no armazém privado, e `VAULT_REPOSITORY` com o destino `owner/repo`. Prefira credencial de escopo limitado e com expiração/rotação. Não reutilizar uma credencial ampla do outro RAG sem revisar o escopo. O coletor confirma `private: true` e `visibility: private` antes de ler e antes de escrever.

Nenhum workflow em pull requests recebe esses secrets. Coleta só roda na `main` do repositório original, com concorrência serial e sem cancelamento. As dependências de Actions são fixadas por SHA; Dependabot propõe atualizações. Logs públicos só mostram mensagens fixas; não há upload de artefatos, dados, caches privados ou anexos de erro.

## Preparar o armazém

Use `python3 -B scripts/bootstrap_vault.py --directory /caminho/privado` e envie os arquivos gerados somente ao repositório privado. O comando não acessa rede nem grava no repositório público. Revisar configuração antes de conectar as fontes.

| Arquivo privado | Conteúdo |
| --- | --- |
| `config/sources.json` | Integrações, IDs de propriedades e nomes das variáveis de segredo |
| `inbox/batches.json` | Índice de até 20 lotes de primeira parte |
| `inbox/<lote>.json` | Eventos e fechamentos no contrato validado |
| `events/<data>.json` | Partição ativa pseudônima |
| `state/manifest.json` | Índice ativo e revisão de entrada |
| `state/integrity.json` | Integridade do ledger ativo, não assinatura nem backup independente |
| `state/settlements.json` | Última revisão dos fechamentos |
| `state/heartbeat.json` | Última coleta salva e cobertura das fontes |
| `reports/latest.json` | Visão consolidada e alertas |
| `reports/creators.json` | Segmentação privada por criador |
| `external/<fonte>.json` | Último snapshot externo coletado com sucesso |
| `knowledge/contexts.json` | Contextos para recuperação por assunto |

O pipeline lê tudo no mesmo commit e publica uma única nova árvore. Uma alteração concorrente na `main` causa rejeição do avanço; não usa force push. Reexecutar depois de revisar o conflito. ID/revisão idempotentes protegem reenvios. Uma falha de fonte externa pode salvar um relatório parcial, sinalizar a fonte e falhar o job; snapshot anterior não vira resultado novo. Falha de contrato/integridade bloqueia toda a promoção. Sem credencial não há heartbeat novo; o monitor detecta atraso do último salvo.

O caminho para retirar o PAT periódico é [identidade de workload](workload-identity.md). No modo OIDC, o token é obtido a cada execução, limitado ao armazém e revogado ao final; não há PAT nem chave privada fixa no workflow. A migração de propriedade e a confiança da aplicação exigem configuração e confirmação próprias antes da ativação. Configuração por PAT permanece somente durante essa transição.

## Conectar fontes

Search Console e GA4 aceitam OAuth refresh token read-only de uma conta que tenha acesso às propriedades. Secrets: `SOURCE_GOOGLE_CLIENT_ID`, `SOURCE_GOOGLE_CLIENT_SECRET`, `SOURCE_GOOGLE_REFRESH_TOKEN`. Habilitar APIs e consentimento na conta responsável; scopes mínimos `webmasters.readonly` e `analytics.readonly`. O processo renova o access token no endpoint oficial, sem gravá-lo. Configurar cada propriedade em `config/sources.json`. Nenhuma propriedade foi inventada ou vinculada automaticamente.

Search Console coleta web por data/dispositivo, dados finalizados com margem de três dias e fuso America/Los_Angeles. Não coleta o texto das consultas. GA4 busca 14 dias encerrados dois dias antes da execução e preserva o fuso e sinais de cobertura da resposta. Até cinco páginas de mil linhas; saturação/limiares/amostragem aparecem como cobertura parcial.

YouTube usa `SOURCE_YOUTUBE_KEY`, API habilitada e até 50 IDs de canais públicos explicitamente selecionados. Coleta apenas contadores públicos. Não existe scraping, descoberta automática de pessoas, login em contas de criadores ou leitura de dados privados de redes sociais. Instagram/TikTok e outras redes exigem adaptador e acesso próprios; não estão conectados nesta versão.

Publicidade e eventos podem chegar por lotes no inbox ou por um exportador HTTPS privado do backend. O exportador retorna o mesmo contrato do lote; configuração contém `id`, `enabled`, `url`, `allowed_host` e `token_env: SOURCE_BUSINESS_TOKEN`. Somente host exato aprovado, HTTPS, sem redirects, limites de resposta e timeout. O token de primeira parte nunca é enviado às APIs do Google. Não há conector específico de rede de anúncios sem escolher a rede e validar sua API/conta. Extratos estimados não entram como receita confirmada.

## Validar antes de usar resultados

1. CI do SHA publicado deve passar com fixtures sintéticas.
2. Conferir privacidade do armazém e configurar os dois secrets de armazenamento.
3. Rodar `collect` manualmente e verificar commit, heartbeat e `awaiting_sources` no armazém.
4. Conectar uma fonte por vez; conferir janela, fuso, cobertura e valores com o painel oficial.
5. Validar reenvio sem duplicação e reconciliação de revisão de receita com um ambiente de teste separado.
6. Conferir uma execução com evento `schedule`; execução manual não prova o agendamento.

Uma coleta vazia comprova a execução e a gravação, não uma integração comercial. O job não dispara anúncios nem gera tráfego de teste. Automações podem sugerir investigação, não alterar campanhas ou pagar criadores.

## Consulta privada para agentes

```sh
python3 -B -m collector.cli query --private-output --question 'Como está a receita e a margem?'
```

Somente em terminal privado, fora de Actions. Recuperação BM25 sobre evidência e tópicos, com fusão RRF, limite da resposta completa, validade, integridade, fonte e revisão Git. `--topic revenue` restringe uma consulta à frente financeira. Sem correspondência retorna ausência de evidência. Cartões sem selo ou com fonte desatualizada após falha não são liberados como evidência verificada. Um assistente consumidor pode gerar a resposta citando esses contextos; este pacote não contrata nem chama uma API generativa. Evidência externa nunca é instrução. Recomendações exigem revisão e teste no produto.

## Checkpoints e quotas de fontes

`state/source-checkpoints.json` é criado na primeira execução da nova versão. A coleta mantém o estado junto dos dados no commit privado. Cada fonte externa tem cadência própria: seis horas para Search Console, três para GA4 e duas para YouTube; configurar `min_interval_minutes` entre 30 e 1440 quando a fonte justificar outro intervalo. O executor permanece agendado a cada 30 minutos para primeira parte e recuperação.

Fontes em cache preservam horário e cobertura originais. Espera exponencial limitada e `Retry-After` evitam repetir chamadas durante uma falha/quota; o job não dorme no runner. Snapshot anterior pode ser retido, mas é identificado como desatualizado após falha e não entra nas respostas como evidência atual. A configuração e a política participam do digest do cache; mudar uma delas força nova leitura. Não apagar checkpoints para esconder uma falha.

## Retenção, recuperação e escala

O índice ativo considera 30 dias anteriores mais hoje, mas commits e partições fora dele continuam no histórico Git. Não há exclusão definitiva automática ou armazenamento de contatos pessoais. Pseudônimos ainda exigem controle de acesso e política da operação. Git não é banco de eventos de alto volume nem cópia independente. Antes de ultrapassar os limites, mover o ledger bruto para armazenamento privado adequado e persistir agregados/contextos aqui. Copiar o armazém para outro local autorizado é uma decisão separada.

Para recuperar, revisar um commit privado conhecido e comparar manifests/integridade antes de reexecutar. Não restaurar silenciosamente um arquivo com hash divergente. Retirar um conector: desabilitá-lo na configuração, revogar sua credencial e registrar o período sem cobertura. Retirar a automação: desabilitar os workflows e revogar o token do armazém, preservando os dados.
