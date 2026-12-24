"""Refuse operational datasets or accidental credentials in the public source tree."""
from pathlib import Path
import re
import subprocess

root = Path(__file__).resolve().parents[1]
result = subprocess.run(["git", "ls-files", "-z"], cwd=root, capture_output=True)
paths = [root / p for p in result.stdout.decode().split("\0") if p] if result.returncode == 0 else [p for p in root.rglob("*") if p.is_file()]
for path in paths:
    rel = path.relative_to(root).as_posix()
    if any(part in {".git", "__pycache__"} for part in path.parts):
        continue
    if rel.startswith(("events/", "state/", "reports/", "external/", "inbox/", ".private/")):
        raise SystemExit("Operational datasets cannot be committed publicly.")
    if path.name.startswith(".env") and path.name != ".env.example":
        raise SystemExit("Environment files cannot be committed publicly.")
    text = path.read_text(encoding="utf-8")
    if re.search(r"(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{40,}|-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----)", text):
        raise SystemExit("Potential credential detected; inspect locally.")
print("Public tree policy verified; this is not a universal secret scan.")
