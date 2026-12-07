"""Offline regression coverage for the Telegram/AI Spanish tutor."""
import datetime
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

TEST_ENV = {
    "AI_PROVIDER": "opencode", "OPENCODE_API_KEY": "test-secret-api-key",
    "AI_API_KEY": "", "OPENAI_API_KEY": "", "AI_MODEL": "deepseek-v4.1-flash",
    "AI_FALLBACK_MODELS": "none", "AI_BASE_URL": "",
    "GEMINI_MODEL": "gemini-3.8-flash", "GEMINI_FALLBACK_MODELS": "none", "GEMINI_API_KEY": "",
    "DATABASE_URL": "", "RENDER": "", "REQUIRE_DATABASE": "false", "GITHUB_ACTIONS": "",
    "TELEGRAM_API_KEY": "123:test-token", "BOT_OWNER_ID": "123",
    "MERRIAM_WEBSTER_DICT_API": "test", "MERRIAM_WEBSTER_SPANISH_DICT_API": "test",
    "WEBHOOK_SECRET": "test-secret", "AI_DAILY_LIMIT": "20",
    "SPANISH_LEVEL": "A1", "LEARNING_START_DATE": "2026-10-07",
}
with patch.dict(os.environ, TEST_ENV):
    import app
    import run_bot
    import get_random_word_daily as daily
    from Custom_modules import ai_client as ai, dictionary_api_v2 as dictionary
    from Custom_modules import drills, learning_store as store, spanish_audio
    from Custom_modules import spanish_lessons as lessons, bot_commands as commands
    from Custom_modules.conjugator import check_answer, conjugate
    from Custom_modules.curriculum import unit_by_key
    from Custom_modules.english_vocabulary import WORDS

TODAY = datetime.date(2026, 10, 7)
LESSON_DATA = {
    "title": "At a cafe", "level": "A1",
    "mission": "Order a drink and say what you are going to do next.",
    "vocabulary": [
        {"spanish": "un cafe", "english": "a coffee", "form": "noun", "use": "Use un for a masculine singular noun."},
        {"spanish": "por favor", "english": "please", "form": "phrase", "use": "Add it to any request."},
        {"spanish": "pedir", "english": "to order", "form": "infinitive", "use": "Use after quiero, voy a or puedo."},
    ],
    "examples": [
        {"spanish": "Voy a pedir un cafe.", "english": "I am going to order a coffee.", "frame": "ir + a + infinitive"},
        {"spanish": "Quiero pedir un cafe.", "english": "I want to order a coffee.", "frame": "querer + infinitive"},
        {"spanish": "Pido un cafe.", "english": "I order a coffee.", "frame": "present main verb"},
    ],
    "dialogue": [
        {"spanish": "Que vas a pedir?", "english": "What are you going to order?", "tense": "future"},
        {"spanish": "Voy a pedir un cafe.", "english": "I am going to order a coffee.", "tense": "future"},
        {"spanish": "Ayer pedi te.", "english": "Yesterday I ordered tea.", "tense": "past (preterite)"},
    ],
    "mistake": "Do not say voy a pido; say voy a pedir.",
    "exercise": "Translate: I am going to order a coffee.",
    "answer": "Voy a pedir un cafe.",
    "speaking": "Say what you are going to order today.",
    "win": "You can now order a drink and make a plan.",
    "unit_key": "future", "focus_verb": "jugar",
}
GENERATED_DATA = {key: value for key, value in LESSON_DATA.items() if key not in ("unit_key", "focus_verb")}
REPLY_DATA = {
    "reply_es": "Claro.", "translation_en": "Of course.",
    "correction_es": "Quiero un cafe.",
    "explanation_en": "Use quiero, not quero.",
    "form_note": "querer + infinitive",
    "tense_tip": "Ayer quise un cafe. - Yesterday I wanted a coffee.",
    "follow_up_es": "Quieres agua?", "follow_up_en": "Do you want water?",
}


def lesson():
    return lessons.SpanishLesson.model_validate(LESSON_DATA)


def generated():
    return lessons.GeneratedLesson.model_validate(GENERATED_DATA)


def entry(word, lang, audio=None):
    return {"meta": {"id": word, "lang": lang, "offensive": False},
            "hwi": {"hw": word, "prs": [{"sound": {"audio": audio}}] if audio else []},
            "fl": "noun", "shortdef": ["a teaching example"]}


def response(payload, status=200, finish="stop"):
    import httpx
    if status >= 400:
        body = {"error": {"type": "test_error", "message": "test failure"}}
    else:
        body = {"choices": [{"message": {"content": json.dumps(payload)}, "finish_reason": finish}]}
    return httpx.Response(status, json=body, request=httpx.Request("POST", ai.OPENCODE_ENDPOINT))


def raw_response(content, status=200):
    import httpx
    body = {"choices": [{"message": {"content": content}, "finish_reason": "stop"}]}
    return httpx.Response(status, json=body, request=httpx.Request("POST", ai.OPENCODE_ENDPOINT))


class IsolatedStore:
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        settings = {**TEST_ENV, "BOT_DATA_DIR": directory.name}
        environment = patch.dict(os.environ, settings)
        environment.start()
        self.addCleanup(environment.stop)
        clock = patch.object(store, "local_today", return_value=TODAY)
        clock.start()
        self.addCleanup(clock.stop)
        spanish_audio.synthesize_spanish.cache_clear()
        self.addCleanup(spanish_audio.synthesize_spanish.cache_clear)


class DictionaryTests(IsolatedStore, unittest.TestCase):
    def test_audio_locales_and_special_directories(self):
        self.assertEqual(dictionary._mw_audio_url("neces04sp", "es"), "https://media.merriam-webster.com/audio/prons/es/me/mp3/n/neces04sp.mp3")
        self.assertIn("/en/us/mp3/n/", dictionary._mw_audio_url("nuance01"))
        for filename, directory in (("bix123", "bix"), ("gg123", "gg"), ("3d000001", "number")):
            self.assertIn(f"/{directory}/{filename}.mp3", dictionary._mw_audio_url(filename, "es"))

    def test_spanish_formatter_skips_english_entry(self):
        output = dictionary.format_mw_entries([entry("media", "en", "media001"), entry("media", "es", "media01sp")], language="es")
        self.assertIn("/es/me/mp3/m/media01sp.mp3", output)
        self.assertNotIn("media001.mp3", output)

    def test_english_only_results_not_taught_as_spanish(self):
        data = [entry("natural", "en")]
        self.assertFalse(dictionary.mw_has_definition(data, "es"))
        self.assertIn("No Spanish entry", dictionary.format_mw_entries(data, language="es"))
        self.assertEqual(dictionary.mw_entries_for_language(["casa", "cosa"], "es"), ["casa", "cosa"])

    def test_fetch_filters_bilingual_response(self):
        result = MagicMock()
        result.json.return_value = [entry("natural", "en"), entry("natural", "es")]
        client = MagicMock()
        client.__enter__.return_value.get.return_value = result
        with patch.object(dictionary.httpx, "Client", return_value=client):
            data = dictionary.fetch_mw_spanish_json("natural")
        self.assertEqual([item["meta"]["lang"] for item in data], ["es"])

    def test_audio_in_later_pronunciation(self):
        data = [entry("hola", "es")]
        data[0]["hwi"]["prs"] = [{"mw": "ola"}, {"sound": {"audio": "hola001sp"}}]
        self.assertIn("hola001sp.mp3", dictionary.mw_audio_url(data, "es"))

    def test_english_rotation_stable_and_useful(self):
        with patch.object(daily, "fetch_mw_english_json", return_value=[]):
            selected = [daily.english_word_block(day)[0] for day in range(1, len(WORDS) + 1)]
            self.assertEqual(len(selected), len(set(selected)))
            self.assertEqual(daily.english_word_block(1), daily.english_word_block(1))
        self.assertFalse({"rosy", "fiddle", "phenotype", "phytoplankton"} & set(selected))

    def test_english_outage_preserves_word_and_examples(self):
        with patch.object(daily, "fetch_mw_english_json", side_effect=OSError("offline")):
            word, output = daily.english_word_block(1)
        self.assertEqual(word, "reticent")
        self.assertIn(WORDS[0].examples[0], output)

    def test_wrong_english_headword_cannot_attach_audio(self):
        with patch.object(daily, "fetch_mw_english_json", return_value=[entry("retire", "en", "retire01")]):
            self.assertNotIn("retire01.mp3", daily.english_word_block(1)[1])


class AIIntegrationTests(IsolatedStore, unittest.TestCase):
    def mock_client(self, result):
        client = MagicMock()
        client.__enter__.return_value.post.return_value = result
        return client

    def test_openai_compatible_request_format_and_headers(self):
        client = self.mock_client(response(GENERATED_DATA))
        with patch.object(ai.httpx, "Client", return_value=client):
            result = ai.generate_json("tutor", "lesson", lessons.GeneratedLesson)
        self.assertEqual(result.title, "At a cafe")
        call = client.__enter__.return_value.post.call_args
        self.assertEqual(call.args[0], ai.OPENCODE_ENDPOINT)
        self.assertNotIn("test-secret-api-key", call.args[0])
        self.assertEqual(call.kwargs["headers"]["Authorization"], "Bearer test-secret-api-key")
        self.assertIn("x-opencode-session", call.kwargs["headers"])
        self.assertEqual(call.kwargs["json"]["model"], "deepseek-v4.1-flash")
        self.assertEqual(call.kwargs["json"]["response_format"]["type"], "json_schema")
        self.assertTrue(call.kwargs["json"]["response_format"]["json_schema"]["strict"])

    def test_json_schema_rejection_falls_back_to_json_object(self):
        client = MagicMock()
        post = client.__enter__.return_value.post
        post.side_effect = [response({}, status=400), response(GENERATED_DATA)]
        with patch.object(ai.httpx, "Client", return_value=client):
            self.assertEqual(ai.generate_json("tutor", "lesson", lessons.GeneratedLesson).title, "At a cafe")
        self.assertEqual(post.call_count, 2)
        self.assertEqual(post.call_args_list[1].kwargs["json"]["response_format"]["type"], "json_object")
        self.assertIn("schema", post.call_args_list[1].kwargs["json"]["messages"][1]["content"])

    def test_validation_repair_returns_valid_lesson(self):
        client = MagicMock()
        post = client.__enter__.return_value.post
        post.side_effect = [response({"title": "missing fields"}), response(GENERATED_DATA)]
        with patch.object(ai.httpx, "Client", return_value=client):
            self.assertEqual(ai.generate_json("tutor", "lesson", lessons.GeneratedLesson).title, "At a cafe")
        self.assertEqual(post.call_count, 2)
        self.assertIn("failed validation", post.call_args_list[1].kwargs["json"]["messages"][1]["content"])

    def test_validation_failure_after_repair_is_safe(self):
        client = MagicMock()
        post = client.__enter__.return_value.post
        post.side_effect = [response({"title": "missing fields"}), response({"title": "still missing"})]
        with patch.object(ai.httpx, "Client", return_value=client), self.assertLogs(ai.logger, level="ERROR"):
            with self.assertRaises(ai.AIUnavailable) as error:
                ai.generate_json("tutor", "lesson", lessons.GeneratedLesson)
        self.assertIn("invalid", str(error.exception).lower())
        self.assertNotIn("missing fields", str(error.exception))

    def test_quota_error_is_safe_and_not_retried(self):
        client = self.mock_client(response({}, status=429))
        with patch.object(ai.httpx, "Client", return_value=client), self.assertRaises(ai.AIUnavailable) as error:
            ai.generate_json("tutor", "lesson", lessons.GeneratedLesson)
        self.assertIn("quota", str(error.exception))
        client.__enter__.return_value.post.assert_called_once()
        self.assertNotIn("test-secret-api-key", str(error.exception))

    def test_missing_key_does_not_call_api_or_consume_budget(self):
        with patch.dict(os.environ, {"OPENCODE_API_KEY": "", "AI_API_KEY": "", "AI_PROVIDER": "opencode"}), \
                patch.object(ai.httpx, "Client") as client, patch.object(store, "reserve_request") as reserve:
            with self.assertRaises(ai.AIUnavailable):
                ai.generate_json("tutor", "lesson", lessons.GeneratedLesson)
        client.assert_not_called()
        reserve.assert_not_called()

    def test_incomplete_and_empty_output_are_rejected(self):
        import httpx
        malformed = httpx.Response(200, content=b"not-json",
                                   request=httpx.Request("POST", ai.OPENCODE_ENDPOINT))
        for result in (response(GENERATED_DATA, finish="length"), raw_response(""), malformed):
            client = self.mock_client(result)
            with patch.object(ai.httpx, "Client", return_value=client), self.assertRaises(ai.AIUnavailable):
                ai.generate_json("tutor", "lesson", lessons.GeneratedLesson)
            client.__enter__.return_value.post.assert_called_once()

    def test_fallback_model_after_service_error(self):
        client = MagicMock()
        post = client.__enter__.return_value.post
        post.side_effect = [response({}, status=503), response(GENERATED_DATA)]
        with patch.dict(os.environ, {"AI_MODEL": "primary", "AI_FALLBACK_MODELS": "backup"}), \
                patch.object(ai.httpx, "Client", return_value=client):
            with self.assertLogs(ai.logger, level="WARNING"):
                self.assertEqual(ai.generate_json("tutor", "lesson", lessons.GeneratedLesson).title, "At a cafe")
        self.assertEqual([call.kwargs["json"]["model"] for call in post.call_args_list], ["primary", "backup"])

    def test_gemini_backend_still_supports_voice(self):
        import httpx
        body = {"status": "completed", "steps": [{"type": "model_output", "content": [
            {"type": "text", "text": json.dumps(REPLY_DATA)}]}]}
        result = httpx.Response(200, json=body, request=httpx.Request("POST", ai.GEMINI_ENDPOINT))
        client = self.mock_client(result)
        with patch.dict(os.environ, {"AI_PROVIDER": "gemini", "GEMINI_API_KEY": "test-gemini-key"}), \
                patch.object(ai.httpx, "Client", return_value=client):
            reply = ai.generate_json("tutor", "voice", lessons.TutorReply, audio=(b"ogg", "audio/ogg"), provider="gemini")
        self.assertEqual(reply.reply_es, "Claro.")
        self.assertEqual(client.__enter__.return_value.post.call_args.kwargs["headers"]["x-goog-api-key"], "test-gemini-key")

    def test_once_daily_cache_survives_new_connection(self):
        with patch.object(lessons, "generate_json", return_value=generated()) as generate:
            first = lessons.lesson_for_date(123)
            second = lessons.lesson_for_date(123)
        self.assertEqual(first, second)
        generate.assert_called_once()
        self.assertEqual(lessons.load_lesson(store.cached_lesson(123, TODAY)), first)

    def test_new_lesson_uses_previous_vocabulary_and_practice(self):
        store.save_lesson(123, TODAY - datetime.timedelta(days=1), lesson().model_dump_json())
        store.add_exchange(123, "Quero cafe", "Use quiero")
        with patch.object(lessons, "generate_json", return_value=generated()) as generate:
            lessons.lesson_for_date(123)
        prompt = generate.call_args.args[1]
        self.assertIn("un cafe", prompt)
        self.assertIn("Quero cafe", prompt)
        self.assertIn('"key": "present"', prompt)
        self.assertIn("comer", prompt)
        self.assertIn("form_lab", prompt)

    def test_past_replay_does_not_generate_and_missing_date_is_clear(self):
        past = TODAY - datetime.timedelta(days=1)
        with patch.object(lessons, "generate_json") as generate:
            with self.assertRaises(ai.AIUnavailable):
                lessons.lesson_for_date(123, past)
            store.save_lesson(123, past, lesson().model_dump_json())
            self.assertEqual(lessons.lesson_for_date(123, past), lesson())
        generate.assert_not_called()

    def test_generation_failure_releases_lock_and_does_not_cache(self):
        with patch.object(lessons, "generate_json", side_effect=ai.AIUnavailable("offline")):
            with self.assertRaises(ai.AIUnavailable):
                lessons.lesson_for_date(123)
        self.assertIsNone(store.cached_lesson(123, TODAY))
        self.assertTrue(store.claim_lesson(123, TODAY))

    def test_simultaneous_generation_claim_does_not_duplicate_api_call(self):
        store.claim_lesson(123, TODAY)
        with patch.object(lessons, "generate_json") as generate:
            with self.assertRaises(ai.AIUnavailable):
                lessons.lesson_for_date(123)
        generate.assert_not_called()

    def test_global_daily_cap_and_next_day_reset(self):
        with patch.dict(os.environ, {"AI_DAILY_LIMIT": "2"}):
            store.reserve_request(TODAY)
            store.reserve_request(TODAY)
            with self.assertRaises(ai.AIUnavailable):
                store.reserve_request(TODAY)
            store.reserve_request(TODAY + datetime.timedelta(days=1))

    def test_concurrent_requests_respect_global_cap(self):
        from concurrent.futures import ThreadPoolExecutor
        def reserve(_):
            try:
                store.reserve_request(TODAY)
                return True
            except ai.AIUnavailable:
                return False
        with patch.dict(os.environ, {"AI_DAILY_LIMIT": "2"}), ThreadPoolExecutor(max_workers=4) as pool:
            accepted = list(pool.map(reserve, range(8)))
        self.assertEqual(sum(accepted), 2)

    def test_saved_lesson_available_without_key(self):
        store.save_lesson(123, TODAY, lesson().model_dump_json())
        with patch.dict(os.environ, {"OPENCODE_API_KEY": "", "AI_API_KEY": "", "GEMINI_API_KEY": ""}), \
                patch.object(lessons, "generate_json") as generate:
            self.assertEqual(lessons.lesson_for_date(123), lesson())
        generate.assert_not_called()

    def test_level_persists_and_changes_tutor_context(self):
        store.set_level(123, "A2")
        data = {**LESSON_DATA, "level": "A2"}
        with patch.object(lessons, "generate_json", return_value=lessons.GeneratedLesson.model_validate(
                {k: v for k, v in data.items() if k not in ("unit_key", "focus_verb")})) as generate:
            lessons.lesson_for_date(123)
        self.assertIn('"level": "A2"', generate.call_args.args[1])
        self.assertEqual(store.get_level(123), "A2")

    def test_conversational_reply_allows_a_natural_sentence(self):
        long_reply = ("Quiero estudiar español y descansar un poco. " * 5).strip()
        reply = lessons.TutorReply.model_validate({**REPLY_DATA, "reply_es": long_reply})
        self.assertEqual(reply.reply_es, long_reply)
        self.assertGreater(len(reply.reply_es), 150)

    def test_practice_start_uses_focus_not_correct(self):
        reply = lessons.TutorReply.model_validate({**REPLY_DATA, "correction_es": "",
                                                   "explanation_en": "Focus: quiero + infinitive."})
        output = lessons.format_reply(reply, start=True)
        self.assertNotIn("✅ Correct", output)
        self.assertIn("Focus: quiero + infinitive.", output)
        self.assertIn("Form tip", output)
        self.assertIn("Tense shift", output)

    def test_practice_correction_persists_bounded_context(self):
        reply = lessons.TutorReply.model_validate(REPLY_DATA)
        with patch.object(lessons, "generate_json", return_value=reply) as generate:
            for i in range(8):
                lessons.practice_reply(123, f"Quero cafe {i}")
        history = store.conversation(123)
        self.assertEqual(len(history), 12)
        self.assertEqual(history[-2]["text"], "Quero cafe 7")
        self.assertIn("Quiero", history[-1]["text"])
        prompt = generate.call_args.args[1]
        self.assertIn("form_note", prompt)
        self.assertIn("smallest real error", prompt)
        store.reset_conversation(123)
        self.assertEqual(store.conversation(123), [])

    def test_model_answer_separate_from_initial_lesson(self):
        store.save_lesson(123, TODAY, lesson().model_dump_json())
        output = lessons.format_lesson(lesson(), TODAY, 123)
        self.assertNotIn("Model answer", output)
        self.assertIn("/answer 2026-10-07", output)
        self.assertIn(lesson().answer, lessons.format_answer(lesson()))

    def test_rich_lesson_shows_form_lab_tense_table_and_bridges(self):
        store.save_lesson(123, TODAY, lesson().model_dump_json())
        output = lessons.format_lesson(lesson(), TODAY, 123)
        for expected in ("WHY IT WORKS", "English:", "Mandarin:", "FORM LAB — jugar",
                         "TENSE TABLE — jugar", "juego", "jugué", "voy a jugar",
                         "WATCH OUT", "YOUR TURN", "/drill", "/grammar"):
            self.assertIn(expected, output)

    def test_legacy_saved_lesson_still_replays(self):
        legacy = {"title": "At a cafe", "level": "A1",
                  "vocabulary": [{"spanish": "un cafe", "english": "a coffee"},
                                 {"spanish": "por favor", "english": "please"}],
                  "grammar": "Use quiero plus a noun.",
                  "dialogue": [{"spanish": "Quiero un cafe.", "english": "I want a coffee."},
                               {"spanish": "Claro.", "english": "Of course."}],
                  "mistake": "Say quiero, not quero.", "exercise": "Ask for a coffee.",
                  "answer": "Quiero un cafe, por favor.", "speaking": "Repeat."}
        store.save_lesson(123, TODAY, json.dumps(legacy))
        loaded = lessons.lesson_for_date(123)
        output = lessons.format_lesson(loaded, TODAY, 123)
        self.assertIn("Use quiero plus a noun.", output)
        self.assertIn("Short conversation", output)

    def test_voice_uses_inline_ogg_and_saves_transcript_only(self):
        voice_reply = lessons.VoiceTutorReply.model_validate({**REPLY_DATA, "transcript_es": "Quero cafe"})
        with patch.object(lessons, "generate_json", return_value=voice_reply) as generate:
            result = lessons.practice_voice(123, b"fake-ogg-audio")
        self.assertEqual(generate.call_args.kwargs["audio"], (b"fake-ogg-audio", "audio/ogg"))
        self.assertEqual(store.conversation(123)[0]["text"], "Quero cafe")
        self.assertIn("I heard: Quero cafe", lessons.format_reply(result))
        self.assertFalse(list(store.data_directory().glob("*.ogg")))

    def test_voice_size_checked_before_ai(self):
        with patch.object(lessons, "generate_json") as generate:
            for content in (b"", b"x" * 2_000_001):
                with self.assertRaises(ai.AIUnavailable):
                    lessons.practice_voice(123, content)
        generate.assert_not_called()

    def test_daily_outage_still_has_english_and_honest_cached_review(self):
        past = TODAY - datetime.timedelta(days=1)
        store.save_lesson(123, past, lesson().model_dump_json())
        with patch.object(daily, "fetch_mw_english_json", return_value=[]), \
                patch.object(daily, "lesson_for_date", side_effect=ai.AIUnavailable("quota exhausted")):
            bundle = daily.build_daily_bundle(TODAY, 123)
        self.assertIn("reticent", bundle.text)
        self.assertIn("quota exhausted", bundle.text)
        self.assertIn("06 Oct 2026", bundle.text)
        self.assertEqual(bundle.speech, lesson().audio_text)


class LocalReferenceAndDrillTests(IsolatedStore, unittest.TestCase):
    def test_conjugation_engine_core_forms(self):
        self.assertEqual(conjugate("jugar", "present")[0], "juego")
        self.assertEqual(conjugate("jugar", "preterite")[0], "jugué")
        self.assertEqual(conjugate("tener", "preterite")[0], "tuve")
        self.assertEqual(conjugate("ir", "imperfect")[0], "iba")
        self.assertEqual(conjugate("hablar", "future")[1], "vas a hablar")
        self.assertEqual(conjugate("hacer", "perfect")[2], "ha hecho")
        self.assertEqual(conjugate("comer", "preterite")[0], "comí")
        self.assertEqual(conjugate("vivir", "imperfect")[3], "vivíamos")

    def test_drill_answers_are_checked_locally_with_accent_warning(self):
        self.assertEqual(check_answer("jugué", "jugué"), (True, "✅ Correct."))
        correct, message = check_answer("jugué", "jugue")
        self.assertTrue(correct)
        self.assertIn("accent", message)
        self.assertFalse(check_answer("jugué", "jugaba")[0])

    def test_drill_progress_and_stats(self):
        text = drills.start_drill(123, "A1", "present")
        self.assertIn("Drill 1/5", text)
        for _ in range(drills.QUESTIONS_PER_DRILL):
            state = json.loads(store.pending_drill(123))
            answer = state["drill"]["answer"]
            feedback = drills.answer_drill(123, "A1", answer)
            self.assertIn("✅", feedback)
        self.assertIn("Drill complete", feedback)
        self.assertIsNone(store.pending_drill(123))
        stats = store.progress_summary(123)
        self.assertEqual(stats["drill_asked"], 5)
        self.assertEqual(stats["drill_correct"], 5)

    def test_drill_can_be_started_and_answered_through_dispatch(self):
        import asyncio
        with patch.object(commands, "practice_reply") as ai_reply, \
                patch.object(commands, "_send_async", new_callable=AsyncMock) as send:
            asyncio.run(commands.dispatch_text(123, "/drill choose"))
            state = json.loads(store.pending_drill(123))
            asyncio.run(commands.dispatch_text(123, state["drill"]["answer"]))
        ai_reply.assert_not_called()
        self.assertIn("Drill", send.call_args_list[0].args[0])
        self.assertIn("✅", send.call_args_list[1].args[0])
        self.assertIsNotNone(store.pending_drill(123))

    def test_stop_clears_drill(self):
        drills.start_drill(123, "A1", "present")
        self.assertIsNotNone(store.pending_drill(123))
        store.clear_drill(123)
        self.assertIsNone(store.pending_drill(123))

    def test_grammar_and_conjugation_cards_do_not_call_ai(self):
        with patch.object(lessons, "generate_json") as generate:
            grammar = commands.grammar_card(123, "future")
            conjugation = commands.conjugation_card("jugar past")
        generate.assert_not_called()
        self.assertIn("WHY IT WORKS", grammar)
        self.assertIn("voy a jugar", grammar)
        self.assertIn("jugué", conjugation)
        self.assertIn("PAST (PRETÉRITO)", conjugation)

    def test_progress_reports_streak_and_wins(self):
        store.save_lesson(123, TODAY - datetime.timedelta(days=1), lesson().model_dump_json())
        store.save_lesson(123, TODAY, lesson().model_dump_json())
        output = lessons.format_progress(123)
        self.assertIn("2-day streak", output)
        self.assertIn("You can now order a drink", output)
        self.assertIn("Unit", output)


class DeliveryTests(IsolatedStore, unittest.IsolatedAsyncioTestCase):
    async def test_send_chunks_under_telegram_limit(self):
        from Custom_modules import telegram_bot
        bot = AsyncMock()
        bot.__aenter__.return_value = bot
        with patch.object(telegram_bot, "Bot", return_value=bot):
            await telegram_bot._send_async("x" * 5000, 123)
        self.assertEqual([len(call.kwargs["text"]) for call in bot.send_message.call_args_list], [4096, 904])

    async def test_normal_and_slow_audio_uploads(self):
        from Custom_modules import telegram_bot
        bot = AsyncMock()
        bot.__aenter__.return_value = bot
        with patch.object(telegram_bot, "Bot", return_value=bot), patch.object(spanish_audio, "synthesize_spanish", return_value=b"mp3") as synth:
            await telegram_bot.send_spanish_audio("Hola.", 123)
        self.assertEqual([call.args[1] for call in synth.call_args_list], [False, True])
        self.assertEqual(bot.send_audio.await_count, 2)

    async def test_audio_failure_gives_retry(self):
        from Custom_modules import telegram_bot
        bot = AsyncMock()
        bot.__aenter__.return_value = bot
        with patch.object(telegram_bot, "Bot", return_value=bot), patch.object(spanish_audio, "synthesize_spanish", side_effect=OSError("offline")):
            await telegram_bot.send_spanish_audio("Hola.", 123)
        bot.send_audio.assert_not_called()
        self.assertIn("/listen", bot.send_message.call_args.kwargs["text"])

    async def test_daily_sends_cached_bundle_audio_after_text(self):
        events = []
        async def text(value, chat):
            events.append("text")
        async def audio(value, chat):
            events.append("audio")
            self.assertEqual(value, lesson().audio_text)
        with patch.object(daily, "build_daily_bundle", return_value=daily.DailyPractice("lesson", lesson().audio_text)), patch.object(daily, "_send_async", side_effect=text), patch.object(daily, "send_spanish_audio", side_effect=audio):
            await daily.send_daily(TODAY)
        self.assertEqual(events, ["text", "audio"])

    async def test_lesson_replay_and_answer_do_not_generate_new_content(self):
        store.save_lesson(123, TODAY, lesson().model_dump_json())
        with patch.object(commands, "_send_async", new_callable=AsyncMock) as send, patch.object(commands, "send_spanish_audio", new_callable=AsyncMock) as audio, patch.object(lessons, "generate_json") as generate:
            await commands.dispatch_text(123, "/lesson@DictionaryBot 2026-10-07")
            audio.assert_awaited_once_with(lesson().audio_text, 123)
            audio.reset_mock()
            await commands.dispatch_text(123, "/answer")
            self.assertIn(lesson().answer, send.call_args.args[0])
            audio.assert_not_called()
        generate.assert_not_called()

    async def test_free_text_corrects_and_continues_in_owner_chat(self):
        with patch.object(commands, "_send_async", new_callable=AsyncMock) as send, patch.object(commands, "send_spanish_audio", new_callable=AsyncMock), patch.object(commands, "practice_reply", return_value=lessons.TutorReply.model_validate(REPLY_DATA)) as reply:
            await commands.dispatch_text(123, "Quero cafe")
        reply.assert_called_once_with(123, "Quero cafe", False)
        self.assertIn("Try: Quiero", send.call_args.args[0])
        self.assertIn("Tense shift", send.call_args.args[0])

    async def test_other_chat_cannot_consume_ai_quota(self):
        with patch.object(commands, "_send_async", new_callable=AsyncMock), patch.object(commands, "practice_reply") as reply, patch.object(commands, "lesson_for_date") as generate:
            await commands.dispatch_text(456, "/practice cafe")
            await commands.dispatch_text(456, "/lesson")
        reply.assert_not_called()
        generate.assert_not_called()

    async def test_invalid_date_and_long_audio_are_explained(self):
        with patch.object(commands, "_send_async", new_callable=AsyncMock) as send, patch.object(commands, "send_spanish_audio", new_callable=AsyncMock) as audio:
            await commands.dispatch_text(123, "/lesson 8")
            self.assertIn("YYYY-MM-DD", send.call_args.args[0])
            await commands.dispatch_text(123, "/listen " + "x" * 601)
            self.assertIn("600", send.call_args.args[0])
        audio.assert_not_called()

    async def test_pi_polling_uses_shared_handler(self):
        update = MagicMock()
        update.effective_chat.id = 123
        update.effective_chat.type = "private"
        update.effective_message.text = "/lesson"
        with patch.object(run_bot, "dispatch_text", new_callable=AsyncMock) as dispatch:
            await run_bot.handle_text(update, MagicMock())
        dispatch.assert_awaited_once_with(123, "/lesson", True)

    async def test_voice_download_and_correction_delivery(self):
        bot = AsyncMock()
        bot.__aenter__.return_value = bot
        voice = AsyncMock()
        voice.file_size = 1234
        voice.download_as_bytearray.return_value = bytearray(b"ogg")
        bot.get_file.return_value = voice
        reply = lessons.VoiceTutorReply.model_validate({**REPLY_DATA, "transcript_es": "Quero cafe"})
        with patch.object(commands, "Bot", return_value=bot), patch.object(commands, "practice_voice", return_value=reply) as practice, patch.object(commands, "_send_async", new_callable=AsyncMock) as send, patch.object(commands, "send_spanish_audio", new_callable=AsyncMock) as audio:
            await commands.dispatch_voice(123, "file-id", 12, 1234)
        practice.assert_called_once_with(123, b"ogg")
        self.assertIn("I heard: Quero cafe", send.call_args.args[0])
        audio.assert_awaited_once_with(reply.audio_text, 123)

    async def test_voice_owner_and_duration_limits_before_download(self):
        with patch.object(commands, "Bot") as bot, patch.object(commands, "_send_async", new_callable=AsyncMock):
            await commands.dispatch_voice(456, "file-id", 12, 1234)
            await commands.dispatch_voice(123, "file-id", 61, 1234)
            await commands.dispatch_voice(123, "file-id", 12, 2_000_001)
        bot.assert_not_called()

    async def test_polling_voice_routes_to_shared_handler(self):
        update = MagicMock()
        update.effective_chat.id = 123
        update.effective_message.voice.file_id = "file-id"
        update.effective_message.voice.duration = 12
        update.effective_message.voice.file_size = 1234
        with patch.object(run_bot, "dispatch_voice", new_callable=AsyncMock) as dispatch:
            await run_bot.handle_voice(update, MagicMock())
        dispatch.assert_awaited_once_with(123, "file-id", 12, 1234)


class SpeechAndWebhookTests(IsolatedStore, unittest.TestCase):
    def test_tts_disk_cache_survives_memory_cache_reset(self):
        from Custom_modules import telegram_bot
        with patch("gtts.gTTS") as tts:
            tts.return_value.write_to_fp.side_effect = lambda stream: stream.write(b"test-mp3")
            self.assertEqual(spanish_audio.synthesize_spanish("Hola."), b"test-mp3")
            spanish_audio.synthesize_spanish.cache_clear()
            self.assertEqual(spanish_audio.synthesize_spanish("Hola."), b"test-mp3")
            tts.assert_called_once()
            spanish_audio.synthesize_spanish("Hola.", True)
            self.assertEqual(tts.call_count, 2)
        self.assertEqual(len(list((Path(os.environ["BOT_DATA_DIR"]) / "audio").glob("*.mp3"))), 2)
        with self.assertRaises(ValueError):
            spanish_audio.synthesize_spanish("x" * 601)

    def test_webhook_schedules_shared_dispatch_and_checks_secret(self):
        from fastapi.testclient import TestClient
        client = TestClient(app.app)
        body = {"message": {"chat": {"id": 123, "type": "private"}, "text": "/practice cafe"}}
        with patch.object(app, "dispatch_text", new_callable=AsyncMock) as dispatch:
            self.assertEqual(client.post("/telegram/test-secret", json=body).status_code, 200)
            dispatch.assert_awaited_once_with(123, "/practice cafe", True)
            dispatch.reset_mock()
            client.post("/telegram/wrong", json=body)
            dispatch.assert_not_called()
            client.post("/telegram/test-secret", json={"message": []})
            dispatch.assert_not_called()

    def test_webhook_voice_routes_to_shared_handler(self):
        from fastapi.testclient import TestClient
        body = {"message": {"chat": {"id": 123}, "voice": {"file_id": "file-id", "duration": 12, "file_size": 1234}}}
        with patch.object(app, "dispatch_voice", new_callable=AsyncMock) as dispatch:
            TestClient(app.app).post("/telegram/test-secret", json=body)
        dispatch.assert_awaited_once_with(123, "file-id", 12, 1234)


if __name__ == "__main__":
    unittest.main()
