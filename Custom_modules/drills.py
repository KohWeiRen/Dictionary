"""Quota-free form drills: deterministic questions, local answer checking."""
from __future__ import annotations

import json
import random
from dataclasses import asdict, dataclass

from Custom_modules import learning_store as store
from Custom_modules.conjugator import (PERSONS, TENSE_LABELS, TENSES, check_answer,
                                       form, normalize_answer)
from Custom_modules.curriculum import Unit, unit_by_key, unit_for_count, units_for_level

QUESTIONS_PER_DRILL = 5
TENSE_ALIASES = {
    "present": "present", "now": "present",
    "past": "past", "preterite": "preterite", "pretérito": "preterite",
    "imperfect": "imperfect", "imperfecto": "imperfect",
    "perfect": "perfect", "perfecto": "perfect",
    "future": "future", "futuro": "future",
    "choose": "choose", "choice": "choose", "forms": "choose",
}


@dataclass(frozen=True)
class Drill:
    kind: str
    prompt: str
    answer: str
    explanation: str
    hint: str = ""
    verb: str = ""
    tense: str = ""
    person: str = ""
    options: tuple[str, ...] = ()


def resolve_tense_filter(value: str) -> str:
    key = value.strip().lower()
    if not key:
        return ""
    if key not in TENSE_ALIASES:
        raise ValueError("Use /drill present, past, preterite, imperfect, perfect, future or choose.")
    return TENSE_ALIASES[key]


def unit_position(unit: Unit, level: str) -> tuple[int, int]:
    eligible = units_for_level(level)
    return next((index + 1 for index, item in enumerate(eligible) if item.key == unit.key), 1), len(eligible)


def current_unit(chat: int | str, level: str) -> Unit:
    latest = store.latest_lesson(chat)
    if latest:
        try:
            payload = json.loads(latest["payload"])
        except (TypeError, ValueError):
            payload = {}
        unit = unit_by_key(payload.get("unit_key", "")) if isinstance(payload, dict) else None
        if unit:
            return unit
    return unit_for_count(level, 0)


def current_focus_verb(chat: int | str, unit: Unit) -> str:
    latest = store.latest_lesson(chat)
    if latest:
        try:
            payload = json.loads(latest["payload"])
        except (TypeError, ValueError):
            payload = {}
        focus = payload.get("focus_verb", "") if isinstance(payload, dict) else ""
        if focus in unit.focus_verbs:
            return focus
    return unit.focus_verbs[0]


def _choice_drill(unit: Unit, rng: random.Random) -> Drill:
    item = rng.choice(unit.choices)
    return Drill(
        kind="choice",
        prompt=item.prompt,
        answer=item.answer,
        explanation=item.why,
        hint="Choose the form that fits the job in the sentence.",
        options=item.options,
    )


def _conjugation_drill(unit: Unit, tense: str, rng: random.Random) -> Drill:
    verb = rng.choice(unit.focus_verbs)
    person = rng.choice(PERSONS)
    answer = form(verb, tense, person)
    labels = {"future": "Use ir + a + the infinitive.",
              "perfect": "Use haber + the past participle.",
              "present": "Match the ending to the subject.",
              "preterite": "Use the preterite ending for a finished action.",
              "imperfect": "Use the imperfect ending for background or habit."}
    return Drill(
        kind="conjugate",
        prompt=f"Conjugate in Spanish:\n{verb} — {person} · {TENSE_LABELS[tense]}",
        answer=answer,
        explanation=f'{person} of {verb} in the {TENSE_LABELS[tense]} is "{answer}".',
        hint=labels[tense],
        verb=verb,
        tense=tense,
        person=person,
    )


def make_drill(unit: Unit, tense_filter: str = "", rng: random.Random | None = None) -> Drill:
    rng = rng or random.SystemRandom()
    if tense_filter == "choose":
        if not unit.choices:
            raise ValueError("This unit has no form-choice drill yet. Use /drill present or /drill past.")
        return _choice_drill(unit, rng)
    if tense_filter:
        tense = unit.past_tense if tense_filter == "past" else tense_filter
        return _conjugation_drill(unit, tense, rng)
    if unit.choices and rng.random() < 0.45:
        return _choice_drill(unit, rng)
    tense = rng.choice(tuple(t for t in unit.tenses if t in TENSES) or ("present",))
    return _conjugation_drill(unit, tense, rng)


def format_question(drill: Drill, number: int, total: int, unit: Unit | None = None) -> str:
    title = f" · {unit.title}" if unit else ""
    lines = [f"🎯 Drill {number}/{total}{title}", "", drill.prompt]
    if drill.options:
        for index, option in enumerate(drill.options):
            lines.append(f"{chr(97 + index)}) {option}")
    if drill.hint:
        lines.extend(["", f"Hint: {drill.hint}"])
    lines.extend(["", "Type your answer. /stop ends the drill."])
    return "\n".join(lines)


def _check(drill: Drill, text: str) -> tuple[bool, str]:
    answer = text.strip()
    if drill.kind == "choice" and drill.options:
        letter = answer.lower().rstrip(".)")
        if len(letter) == 1 and "a" <= letter <= "h":
            index = ord(letter) - 97
            if index < len(drill.options):
                answer = drill.options[index]
    if drill.kind == "choice":
        if normalize_answer(answer) == normalize_answer(drill.answer):
            return True, "✅ Correct."
        return False, f"❌ Not quite. Correct: {drill.answer}"
    return check_answer(drill.answer, answer, drill.person)


def _state_payload(unit: Unit, tense_filter: str, drill: Drill, number: int, total: int, correct: int) -> str:
    return json.dumps({"unit_key": unit.key, "tense": tense_filter, "number": number,
                       "total": total, "correct": correct, "drill": asdict(drill)}, ensure_ascii=False)


def start_drill(chat: int | str, level: str, tense_filter: str = "") -> str:
    pending = store.pending_drill(chat)
    if pending:
        try:
            state = json.loads(pending)
            drill = Drill(**state["drill"])
            unit = unit_by_key(state.get("unit_key", ""))
            return ("You already have a drill in progress. Answer it, or send /stop to end it.\n\n" +
                    format_question(drill, state["number"], state["total"], unit))
        except (KeyError, TypeError, ValueError):
            store.clear_drill(chat)
    unit = current_unit(chat, level)
    drill = make_drill(unit, tense_filter)
    store.save_drill(chat, _state_payload(unit, tense_filter, drill, 1, QUESTIONS_PER_DRILL, 0))
    return format_question(drill, 1, QUESTIONS_PER_DRILL, unit)


def answer_drill(chat: int | str, level: str, text: str) -> str:
    pending = store.pending_drill(chat)
    if not pending:
        raise ValueError("No drill in progress. Send /drill to start five form questions.")
    try:
        state = json.loads(pending)
        drill = Drill(**state["drill"])
        number = int(state["number"])
        total = int(state["total"])
        correct_count = int(state.get("correct", 0))
        tense_filter = state.get("tense", "")
        unit = unit_by_key(state.get("unit_key", "")) or current_unit(chat, level)
    except (KeyError, TypeError, ValueError):
        store.clear_drill(chat)
        raise ValueError("That drill state was damaged. Send /drill to start a fresh one.") from None

    correct, message = _check(drill, text)
    store.record_drill(chat, correct)
    correct_count += int(correct)
    lines = [message, f"Why: {drill.explanation}"]
    if number >= total:
        store.clear_drill(chat)
        lines.extend(["", f"🏁 Drill complete: {correct_count}/{total} correct.",
                      "Keep going: /drill · /grammar · /progress"])
        return "\n".join(lines)
    next_drill = make_drill(unit, tense_filter)
    store.save_drill(chat, _state_payload(unit, tense_filter, next_drill, number + 1, total, correct_count))
    lines.extend(["", format_question(next_drill, number + 1, total, unit)])
    return "\n".join(lines)


def drill_status(chat: int | str) -> str:
    pending = store.pending_drill(chat)
    if not pending:
        return "No drill in progress. Send /drill to start."
    try:
        state = json.loads(pending)
        drill = Drill(**state["drill"])
        unit = unit_by_key(state.get("unit_key", ""))
        return format_question(drill, state["number"], state["total"], unit)
    except (KeyError, TypeError, ValueError):
        store.clear_drill(chat)
        return "The old drill was damaged and has been cleared. Send /drill to start again."
