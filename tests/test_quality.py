from copy import deepcopy
from datetime import timedelta
import json
from pathlib import Path
import unittest
from unittest.mock import Mock, patch

from collector.checkpoints import collect_managed
from collector.domain import InvalidData
from collector.evaluate import CASES, evaluate, evaluation_corpus
from collector.pipeline import run
from collector.retrieval import cards, retrieve, seal_card
from collector.transport import SourceFailure, retry_after
from test_analytics import NOW, FakeStore


CONFIG = {"id": "acquisition", "kind": "ga4", "enabled": True, "property_id": "123"}
EMPTY = {"schema_version": 1, "sources": {}}


def snapshot_result():
    return {"kind": "ga4", "rows": [{"sessions": 10}], "coverage": "reported",
            "period": {"start": "2026-12-01", "end": "2026-12-20"},
            "timezone": "UTC", "limits": ["synthetic"]}


class CheckpointTests(unittest.TestCase):
    def test_cached_poll_does_not_call_provider_or_refresh_success(self):
        adapter = Mock(return_value=snapshot_result())
        with patch.dict("collector.checkpoints.ADAPTERS", {"ga4": adapter}):
            snapshots, statuses, state = collect_managed([CONFIG], NOW, EMPTY, {})
            second, second_status, later = collect_managed([CONFIG], NOW + timedelta(minutes=30), state, snapshots)
        self.assertEqual(adapter.call_count, 1)
        self.assertEqual(second_status[0]["status"], "cached")
        self.assertEqual(second["acquisition"]["collected_at"], NOW.isoformat())
        self.assertEqual(later, state)

    def test_configuration_change_invalidates_source_checkpoint(self):
        adapter = Mock(return_value=snapshot_result())
        with patch.dict("collector.checkpoints.ADAPTERS", {"ga4": adapter}):
            snapshots, _, state = collect_managed([CONFIG], NOW, EMPTY, {})
            collect_managed([{**CONFIG, "property_id": "456"}], NOW, state, snapshots)
        self.assertEqual(adapter.call_count, 2)

    def test_rate_limit_wait_is_persisted_without_immediate_retry(self):
        adapter = Mock(side_effect=SourceFailure(429, 3600))
        with patch.dict("collector.checkpoints.ADAPTERS", {"ga4": adapter}):
            snapshots, statuses, state = collect_managed([CONFIG], NOW, EMPTY, {})
            _, later_status, later = collect_managed([CONFIG], NOW + timedelta(minutes=30), state, snapshots)
        self.assertEqual(adapter.call_count, 1)
        self.assertEqual(statuses[0]["error_class"], "rate_limited")
        self.assertEqual(later_status[0]["status"], "backoff")
        self.assertEqual(later["sources"]["acquisition"]["next_due_at"], (NOW + timedelta(hours=1)).isoformat())

    def test_failed_refresh_preserves_previous_evidence_and_time(self):
        adapter = Mock(side_effect=[snapshot_result(), SourceFailure(503)])
        with patch.dict("collector.checkpoints.ADAPTERS", {"ga4": adapter}):
            snapshots, _, state = collect_managed([CONFIG], NOW, EMPTY, {})
            retained, statuses, _ = collect_managed([CONFIG], NOW + timedelta(hours=4), state, snapshots)
        self.assertEqual(retained, snapshots)
        self.assertEqual(statuses[0]["status"], "collection_failed")
        self.assertTrue(statuses[0]["retained_previous_success"])

    def test_changed_cached_snapshot_rejects_instead_of_trusting_it(self):
        with patch.dict("collector.checkpoints.ADAPTERS", {"ga4": Mock(return_value=snapshot_result())}):
            snapshots, _, state = collect_managed([CONFIG], NOW, EMPTY, {})
            snapshots["acquisition"]["rows"] = [{"sessions": 999}]
            with self.assertRaises(InvalidData):
                collect_managed([CONFIG], NOW, state, snapshots)

    def test_missing_cached_file_forces_new_read(self):
        adapter = Mock(return_value=snapshot_result())
        with patch.dict("collector.checkpoints.ADAPTERS", {"ga4": adapter}):
            _, _, state = collect_managed([CONFIG], NOW, EMPTY, {})
            _, status, _ = collect_managed([CONFIG], NOW, state, {})
        self.assertEqual(adapter.call_count, 2)
        self.assertEqual(status[0]["status"], "collected")

    def test_disabled_source_never_loads_credentials_or_calls_provider(self):
        adapter = Mock(side_effect=AssertionError("must not run"))
        with patch.dict("collector.checkpoints.ADAPTERS", {"ga4": adapter}):
            snapshots, statuses, _ = collect_managed([{**CONFIG, "enabled": False}], NOW, EMPTY, {})
        self.assertFalse(adapter.called)
        self.assertEqual(snapshots, {})
        self.assertEqual(statuses[0]["status"], "disabled")

    def test_retry_after_parses_seconds_date_and_bounds(self):
        self.assertEqual(retry_after("3600", NOW), 3600)
        self.assertEqual(retry_after("Thu, 24 Dec 2026 13:00:00 GMT", NOW), 3600)
        self.assertEqual(retry_after("9999999", NOW), 86400)
        self.assertEqual(retry_after("invalid", NOW), 0)

    def test_pipeline_promotes_checkpoint_with_data_in_one_write(self):
        store = FakeStore()
        store.files["config/sources.json"]["sources"] = [CONFIG]
        adapter = Mock(return_value=snapshot_result())
        with patch.dict("collector.checkpoints.ADAPTERS", {"ga4": adapter}):
            run(store, NOW, collection_id="11")
            run(store, NOW + timedelta(minutes=30), collection_id="12")
        self.assertEqual(adapter.call_count, 1)
        self.assertEqual(store.writes, 2)
        self.assertEqual(store.files["reports/latest.json"]["sources"][0]["status"], "cached")
        self.assertFalse(store.files["state/evolution.json"]["new_evidence"])


class RetrievalQualityTests(unittest.TestCase):
    def test_evidence_fields_are_searchable_without_title_match(self):
        response = retrieve("latency p95", evaluation_corpus(NOW), "a" * 40, now=NOW)
        self.assertEqual(response["contexts"][0]["id"], "reliability")

    def test_corrupt_context_is_rejected(self):
        documents = evaluation_corpus(NOW)
        documents[1]["evidence"]["confirmed_revenue_minor"] = 99999
        response = retrieve("receita margem", documents, "a" * 40, now=NOW)
        self.assertEqual(response["contexts"], [])
        self.assertEqual(response["diagnostics"]["rejected"]["unverified_or_changed_context"], 1)

    def test_stale_future_and_failed_source_contexts_are_excluded(self):
        for change in ({"generated_at": (NOW - timedelta(hours=49)).isoformat()},
                       {"generated_at": (NOW + timedelta(hours=1)).isoformat()},
                       {"status": "stale_after_failure"}):
            doc = evaluation_corpus(NOW)[1]
            doc = seal_card({**doc, **change})
            response = retrieve("receita margem", [doc], "a" * 40, now=NOW)
            self.assertEqual(response["contexts"], [])

    def test_topic_filter_does_not_pull_other_evidence(self):
        response = retrieve("receita margem", evaluation_corpus(NOW), "a" * 40, now=NOW, topic="seo")
        self.assertEqual(response["contexts"], [])

    def test_entire_response_fits_budget(self):
        for limit in (128, 800, 1200):
            response = retrieve("receita margem", evaluation_corpus(NOW), "a" * 40, now=NOW, max_chars=limit)
            self.assertLessEqual(len(json.dumps(response, ensure_ascii=False)), limit)

    def test_bad_scope_or_revision_does_not_produce_authoritative_citation(self):
        with self.assertRaises(ValueError):
            retrieve("receita", evaluation_corpus(NOW), "main", now=NOW)
        doc = seal_card({**evaluation_corpus(NOW)[1], "source": {"path": "../outside.json", "pointers": ["/money"]}})
        self.assertFalse(retrieve("receita", [doc], "a" * 40, now=NOW)["contexts"])

    def test_source_pointers_resolve_in_actual_pipeline_files(self):
        store = FakeStore()
        run(store, NOW)
        for doc in store.files["knowledge/contexts.json"]:
            for source in [doc["source"], *doc["source"].get("related", [])]:
                value = store.files[source["path"]]
                for pointer in source["pointers"]:
                    current = value
                    for key in pointer.strip("/").split("/"):
                        current = current[key]

    def test_synthetic_evaluation_reports_abstention_and_limits(self):
        result = evaluate(evaluation_corpus(NOW), CASES, NOW)
        self.assertEqual(result["recall_at_k"], 1)
        self.assertEqual(result["false_accepts"], 0)
        self.assertFalse(result["product_benefit_measured"])

    def test_oidc_mode_does_not_fallback_to_personal_token(self):
        root = Path(__file__).resolve().parents[1]
        for name in ("collect.yml", "monitor.yml"):
            workflow = (root / ".github/workflows" / name).read_text()
            self.assertIn("VAULT_TOKEN: ${{ steps.vault-app.outputs.token }}", workflow)
            self.assertNotIn("secrets.VAULT_TOKEN", workflow)
            self.assertNotIn("VAULT_AUTH_MODE", workflow)
            self.assertIn("github.repository_owner == 'kb-media-tech'", workflow)
            self.assertNotIn("private-key:", workflow)
            self.assertIn("github.event.repository.fork == false", workflow)
            self.assertIn("repositories: kb-creator-data", workflow)


if __name__ == "__main__":
    unittest.main()
