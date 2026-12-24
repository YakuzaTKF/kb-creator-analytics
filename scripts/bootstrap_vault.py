"""Create an empty, private-only vault skeleton in an explicitly separate directory."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from collector.domain import canonical


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--directory", required=True)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    destination = Path(args.directory).resolve()
    if destination == root or root in destination.parents:
        raise SystemExit("Vault bootstrap must stay outside the public repository.")
    config = json.loads((root / "config/sources.example.json").read_text())
    empty = {"events": [], "settlements": []}
    files = {
        "config/sources.json": config,
        "inbox/batches.json": {"schema_version": 1, "files": []},
        "state/manifest.json": {"schema_version": 1, "event_files": [], "settlement_file": "state/settlements.json"},
        "state/settlements.json": [],
        "state/integrity.json": {"algorithm": "sha256", "ledger_digest": hashlib.sha256(canonical(empty).encode()).hexdigest(),
                                 "scope": "active_ledger_only"},
        "state/heartbeat.json": {"status": "not_run", "attempted_at": None},
        "knowledge/contexts.json": [],
        "state/evolution.json": {"schema_version": 1, "history": [], "fronts": {}},
        "feedback/inputs.json": {"schema_version": 1, "events": []},
    }
    for name in files:
        if (destination / name).exists():
            raise SystemExit("Existing vault file found; bootstrap will not overwrite it.")
    for name, payload in files.items():
        path = destination / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(canonical(payload) + "\n")
    readme = destination / "README.md"
    if not readme.exists():
        readme.write_text("""# KB Creator Data

**Armazém privado da inteligência de criadores, aquisição e receita.**

O código e as execuções ficam em [kb-creator-analytics](https://github.com/YakuzaTKF/kb-creator-analytics).
Este repositório recebe apenas configuração, eventos pseudônimos, fechamentos confirmados,
relatórios e contextos. Mantenha-o privado. Não publicar dados em logs ou artefatos públicos.

## Estado inicial

Sem criadores, fontes conectadas ou coleta real comprovada. Configurações de exemplo permanecem
desabilitadas. `state/heartbeat.json` começa em `not_run`; somente uma execução real deve atualizá-lo.

## Onde olhar

| Caminho | Uso |
| --- | --- |
| `config/sources.json` | Fontes e nomes dos secrets; nunca seus valores |
| `inbox/batches.json` | Índice dos lotes produzidos pelo backend |
| `state/heartbeat.json` | Última coleta salva e cobertura |
| `state/manifest.json` | Índice ativo e revisão de entrada |
| `reports/latest.json` | Métricas consolidadas após executar o coletor |
| `reports/creators.json` | Segmentação privada por criador |
| `external/` | Snapshots oficiais de SEO, aquisição e sinais sociais |
| `knowledge/contexts.json` | Evidências recuperáveis por assunto |

Ausência de eventos ou dinheiro é desconhecida até conectar a fonte. Números de demonstração
nunca entram como resultados. O índice ativo tem janela limitada; histórico Git não é eliminação
definitiva nem backup independente. Definir retenção e controle de acesso antes de dados reais.
""")
    print("Private vault skeleton prepared; no production sources are enabled.")


if __name__ == "__main__":
    main()
