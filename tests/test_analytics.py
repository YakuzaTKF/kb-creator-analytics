from copy import deepcopy
from datetime import datetime, date, timezone
import hashlib
import json
import os
import unittest
from unittest.mock import patch

from collector.domain import (InvalidData, build_report, canonical, event, merge_events,
                              merge_settlements, metrics, settlement)
from collector.github_store import GitHubStore
from collector.pipeline import run
from collector.retrieval import cards, retrieve
from collector.sources import collect_sources, ga4, google_token, search_console, youtube
from collector.transport import request_json

NOW = datetime(2026, 12, 24, 12, tzinfo=timezone.utc)


def evt(key="e1", kind="visit", when="2026-12-22T12:00:00Z", **changes):
    return event({"event_id": key, "event_type": kind, "occurred_at": when,
                  "environment": "production", "source": "server", "session_id": "s1",
                  "creator_id": "c1", "link_id": "l1", **changes}, NOW)


def money(**changes):
    return {"settlement_id": "statement1", "provider_id": "network1", "creator_id": "c1", "revision": 1,
            "period_start": "2026-12-20", "period_end": "2026-12-22", "currency": "BRL",
            "net_revenue_minor": 1000, "creator_share_minor": 400, "operating_cost_minor": 100,
            "valid_impressions": 500, "status": "confirmed", **changes}


def window(events, settlements=()):
    return metrics(events, settlements, date(2026, 12, 17), date(2026, 12, 23))


class DomainTests(unittest.TestCase):
    def test_no_data_is_unknown(self):
        report = build_report([], [], NOW)
        self.assertEqual(report["status"], "awaiting_sources")
        self.assertIsNone(report["current"]["funnel"]["access_rate"])
        self.assertEqual(report["current"]["financial_by_currency"], {})

    def test_replay_is_idempotent_and_conflicts_reject(self):
        first = evt()
        self.assertEqual(merge_events([first], [first]), [first])
        with self.assertRaises(InvalidData):
            merge_events([first], [evt(kind="page_view")])

    def test_pii_extra_fields_reject_entire_event(self):
        for key in ("email", "ip", "url", "user_agent", "revenue", "name"):
            with self.subTest(key=key), self.assertRaises(InvalidData):
                evt(**{key: "private"})

    def test_bad_time_and_nonopaque_identifier(self):
        for changes in ({"occurred_at": "2026-12-22"}, {"creator_id": "mail@example.com"},
                        {"occurred_at": "2027-01-01T00:00:00Z"}):
            with self.subTest(changes=changes), self.assertRaises(InvalidData):
                evt(**changes)

    def test_test_traffic_and_client_money_are_not_revenue(self):
        report = window([evt(environment="test"), evt("e2", "ad_presented")])
        self.assertEqual(report["funnel"]["visit_sessions"], 0)
        self.assertEqual(report["financial_by_currency"], {})

    def test_ordered_session_conversion_requires_server(self):
        events = [evt(), evt("e2", "page_view", "2026-12-22T12:01:00Z"),
                  evt("e3", "access_confirmed", "2026-12-22T12:02:00Z", source="browser")]
        self.assertEqual(window(events)["funnel"]["access_sessions"], 0)
        events.append(evt("e4", "access_confirmed", "2026-12-22T12:03:00Z"))
        self.assertEqual(window(events)["funnel"]["access_rate"], 1)
        self.assertEqual(window([evt(), evt("e5", "page_view", "2026-12-22T11:00:00Z")])["funnel"]["content_rate"], 0)

    def test_attribution_cannot_switch_within_session(self):
        with self.assertRaises(InvalidData):
            window([evt(), evt("e2", "page_view", creator_id="c2")])

    def test_integer_money_and_currency_separation(self):
        result = window([], [money(), money(settlement_id="s2", currency="USD")])["financial_by_currency"]
        self.assertEqual(set(result), {"BRL", "USD"})
        self.assertEqual(result["BRL"]["margin_minor"], 500)
        self.assertIsNone(result["BRL"]["revenue_per_1000_visits_minor"])
        for bad in (True, 1.5, "1000"):
            with self.assertRaises(InvalidData):
                settlement(money(net_revenue_minor=bad), ["network1"])

    def test_only_trusted_confirmed_finance(self):
        with self.assertRaises(InvalidData):
            settlement(money(), [])
        with self.assertRaises(InvalidData):
            settlement(money(status="estimated"), ["network1"])

    def test_correction_replaces_revision_instead_of_double_count(self):
        result = merge_settlements([money()], [money(revision=2, net_revenue_minor=800)])
        result = merge_settlements(result, [money()])
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["net_revenue_minor"], 800)
        with self.assertRaises(InvalidData):
            merge_settlements([money()], [money(net_revenue_minor=900)])

    def test_partial_accounting_period_not_prorated(self):
        result = window([], [money(period_start="2026-12-01")])
        self.assertEqual(result["overlapping_statements_excluded"], 1)
        self.assertEqual(result["financial_by_currency"], {})

    def test_all_test_events_do_not_crash_freshness(self):
        report = build_report([evt(environment="test")], [], NOW, connected=True)
        self.assertIn("events_missing_or_stale", [a["code"] for a in report["alerts"]])

    def test_today_excluded_and_retention_labelled(self):
        report = build_report([evt(when="2026-12-24T00:00:00Z")], [], NOW, connected=True)
        self.assertEqual(report["current"]["funnel"]["visit_sessions"], 0)
        self.assertIn("not_lifetime_signup", report["observed_day7_retention"]["basis"])

    def test_small_sample_does_not_trigger_trend_alarm(self):
        report = build_report([evt()], [], NOW, connected=True)
        self.assertNotIn("access_rate_drop", [a["code"] for a in report["alerts"]])

    def test_latency_nearest_rank(self):
        result = window([evt(str(i), latency_ms=i, session_id="s" + str(i)) for i in range(1, 101)])
        self.assertEqual(result["latency_p95_ms"], 95)


class SourceTests(unittest.TestCase):
    @patch.dict(os.environ, {"SOURCE_ACCESS": "secret", "SOURCE_YOUTUBE": "key"})
    def test_gsc_adapter_preserves_timezone_and_semantics(self):
        def http(url, **kwargs):
            self.assertEqual(kwargs["body"]["dataState"], "final")
            self.assertNotIn("query", kwargs["body"]["dimensions"])
            return {"rows": [{"keys": ["2026-12-20", "MOBILE"], "clicks": 2, "impressions": 20, "ctr": .1, "position": 4.5}]}
        result = search_console({"site": "sc-domain:example.com", "access_token_env": "SOURCE_ACCESS"}, NOW, http)
        self.assertEqual(result["timezone"], "America/Los_Angeles")
        self.assertEqual(result["rows"][0]["clicks"], 2)
        self.assertEqual(result["coverage"], "provider_bounded")

    @patch.dict(os.environ, {"SOURCE_ACCESS": "secret"})
    def test_ga4_sampling_and_thresholds_are_partial(self):
        result = ga4({"property_id": "123", "access_token_env": "SOURCE_ACCESS"}, NOW,
                     lambda *a, **k: {"rowCount": 0, "metadata": {"timeZone": "America/Sao_Paulo", "subjectToThresholding": True}})
        self.assertEqual(result["coverage"], "partial")
        self.assertEqual(result["timezone"], "America/Sao_Paulo")

    @patch.dict(os.environ, {"SOURCE_YOUTUBE": "key"})
    def test_hidden_social_counts_remain_unknown(self):
        channel = "UC" + "a" * 22
        result = youtube({"channel_ids": [channel], "api_key_env": "SOURCE_YOUTUBE"}, NOW,
                         lambda *a, **k: {"items": [{"id": channel, "statistics": {"viewCount": "100", "hiddenSubscriberCount": True}}]})
        self.assertIsNone(result["rows"][0]["subscribers"])
        self.assertEqual(result["rows"][0]["views_lifetime"], 100)

    @patch.dict(os.environ, {"SOURCE_CID": "id", "SOURCE_CSECRET": "secret", "SOURCE_REFRESH": "refresh"})
    def test_oauth_uses_form_and_does_not_save_token(self):
        def http(url, **kwargs):
            self.assertTrue(kwargs["form"])
            return {"access_token": "transient"}
        token = google_token({"oauth": {"client_id_env": "SOURCE_CID", "client_secret_env": "SOURCE_CSECRET",
                                         "refresh_token_env": "SOURCE_REFRESH"}}, http)
        self.assertEqual(token, "transient")

    def test_missing_credentials_are_private_status_not_success(self):
        snapshots, status = collect_sources([{"id": "google", "kind": "search_console", "enabled": True,
                                             "site": "sc-domain:example.com", "access_token_env": "SOURCE_MISSING"}], NOW)
        self.assertEqual(snapshots, {})
        self.assertEqual(status[0]["status"], "collection_failed")
        self.assertNotIn("secret", canonical(status))

    def test_unapproved_network_destination_rejected_before_io(self):
        for url in ("http://api.github.com/", "https://api.github.com.evil.test/", "https://user:secret@api.github.com/",
                    "https://127.0.0.1/", "https://api.github.com:444/"):
            with self.subTest(url=url), self.assertRaises(InvalidData):
                request_json(url, allowed_hosts=("api.github.com",), resolve=False)


class FakeStore:
    def __init__(self):
        self.head = "a" * 40
        self.files = {
            "config/sources.json": {"schema_version": 1, "event_collection_enabled": False,
                                    "trusted_revenue_providers": [], "sources": [], "exporters": []},
            "state/manifest.json": {"schema_version": 1, "event_files": [], "settlement_file": "state/settlements.json"},
            "state/settlements.json": [], "inbox/batches.json": {"schema_version": 1, "files": []},
            "state/integrity.json": {"algorithm": "sha256", "ledger_digest": hashlib.sha256(canonical({"events": [], "settlements": []}).encode()).hexdigest()},
            "state/evolution.json": {"schema_version": 1, "history": [], "fronts": {}},
            "feedback/inputs.json": {"schema_version": 1, "events": []},
        }
        self.writes = 0

    def read(self, path):
        return deepcopy(self.files[path])

    def read_optional(self, path, default):
        return deepcopy(self.files.get(path, default))

    def write(self, files):
        self.files.update(deepcopy(files))
        self.writes += 1
        self.head = "b" * 40


class PipelineTests(unittest.TestCase):
    def test_empty_bootstrap_is_saved_as_awaiting_sources(self):
        store = FakeStore()
        result = run(store, NOW)
        self.assertEqual(result["business_status"], "awaiting_sources")
        self.assertEqual(store.writes, 1)
        self.assertEqual(store.files["reports/latest.json"]["collection_status"], "no_external_sources")

    def test_end_to_end_replay_and_retrieval_with_revision(self):
        store = FakeStore()
        store.files["inbox/batches.json"]["files"] = ["inbox/batch1.json"]
        store.files["inbox/batch1.json"] = {"schema_version": 1, "events": [evt(), evt("e2", "page_view")], "settlements": []}
        run(store, NOW)
        run(store, NOW)
        self.assertEqual(store.files["reports/latest.json"]["current"]["event_counts"]["page_view"], 1)
        response = retrieve("receita margem anúncios", store.files["knowledge/contexts.json"], store.head, now=NOW)
        self.assertEqual(response["contexts"][0]["id"], "revenue")
        self.assertEqual(response["contexts"][0]["source_revision"], store.head)

    def test_invalid_input_does_not_promote_any_output(self):
        store = FakeStore()
        store.files["inbox/batches.json"]["files"] = ["inbox/batch1.json"]
        store.files["inbox/batch1.json"] = {"schema_version": 1, "events": [{**evt(), "email": "private"}], "settlements": []}
        with self.assertRaises(InvalidData):
            run(store, NOW)
        self.assertEqual(store.writes, 0)

    def test_integrity_failure_blocks_promotion(self):
        store = FakeStore()
        store.files["state/integrity.json"]["ledger_digest"] = "wrong"
        with self.assertRaises(InvalidData):
            run(store, NOW)
        self.assertEqual(store.writes, 0)

    def test_changed_session_attribution_across_days_rejected(self):
        store = FakeStore()
        store.files["inbox/batches.json"]["files"] = ["inbox/batch1.json"]
        store.files["inbox/batch1.json"] = {"schema_version": 1, "events": [evt(), evt("e2", when="2026-12-23T00:00:00Z", creator_id="other")], "settlements": []}
        with self.assertRaises(InvalidData):
            run(store, NOW)

    def test_public_vault_is_rejected(self):
        for visible in (False, True):
            def http(*args, **kwargs):
                return {"private": visible, "visibility": "public", "default_branch": "main"}
            with self.assertRaises(InvalidData):
                GitHubStore("owner/repo", "token", http).open()

    def test_no_evidence_does_not_invent_answer(self):
        result = retrieve("astronomia", cards(build_report([], [], NOW)), "a" * 40, now=NOW)
        self.assertEqual(result["status"], "no_matching_evidence")
        self.assertEqual(result["contexts"], [])

    def test_query_cannot_print_private_context_in_actions(self):
        from collector.cli import main
        with patch.dict(os.environ, {"GITHUB_ACTIONS": "true"}), patch("sys.argv", ["cli", "query", "--private-output"]):
            self.assertEqual(main(), 2)

    def test_identical_poll_does_not_claim_new_learning(self):
        store = FakeStore()
        run(store, NOW, collection_id="1")
        run(store, NOW, collection_id="2")
        state = store.files["state/evolution.json"]
        self.assertFalse(state["new_evidence"])
        self.assertEqual(len(state["history"]), 1)
        self.assertEqual(state["fronts"]["seo"]["missing_days"], 1)
        self.assertFalse(state["automatic_product_changes"])

    def test_feedback_requires_a_revision_and_linked_evidence(self):
        from collector.evolution import validate_feedback
        invalid = {"schema_version": 1, "events": [{"id": "f1", "front": "seo", "source_revision": "main",
                    "outcome": "helpful", "evidence_url": "https://example.com", "observed_at": NOW.isoformat()}]}
        with self.assertRaises(InvalidData):
            validate_feedback(invalid)


if __name__ == "__main__":
    unittest.main()
