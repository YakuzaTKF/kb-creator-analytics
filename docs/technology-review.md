# Tecnologias estudadas e decisões

Revisão de 24/12/2026, no código e nas licenças das revisões abaixo. Nenhum repositório pesquisado foi executado e nenhum conteúdo operacional foi enviado a eles. As implementações neste projeto são próprias; os frameworks abaixo não foram adicionados como dependências.

| Referência conferida | O que resolve | Decisão no coletor |
| --- | --- | --- |
| [Haystack](https://github.com/deepset-ai/haystack/tree/604d2963c9cbb635af8f9d08dd5cb7aeb965c596), Apache-2.0 | Recuperadores separados, combinação de rankings e metadados | BM25 sobre evidência e tópicos, fusão RRF determinística, filtros de validade e citações verificáveis. Sem exigir banco vetorial ou Elasticsearch. |
| [LlamaIndex](https://github.com/run-llama/llama_index/tree/84453fa82764fb8053e4ab9e32d68be486f1230d), MIT | Cache de ingestão associado ao conteúdo e à transformação | Digest de configuração/política e snapshot, identidade por fonte, cartões selados por conteúdo; cache não renova artificialmente a data observada. |
| [dlt](https://github.com/dlt-hub/dlt/tree/75950668a83fcacd60f03bf5d0cd7654f155199b), Apache-2.0 | Estado persistido, progresso incremental e deduplicação nas bordas | Checkpoints privados por fonte gravados junto dos dados, retomada após falhas e respeito a Retry-After. Os adaptadores atuais ainda consultam janelas; não alegam paginação incremental por cursor que a fonte não ofereça. |
| [Ragas](https://github.com/vibrantlabsai/ragas/tree/8c63f10d500c44efbf24fdb9e2920de2104c321c), Apache-2.0 | Casos rotulados e separação de contextos recuperados/referência | Avaliação local de precisão, recall, MRR, nDCG e falsos aceites em perguntas negativas. Sem LLM juiz ou envio de dados privados. |

## Evidência inspecionada

- Haystack: `haystack/components/joiners/document_joiner.py`, blob `d2d842fafc20ecdd398388ceb4b9ff7704cf11d1`; modos de união, limites, ordenação e chamada de RRF. Licença raiz conferida na mesma revisão.
- LlamaIndex: `llama-index-core/llama_index/core/ingestion/pipeline.py`, blob `a0bd2dc6debc3e8db8f5133253279c0ba71c0c40`; hashing de transformação e reaproveitamento por cache. Licença raiz conferida.
- dlt: `dlt/extract/incremental/transform.py`, blob `eb6a925c75766e8b0b97b051d7d5187aebb95d8b`; cursor, deduplicação, valor anterior e cuidado com timezone. Licença `LICENSE.txt` conferida.
- Ragas: `src/ragas/dataset_schema.py`, blob `b316028c253fb687c14b4e2ebe9095143a6a5733`; amostras com pergunta, contextos retornados e referências. Licença raiz conferida.

## Mudanças executáveis

`collector/checkpoints.py` define cadência separada do agendamento do executor: Search Console a cada seis horas, GA4 a cada três e YouTube a cada duas, ajustáveis por `min_interval_minutes` entre 30 e 1440. Fontes de primeira parte continuam no ciclo de 30 minutos. Uma fonte em cache preserva `collected_at`. Falha mantém o snapshot anterior identificado como desatualizado e agenda nova tentativa; não promove esse snapshot como sucesso novo.

Falhas usam espera exponencial limitada a seis horas, respeitando Retry-After até 24 horas. O processo não fica dormindo no runner; a próxima execução verifica o checkpoint. Mudança da configuração invalida o cache. Digest divergente bloqueia o uso. Estado e dados são gravados no mesmo commit privado; falha da gravação não avança o checkpoint persistido.

`collector/retrieval.py` pesquisa títulos e conteúdo das evidências com BM25 e combina as listas por RRF. Não usa embeddings e não se apresenta como busca semântica. Recusa cartões alterados, sem selo, fora da janela de atualização, futuros ou de fonte que falhou desde o último sucesso. Citações têm SHA da revisão e JSON pointers reais; testes resolvem os pointers nos próprios arquivos gerados. O orçamento inclui a resposta serializada inteira, não só os trechos.

Cartões antigos sem selo não são liberados como evidência verificada: a primeira coleta após a atualização os reconstrói. `--topic` restringe a frente consultada; é filtro de consulta, não controle de acesso por pessoa. Permissões são impostas pelo armazém/provedor.

## Validação e limite da medição

49 regressões offline passaram, incluindo cache sem nova consulta, invalidação por configuração, falha com retenção do snapshot, Retry-After, integridade, citações, orçamento e ausência de evidência.

O ensaio `python3 -B -m collector.evaluate` usa oito casos sintéticos de desenvolvimento: cinco consultas positivas e três negativas. Nesta amostra, precisão@3, recall@3, MRR e nDCG foram 1,0, com zero falso aceite. Esses casos foram construídos para exercitar os mecanismos e não são uma avaliação independente, prova de qualidade geral ou benefício medido na operação. Antes de afirmar eficácia, adicionar perguntas reais rotuladas, um conjunto reservado e comparação com a referência anterior.

## O que fica condicionado a evidência

Não adicionar Airbyte, um banco vetorial, um agente autônomo de mudanças, reranker neural ou uma API generativa antes de existir necessidade e medição. Conectores específicos de redes publicitárias exigem documentação e acesso da rede escolhida; código de pesquisa não cria credenciais. Um grafo de conhecimento ou embeddings podem ser avaliados depois, preservando a revisão, a privacidade, as métricas e a abstenção já implementadas.
