# Fluxo contínuo e evolução com evidência

O padrão foi estudado no Code Radar Lab, nos módulos `evolution.py`, `monitoring.py`, `knowledge_store.py` e `research_library.py`. Reaproveitamos o desenho de execução pública, acervo privado, revisão fixa, memória verificável, lacunas e feedback. O código deste projeto foi escrito para os contratos de negócio; não copia configurações privadas nem passa a coletar código-fonte como se fosse métrica.

```mermaid
flowchart TD
    A["Fontes autorizadas"] --> B["Validar origem e cobertura"]
    B --> C["Ledger e snapshots privados"]
    B --> X["Falha ou cobertura parcial"]
    C --> D["Métricas e comparação"]
    D --> E["Contextos com fonte e revisão"]
    E --> F["Lacunas e hipóteses priorizadas"]
    F --> G["Revisão e mudança aprovada"]
    G --> H["Medição e feedback vinculado"]
    H --> E
    X --> F
```

## O que evolui automaticamente

- Dados são coletados, validados, deduplicados e gravados em uma revisão privada.
- O digest da evidência identifica mudança real; repetir a mesma leitura não incrementa o histórico de aprendizado.
- Cada frente recebe cobertura observada ou falta de evidência: criadores, SEO, aquisição, publicidade, social e confiabilidade.
- Lacunas persistentes aumentam a prioridade de conectar/verificar a fonte. A contagem avança por dia observado, não a cada execução do watchdog.
- Queda de conversão com a amostra mínima gera hipótese de investigação, sem atribuir causa.
- Feedback com contexto, revisão e issue/PR/commit/run informa utilidade ou necessidade de rechecagem.

`state/evolution.json` mantém até 90 alterações observadas de evidência. `reports/next-actions.json` publica a fila privada. Nenhum desses arquivos aprova uma adoção, muda limiares, contrata serviços ou altera o produto.

## Como uma sugestão vira melhoria comprovada

Registrar o problema e a janela de referência, conferir cobertura e mudança recente, propor um experimento com critério de aceite, aprovar e implementar no produto responsável, medir resultado e registrar evidência. Comparações antes/depois descrevem associação; causalidade exige desenho apropriado, como experimento controlado. Relato `helpful` não cria prova automaticamente.

`feedback/inputs.json` aceita eventos imutáveis por identidade com `id`, `front`, `source_revision` SHA exato, `outcome` (`helpful`, `not_useful`, `regression`, `inconclusive`), `evidence_url` GitHub e `observed_at` com fuso. Não aceita aprovação automática. Conflito de identidade rejeita a promoção. Validação do link não comprova o conteúdo remoto: o responsável deve conferir a execução original.

## Aprendizados aproveitados do RAG de pesquisa

| Padrão observado | Aplicação aqui |
| --- | --- |
| Motor público e acervo privado | Dois repositórios e credencial de armazenamento separada |
| Leitura em uma revisão fixa | Todas as entradas vêm do mesmo commit |
| Verificação estrutural antes da promoção | Contratos, integridade e escrita atômica sem force push |
| Contexto com origem e limites | Período, cobertura, fonte e SHA em consultas |
| Ausência de contexto permanece explícita | Sem dados não vira zero nem resposta inventada |
| Evolução por evidência salva | Mesmo digest não cria novo aprendizado |
| Feedback não prova benefício | Regressões pedem revisão; ganho continua não verificado |

Recuperação por snapshots endereçados por conteúdo, modelo multilíngue local e avaliações de recuperação com rótulos são evoluções possíveis. Ainda não estão implementados aqui e não serão copiados com suas dependências antes de justificar uso. A versão inicial usa integridade do ledger e histórico Git; não oferece restauração automática.

Referências conferidas: [evolution.py](https://github.com/YakuzaTKF/code-radar-lab/blob/main/collector/evolution.py), blob `ea1acfc5c74adbeb291d763f5a4c4e7cc4c7d30b`; [monitoring.py](https://github.com/YakuzaTKF/code-radar-lab/blob/main/collector/monitoring.py), blob `8edd1c465fe35ddacc09a11a93503e36b40c1b95`; [knowledge_store.py](https://github.com/YakuzaTKF/code-radar-lab/blob/main/collector/knowledge_store.py), blob `1da21028dbae7213344fce0bc626fc9e49d1cd6a`; [research_library.py](https://github.com/YakuzaTKF/code-radar-lab/blob/main/collector/research_library.py), blob `dad9ae9593e7f3317c322163c612084dbbfc1934`.
