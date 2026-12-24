"""Public-safe process output: fixed messages only, no raw exceptions or private metrics."""
import argparse
import json
import os
import sys
from .github_store import GitHubStore
from .pipeline import run
from .retrieval import retrieve


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=("collect", "monitor", "query"))
    parser.add_argument("--question", default="")
    parser.add_argument("--private-output", action="store_true")
    parser.add_argument("--topic")
    args = parser.parse_args()
    if args.command == "query" and (os.environ.get("GITHUB_ACTIONS") or not args.private_output):
        print("Query output requires an explicitly private local session.", file=sys.stderr)
        return 2
    if not os.environ.get("VAULT_TOKEN") or not os.environ.get("VAULT_REPOSITORY"):
        print("BLOCKED: private storage credentials are not configured.")
        return 2
    try:
        store = GitHubStore(os.environ["VAULT_REPOSITORY"], os.environ["VAULT_TOKEN"]).open()
        if args.command == "collect":
            result = run(store, code_revision=os.environ.get("GITHUB_SHA", "local"), collection_id=os.environ.get("GITHUB_RUN_ID"))
            print("Private evidence saved." if result["status"] == "saved" else "Partial collection saved; review the private source status.")
            return 0 if result["status"] == "saved" else 1
        if args.command == "monitor":
            from datetime import datetime, timezone, timedelta
            from .domain import utc, require
            heartbeat = store.read("state/heartbeat.json")
            require(datetime.now(timezone.utc) - utc(heartbeat["attempted_at"]) <= timedelta(hours=3), "stale_heartbeat")
            require(heartbeat["status"] != "partial", "partial_collection")
            print("Private heartbeat verified. Source availability remains recorded privately.")
            return 0
        result = retrieve(args.question, store.read("knowledge/contexts.json"), store.head, topic=args.topic)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    except Exception:
        print("FAILED: inspect configuration, permissions and source status privately; no payload was logged.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
