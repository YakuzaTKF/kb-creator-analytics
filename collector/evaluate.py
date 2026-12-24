"""Labeled synthetic retrieval checks, with no LLM or private input."""
from datetime import datetime, timezone
import json
import math
from .retrieval import retrieve, seal_card


def evaluation_corpus(now):
    entries = [
        ("seo", "Busca orgânica", {"search_clicks": 8, "search_impressions": 80, "search_position": 4.5}),
        ("revenue", "Receita e margem", {"confirmed_revenue_minor": 1000, "creator_share_minor": 400}),
        ("reliability", "Confiabilidade", {"latency_p95_ms": 350, "session_error_rate": .02}),
        ("traffic", "Aquisição de tráfego", {"organic_sessions": 20, "engaged_sessions": 14}),
    ]
    return [seal_card({"id": key, "title": title, "evidence": evidence,
                       "generated_at": now.isoformat(), "status": "reported",
                       "source": {"path": "reports/synthetic.json", "pointers": ["/" + key]}})
            for key, title, evidence in entries]


def evaluate(documents, cases, now, revision="a" * 40, k=3):
    precision, recall, reciprocal, ndcg, negatives, false_accepts, results = [], [], [], [], 0, 0, []
    for case in cases:
        output = retrieve(case["question"], documents, revision, top_k=k, now=now)
        ids = [row["id"] for row in output["contexts"]]
        relevant = set(case["relevant"])
        hits = len(set(ids) & relevant)
        if relevant:
            precision.append(hits / len(ids) if ids else 0)
            recall.append(hits / len(relevant))
            reciprocal.append(next((1 / i for i, key in enumerate(ids, 1) if key in relevant), 0))
            dcg = sum(1 / math.log2(i + 1) for i, key in enumerate(ids, 1) if key in relevant)
            ideal = sum(1 / math.log2(i + 1) for i in range(1, min(k, len(relevant)) + 1))
            ndcg.append(dcg / ideal if ideal else 0)
        else:
            negatives += 1
            false_accepts += bool(ids)
        results.append({"case": case["id"], "retrieved": ids, "expected": sorted(relevant)})
    avg = lambda values: round(sum(values) / len(values), 6) if values else None
    return {"dataset": "synthetic_development_cases_not_independent_validation", "cases": len(cases),
            "precision_at_k": avg(precision), "recall_at_k": avg(recall), "mrr": avg(reciprocal),
            "ndcg_at_k": avg(ndcg), "negative_cases": negatives, "false_accepts": false_accepts,
            "product_benefit_measured": False, "results": results}


CASES = [
    {"id": "seo-fields", "question": "search clicks impressions position", "relevant": ["seo"]},
    {"id": "finance-fields", "question": "confirmed revenue creator share", "relevant": ["revenue"]},
    {"id": "latency-fields", "question": "latency p95", "relevant": ["reliability"]},
    {"id": "acquisition-fields", "question": "organic engaged sessions", "relevant": ["traffic"]},
    {"id": "finance-portuguese", "question": "receita margem", "relevant": ["revenue"]},
    {"id": "negative-astronomy", "question": "astronomia planetas", "relevant": []},
    {"id": "negative-weather", "question": "previsao temperatura chuva", "relevant": []},
    {"id": "negative-identity", "question": "senha email telefone endereco", "relevant": []},
]


if __name__ == "__main__":
    observed = datetime(2026, 12, 24, tzinfo=timezone.utc)
    print(json.dumps(evaluate(evaluation_corpus(observed), CASES, observed), indent=2))
