# Regras deste projeto

- Código público; configuração real, eventos, métricas e relatórios exclusivamente no armazém privado.
- Não copiar fontes, regras internas, configurações, credenciais ou dados de outros produtos para este repositório público.
- Trabalhar por escopo; este coletor não autoriza mudanças de frontend, publicidade, financeiro ou produção nos produtos consumidores.
- Preservar unidades, fonte, fuso, período, revisão e cobertura. Telemetria do navegador não comprova impressão paga ou receita.
- Sem scraping de pessoas, tráfego monetizado de teste, execução de conteúdo externo ou envio privado a modelos externos.
- Consultas locais podem mostrar dados privados somente quando explicitamente solicitadas fora de Actions. Logs públicos não contêm payloads, IDs de criadores, URLs privadas ou exceções externas.
- Validar com `python3 -B -m unittest discover -s tests -v` e `python3 -B scripts/check_public.py` antes de publicar mudanças de código.
- Não fabricar checks, dados, fonte conectada ou resultado de produção. Sem configuração o workflow deve falhar claramente.
- Sem novas dependências ou serviços pagos implicitamente; Python padrão é suficiente nesta versão.
- Secrets de produção nunca entram em eventos de pull request. Preservar serialização, privacidade verificada, idempotência e escrita sem force push.
