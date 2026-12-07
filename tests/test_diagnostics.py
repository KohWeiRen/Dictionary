"""AI provider failure paths and diagnostics; no real network calls."""
import io
import json
import os
import unittest
from contextlib import redirect_stdout
from unittest.mock import MagicMock, patch

import httpx

from test_learning import (GENERATED_DATA, IsolatedStore, ai, generated, lessons,
                           response, store)
from Custom_modules import diagnose


class AIDiagnosticsTests(IsolatedStore, unittest.TestCase):
    def client(self, results):
        client = MagicMock()
        post = client.__enter__.return_value.post
        if isinstance(results, list):
            post.side_effect = results
        elif isinstance(results, BaseException):
            post.side_effect = results
        else:
            post.return_value = results
        return patch.object(ai.httpx, "Client", return_value=client), post

    def test_provider_errors_report_status_reason_and_redact_secrets(self):
        for status, category, calls in ((400, "request", 3), (401, "auth", 1), (403, "auth", 1),
                                        (404, "model", 1), (429, "quota", 1), (503, "provider", 1)):
            result = httpx.Response(status, json={"error": {"type": "TEST_STATUS",
                "message": "Unsupported schema field; key=test-secret-api-key URL https://example.com/private"}},
                request=httpx.Request("POST", ai.OPENCODE_ENDPOINT))
            context, post = self.client([result] * calls)
            with context, self.assertLogs(ai.logger, level="ERROR") as captured:
                with self.assertRaises(ai.AIUnavailable) as error:
                    ai.generate_json("private prompt", "private answer", lessons.GeneratedLesson)
            record = json.loads(captured.records[0].getMessage())
            self.assertEqual(record["http_status"], status)
            self.assertEqual(record["category"], category)
            self.assertIn(record["ref"], str(error.exception))
            self.assertIn("TEST_STATUS", record["provider_status"])
            combined = str(error.exception) + captured.records[0].getMessage()
            for secret in ("test-secret-api-key", "https://example.com/private", "private prompt", "private answer"):
                self.assertNotIn(secret, combined)

    def test_timeout_and_connection_failure_are_distinct(self):
        for error, category in ((httpx.ReadTimeout("private URL"), "timeout"),
                                (httpx.ConnectError("private URL"), "network")):
            context, _ = self.client(error)
            with context, self.assertLogs(ai.logger, level="ERROR"):
                with self.assertRaises(ai.AIUnavailable) as raised:
                    ai.generate_json("tutor", "lesson", lessons.GeneratedLesson)
            self.assertIn(category, str(raised.exception))
            self.assertNotIn("private URL", str(raised.exception))

    def test_validation_reports_field_and_constraint_without_learner_text(self):
        data = {**GENERATED_DATA, "title": "private-content" * 20}
        context, post = self.client([response(data), response(data)])
        with context, self.assertLogs(ai.logger, level="ERROR") as captured:
            with self.assertRaises(ai.AIUnavailable) as error:
                ai.generate_json("tutor", "lesson", lessons.GeneratedLesson)
        self.assertIn("title", str(error.exception))
        self.assertNotIn("private-content", str(error.exception) + captured.records[0].getMessage())
        self.assertEqual(post.call_count, 2)

    def test_invalid_json_empty_output_and_incomplete_status_are_distinct(self):
        malformed = httpx.Response(200, content=b"not-json",
                                   request=httpx.Request("POST", ai.OPENCODE_ENDPOINT))
        empty = httpx.Response(200, json={"choices": [{"message": {"content": ""}, "finish_reason": "stop"}]},
                               request=httpx.Request("POST", ai.OPENCODE_ENDPOINT))
        for result, category in ((malformed, "response_json"),
                                 (response(GENERATED_DATA, finish="length"), "incomplete"),
                                 (empty, "empty_output")):
            context, post = self.client(result)
            with context, self.assertLogs(ai.logger, level="ERROR"):
                with self.assertRaises(ai.AIUnavailable) as error:
                    ai.generate_json("tutor", "lesson", lessons.GeneratedLesson)
            self.assertIn(category, str(error.exception))
            self.assertEqual(post.call_count, 1)

    def test_schema_strips_lengths_and_requires_all_properties(self):
        provider = ai._provider_schema(lessons.GeneratedLesson, strict=True)
        serialized = json.dumps(provider)
        self.assertNotIn('"maxLength"', serialized)
        self.assertNotIn('"minLength"', serialized)
        self.assertIn("at most 150", provider["properties"]["title"]["description"])
        self.assertEqual(provider["properties"]["vocabulary"]["maxItems"], 3)
        self.assertEqual(provider["properties"]["title"]["type"], "string")
        self.assertEqual(provider["required"], list(provider["properties"]))
        self.assertFalse(provider["additionalProperties"])

    def test_diagnostic_bypasses_lesson_cache_and_sends_no_telegram(self):
        store.save_lesson(123, store.local_today(), lessons.SpanishLesson.model_validate(
            {**GENERATED_DATA, "unit_key": "future", "focus_verb": "jugar"}).model_dump_json())
        output = io.StringIO()
        with patch.object(diagnose, "generate_json", return_value=generated()) as call, \
                redirect_stdout(output):
            self.assertEqual(diagnose.main(), 0)
        call.assert_called_once()
        self.assertIn("STORAGE OK", output.getvalue())
        self.assertIn("AI OK", output.getvalue())
        self.assertNotIn("test-secret-api-key", output.getvalue())


class ModelFallbackTests(IsolatedStore, unittest.TestCase):
    def setUp(self):
        super().setUp()
        settings = patch.dict(os.environ, {"AI_MODEL": "primary", "AI_FALLBACK_MODELS": "backup"})
        settings.start()
        self.addCleanup(settings.stop)

    def run_responses(self, results):
        client = MagicMock()
        post = client.__enter__.return_value.post
        post.side_effect = results
        return patch.object(ai.httpx, "Client", return_value=client), post

    def attempted_models(self, post):
        return [call.kwargs["json"]["model"] for call in post.call_args_list]

    def request_count(self):
        with store.database() as db:
            return db.execute("SELECT count FROM requests WHERE day=?", (store.local_today().isoformat(),)).fetchone()["count"]

    def test_overload_falls_back_and_returns_valid_lesson(self):
        context, post = self.run_responses([response({}, status=503), response(GENERATED_DATA)])
        with context, self.assertLogs(ai.logger, level="ERROR"):
            result = ai.generate_json("tutor", "lesson", lessons.GeneratedLesson)
        self.assertEqual(result.title, "At a cafe")
        self.assertEqual(self.attempted_models(post), ["primary", "backup"])
        self.assertEqual(self.request_count(), 2)

    def test_success_on_primary_uses_one_attempt(self):
        context, post = self.run_responses([response(GENERATED_DATA)])
        with context:
            self.assertEqual(ai.generate_json("tutor", "lesson", lessons.GeneratedLesson).title, "At a cafe")
        self.assertEqual(self.attempted_models(post), ["primary"])
        self.assertEqual(self.request_count(), 1)

    def test_http_200_with_invalid_lesson_does_not_end_fallback(self):
        context, post = self.run_responses([
            response({"title": "missing fields"}), response({"title": "still missing"}),
            response(GENERATED_DATA)])
        with context, self.assertLogs(ai.logger, level="ERROR"):
            self.assertEqual(ai.generate_json("tutor", "lesson", lessons.GeneratedLesson).title, "At a cafe")
        self.assertEqual(post.call_count, 3)

    def test_all_models_fail_without_looping_or_repeating(self):
        context, post = self.run_responses([response({}, status=503)] * 3)
        with patch.dict(os.environ, {"AI_FALLBACK_MODELS": "backup,third"}), context, \
                self.assertLogs(ai.logger, level="ERROR"):
            with self.assertRaises(ai.AIUnavailable) as error:
                ai.generate_json("tutor", "lesson", lessons.GeneratedLesson)
        self.assertEqual(self.attempted_models(post), ["primary", "backup", "third"])
        self.assertIn("All 3", str(error.exception))
        self.assertEqual(self.request_count(), 3)

    def test_key_quota_and_bad_request_errors_stop_without_fallback(self):
        for status in (401, 403, 429):
            context, post = self.run_responses([response({}, status=status)])
            with context, self.assertLogs(ai.logger, level="ERROR"), self.assertRaises(ai.AIUnavailable):
                ai.generate_json("tutor", "lesson", lessons.GeneratedLesson)
            self.assertEqual(post.call_count, 1)

    def test_bot_daily_cap_is_checked_for_every_fallback_attempt(self):
        context, post = self.run_responses([response({}, status=503)] * 3)
        with patch.dict(os.environ, {"AI_DAILY_LIMIT": "2", "AI_FALLBACK_MODELS": "backup,third"}), \
                context, self.assertLogs(ai.logger, level="ERROR"):
            with self.assertRaises(ai.AIUnavailable) as error:
                ai.generate_json("tutor", "lesson", lessons.GeneratedLesson)
        self.assertIn("Today's AI request limit", str(error.exception))
        self.assertEqual(post.call_count, 2)
        self.assertEqual(self.request_count(), 2)

    def test_missing_model_and_timeout_try_next_model(self):
        for first in (response({}, status=404), httpx.ReadTimeout("timeout")):
            context, post = self.run_responses([first, response(GENERATED_DATA)])
            with context, self.assertLogs(ai.logger, level="ERROR"):
                self.assertEqual(ai.generate_json("tutor", "lesson", lessons.GeneratedLesson).title, "At a cafe")
            self.assertEqual(post.call_count, 2)

    def test_configuration_deduplicates_and_limits_attempts(self):
        with patch.dict(os.environ, {"AI_FALLBACK_MODELS": "primary,backup,backup,third,fourth"}):
            self.assertEqual(ai.model_sequence(), ("primary", "backup", "third"))
        with patch.dict(os.environ, {"AI_FALLBACK_MODELS": "none"}):
            self.assertEqual(ai.model_sequence(), ("primary",))
