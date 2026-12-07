"""Check storage and the configured AI provider without sending Telegram."""
import os

from important_info import API_loader
from Custom_modules import learning_store as store
from Custom_modules.ai_client import (AIUnavailable, _safe, generate_json, missing_settings,
                                      model_sequence, provider_label, provider_name)
from Custom_modules.spanish_lessons import SYSTEM, GeneratedLesson


def main() -> int:
    print("Diagnostic: one or more AI attempts; no Telegram messages or lesson/history writes.", flush=True)
    try:
        chosen = provider_name()
        print(f"Provider: {provider_label(chosen)}", flush=True)
        print("Model order: " + " -> ".join(_safe(model, 100) for model in model_sequence()), flush=True)
        missing = missing_settings()
        if missing:
            print("CONFIGURATION FAILED: missing " + ", ".join(missing), flush=True)
            return 1
    except AIUnavailable as error:
        print(f"CONFIGURATION FAILED: {error}", flush=True)
        return 1
    try:
        store.initialize()
        level = store.get_level(os.getenv("BOT_OWNER_ID") or "diagnostic")
        print(f"STORAGE OK: {store.storage_backend()} connected; tables ready.", flush=True)
    except store.StoreUnavailable as error:
        print(f"STORAGE FAILED: {error}", flush=True)
        return 1
    # Deliberately bypass the lesson cache to test the actual provider integration.
    prompt = f"""Generate one short {level} conversational Spanish lesson about
introductions. Use the unit pattern "subject + conjugated verb + detail". Return
3 vocabulary items (each with spanish, english, form, use), 3 example sentences
(each with spanish, english, frame), 3-4 dialogue lines (each with spanish, english,
tense), one common mistake, one English-to-Spanish exercise and its exact answer,
one speak-aloud sentence, a mission, and a concrete "You can now ..." win. Set
level to {level}. Keep every field phone-friendly. This is a connectivity and
schema validation check; follow every field's length guidance."""
    try:
        lesson = generate_json(SYSTEM, prompt, GeneratedLesson)
        if lesson.level != level:
            raise AIUnavailable("The response passed validation but returned the wrong lesson level.")
        print("AI OK: authenticated request succeeded; Spanish lesson passed validation.", flush=True)
        return 0
    except AIUnavailable as error:
        print(f"AI FAILED: {error}", flush=True)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
