# Autenticação sem renovação manual de PAT

## Identidade ativada

GitHub App privado da organização `kb-media-tech`, instalado somente em `kb-creator-data`, com Contents read/write e Metadata read. O executor público `kb-creator-analytics` precisa pertencer à mesma organização. As visibilidades e os históricos dos dois repositórios são preservados na transferência; as permissões passam a seguir a organização. Transferência dos dois repositórios autorizada e concluída em 24/12/2026.

Dois vínculos OIDC exatos: `.github/workflows/collect.yml@refs/heads/main` e `.github/workflows/monitor.yml@refs/heads/main`, no repositório da organização, somente eventos `schedule` e `workflow_dispatch`. Não confiar em forks, PRs ou qualquer workflow da organização indistintamente. A action oficial 3.5.0, fixada por SHA, troca a identidade da execução por um token temporário e o revoga ao terminar. Coleta solicita escrita; monitor solicita leitura. Não guardar PAT ou chave privada do app no modo OIDC.

A variável não secreta `VAULT_APP_CLIENT_ID` identifica o app. O destino `VAULT_REPOSITORY` aponta para `kb-media-tech/kb-creator-data`. Os workflows usam exclusivamente a saída da troca OIDC; não leem `secrets.VAULT_TOKEN` nem dependem de `VAULT_AUTH_MODE`.

## Validação da ativação

- App privado `KB Creator Analytics Vault`, instalado somente no armazém; sem client secret e sem chave privada.
- Políticas exatas de coleta e monitor na branch `main`, somente `schedule` e `workflow_dispatch`.
- [Coleta OIDC #4](https://github.com/kb-media-tech/kb-creator-analytics/actions/runs/51602676526) aprovada: troca de identidade, gravação privada e encerramento da credencial temporária passaram.
- Coleta e monitor da versão final devem ser conferidos pelos links no STATUS. A execução vazia não comprova conexão de APIs comerciais.
- O secret PAT antigo permanece armazenado sem uso; sua remoção/revogação definitiva é uma limpeza separada após conferir a agenda. Não precisa ser renovado para estes workflows.

O recurso de federação de GitHub Apps está em prévia pública. Isso elimina a tarefa periódica de renovar o PAT para estes workflows, mas não garante que um provedor nunca revogue um acesso ou exija uma intervenção por mudança de política. Em caso de falha OIDC, a execução falha sem retornar a uma credencial pessoal.

## Demais provedores

- Google: OAuth refresh já renova o access token automaticamente; expiração de consentimento, modo de teste ou revogação da conta ainda exigem tratamento. Para rotinas de servidor, avaliar identidade de serviço/federação por propriedade, sem pedir acesso a contas de criadores.
- Cloudflare: a conexão utilizada nesta sessão é OAuth gerenciada. O secret `CLOUDFLARE_API_TOKEN` do portal é outra credencial; sua validade não pode ser inferida pela conexão. O inventário de tokens retornou acesso negado, sem valores lidos.
- YouTube: chave de API restrita ao serviço/projeto, conforme o provedor; não confundir validade com quota. Ainda não configurada neste coletor.
- CircleCI: três tokens de GitHub identificados; migrar autenticação de publicação após conferir os contextos e usos reais. Não revogar nem alterar o prazo de um token de publicação a partir do nome.
- Vercel/Supabase/SMTP/Discord: inventariar metadados no provedor quando houver acesso. Secrets do GitHub não revelam a validade de suas credenciais e não comprovam o que está configurado externamente.

Referências oficiais: [OIDC para GitHub Apps](https://docs.github.com/en/actions/how-tos/secure-your-work/security-harden-deployments/workload-federation-in-github-apps), [políticas de confiança](https://docs.github.com/en/apps/creating-github-apps/registering-a-github-app/creating-a-workload-federation-policy-for-a-github-app), [action oficial](https://github.com/actions/create-github-app-token/tree/acaece7d8da19e4b5d04e168913c70a76932682e).
