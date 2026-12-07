"""Deterministic Spanish conjugation for the conversation core.

Grammar explanations must not depend on an LLM. This module owns the forms:
regular endings for the three infinitive classes, plus a curated set of
high-frequency irregulars. The AI may write dialogue and examples, but it never
gets to invent a conjugation table.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

PERSONS = ("yo", "tú", "él/ella/usted", "nosotros", "ellos/ellas/ustedes")
PERSON_LABELS = ("yo", "tú", "él/ella", "nosotros", "ellos")
TENSES = ("present", "preterite", "imperfect", "future", "perfect")
TENSE_LABELS = {
    "present": "present",
    "preterite": "past (pretérito)",
    "imperfect": "past (imperfecto)",
    "future": "future (ir a + infinitive)",
    "perfect": "past (present perfect)",
}

PRESENT = {
    "ar": ("o", "as", "a", "amos", "an"),
    "er": ("o", "es", "e", "emos", "en"),
    "ir": ("o", "es", "e", "imos", "en"),
}
PRETERITE = {
    "ar": ("é", "aste", "ó", "amos", "aron"),
    "er": ("í", "iste", "ió", "imos", "ieron"),
    "ir": ("í", "iste", "ió", "imos", "ieron"),
}
IMPERFECT = {
    "ar": ("aba", "abas", "aba", "ábamos", "aban"),
    "er": ("ía", "ías", "ía", "íamos", "ían"),
    "ir": ("ía", "ías", "ía", "íamos", "ían"),
}
HABER_PRESENT = ("he", "has", "ha", "hemos", "han")
IR_PRESENT = ("voy", "vas", "va", "vamos", "van")

PARTICIPLES = {
    "hacer": "hecho", "decir": "dicho", "ver": "visto", "poner": "puesto",
    "traer": "traído", "ir": "ido", "ser": "sido", "leer": "leído",
    "dormir": "dormido", "venir": "venido", "querer": "querido",
    "poder": "podido", "tener": "tenido", "saber": "sabido", "dar": "dado",
    "estar": "estado", "jugar": "jugado", "salir": "salido",
}
GERUNDS = {
    "ir": "yendo", "leer": "leyendo", "dormir": "durmiendo",
    "decir": "diciendo", "venir": "viniendo", "poder": "pudiendo",
    "traer": "trayendo",
}

IRREGULAR = {
    "ser": {
        "present": ("soy", "eres", "es", "somos", "son"),
        "preterite": ("fui", "fuiste", "fue", "fuimos", "fueron"),
        "imperfect": ("era", "eras", "era", "éramos", "eran"),
    },
    "estar": {
        "present": ("estoy", "estás", "está", "estamos", "están"),
        "preterite": ("estuve", "estuviste", "estuvo", "estuvimos", "estuvieron"),
    },
    "ir": {
        "present": IR_PRESENT,
        "preterite": ("fui", "fuiste", "fue", "fuimos", "fueron"),
        "imperfect": ("iba", "ibas", "iba", "íbamos", "iban"),
    },
    "tener": {
        "present": ("tengo", "tienes", "tiene", "tenemos", "tienen"),
        "preterite": ("tuve", "tuviste", "tuvo", "tuvimos", "tuvieron"),
    },
    "hacer": {
        "present": ("hago", "haces", "hace", "hacemos", "hacen"),
        "preterite": ("hice", "hiciste", "hizo", "hicimos", "hicieron"),
    },
    "querer": {
        "present": ("quiero", "quieres", "quiere", "queremos", "quieren"),
        "preterite": ("quise", "quisiste", "quiso", "quisimos", "quisieron"),
    },
    "poder": {
        "present": ("puedo", "puedes", "puede", "podemos", "pueden"),
        "preterite": ("pude", "pudiste", "pudo", "pudimos", "pudieron"),
    },
    "jugar": {
        "present": ("juego", "juegas", "juega", "jugamos", "juegan"),
        "preterite": ("jugué", "jugaste", "jugó", "jugamos", "jugaron"),
    },
    "salir": {
        "present": ("salgo", "sales", "sale", "salimos", "salen"),
    },
    "venir": {
        "present": ("vengo", "vienes", "viene", "venimos", "vienen"),
        "preterite": ("vine", "viniste", "vino", "vinimos", "vinieron"),
    },
    "decir": {
        "present": ("digo", "dices", "dice", "decimos", "dicen"),
        "preterite": ("dije", "dijiste", "dijo", "dijimos", "dijeron"),
    },
    "ver": {
        "present": ("veo", "ves", "ve", "vemos", "ven"),
        "preterite": ("vi", "viste", "vio", "vimos", "vieron"),
    },
    "dar": {
        "present": ("doy", "das", "da", "damos", "dan"),
        "preterite": ("di", "diste", "dio", "dimos", "dieron"),
    },
    "saber": {
        "present": ("sé", "sabes", "sabe", "sabemos", "saben"),
        "preterite": ("supe", "supiste", "supo", "supimos", "supieron"),
    },
    "poner": {
        "present": ("pongo", "pones", "pone", "ponemos", "ponen"),
        "preterite": ("puse", "pusiste", "puso", "pusimos", "pusieron"),
    },
    "traer": {
        "present": ("traigo", "traes", "trae", "traemos", "traen"),
        "preterite": ("traje", "trajiste", "trajo", "trajimos", "trajeron"),
    },
    "dormir": {
        "present": ("duermo", "duermes", "duerme", "dormimos", "duermen"),
        "preterite": ("dormí", "dormiste", "durmió", "dormimos", "durmieron"),
    },
    "leer": {
        "preterite": ("leí", "leíste", "leyó", "leímos", "leyeron"),
    },
}


@dataclass(frozen=True)
class Verb:
    infinitive: str
    english: str
    ending: str


def _verb(english: str, *infinitives: str) -> None:
    for infinitive in infinitives:
        VERBS[infinitive] = Verb(infinitive, english, infinitive[-2:])


VERBS: dict[str, Verb] = {}
_verb("to speak", "hablar")
_verb("to eat", "comer")
_verb("to live", "vivir")
_verb("to drink", "beber")
_verb("to work", "trabajar")
_verb("to study", "estudiar")
_verb("to travel", "viajar")
_verb("to be (identity/origin)", "ser")
_verb("to be (state/place)", "estar")
_verb("to go", "ir")
_verb("to have", "tener")
_verb("to do/make", "hacer")
_verb("to want", "querer")
_verb("to be able to", "poder")
_verb("to play", "jugar")
_verb("to go out/leave", "salir")
_verb("to come", "venir")
_verb("to say/tell", "decir")
_verb("to see", "ver")
_verb("to give", "dar")
_verb("to know", "saber")
_verb("to put", "poner")
_verb("to bring", "traer")
_verb("to sleep", "dormir")
_verb("to read", "leer")


def is_verb(value: str) -> bool:
    return value.strip().lower() in VERBS


def verb(value: str) -> Verb:
    key = value.strip().lower()
    if key not in VERBS:
        raise ValueError(f"Unknown verb: {value}.")
    return VERBS[key]


def person_index(person: str) -> int:
    key = person.strip().lower()
    aliases = {
        "yo": 0, "i": 0,
        "tú": 1, "tu": 1, "you": 1,
        "él": 2, "el": 2, "ella": 2, "usted": 2, "he": 2, "she": 2,
        "él/ella/usted": 2,
        "nosotros": 3, "nosotras": 3, "we": 3,
        "ellos": 4, "ellas": 4, "ustedes": 4, "they": 4,
        "ellos/ellas/ustedes": 4,
    }
    if key not in aliases:
        raise ValueError(f"Unknown person: {person}.")
    return aliases[key]


def _regular(infinitive: str, tense: str) -> tuple[str, ...]:
    stem = infinitive[:-2]
    return tuple(stem + ending for ending in {"present": PRESENT, "preterite": PRETERITE, "imperfect": IMPERFECT}[tense][infinitive[-2:]])


def participle(value: str) -> str:
    infinitive = value.strip().lower()
    verb(infinitive)
    if infinitive in PARTICIPLES:
        return PARTICIPLES[infinitive]
    stem = infinitive[:-2]
    return stem + ("ado" if infinitive.endswith("ar") else "ido")


def gerund(value: str) -> str:
    infinitive = value.strip().lower()
    verb(infinitive)
    if infinitive in GERUNDS:
        return GERUNDS[infinitive]
    stem = infinitive[:-2]
    return stem + ("ando" if infinitive.endswith("ar") else "iendo")


def conjugate(value: str, tense: str) -> tuple[str, ...]:
    """Return forms in PERSONS order. Raises ValueError for bad input."""
    item = verb(value)
    key = tense.strip().lower()
    if key not in TENSES:
        raise ValueError(f"Unknown tense: {tense}.")
    if key == "future":
        return tuple(f"{form} a {item.infinitive}" for form in IR_PRESENT)
    if key == "perfect":
        return tuple(f"{helper} {participle(item.infinitive)}" for helper in HABER_PRESENT)
    irregular = IRREGULAR.get(item.infinitive, {}).get(key)
    return irregular or _regular(item.infinitive, key)


def form(value: str, tense: str, person: str) -> str:
    return conjugate(value, tense)[person_index(person)]


def conjugation_rows(value: str) -> dict[str, tuple[str, ...]]:
    return {tense: conjugate(value, tense) for tense in TENSES}


def tense_past_default(unit_key: str) -> str:
    """The past column a unit teaches; the table keeps present and future too."""
    if unit_key == "imperfect":
        return "imperfect"
    if unit_key == "perfect":
        return "perfect"
    return "preterite"


def normalize_answer(text: str) -> str:
    text = unicodedata.normalize("NFD", text.strip().lower())
    text = "".join(character for character in text if unicodedata.category(character) != "Mn")
    text = re.sub(r"[¿?¡!.,;:…\"'()]", " ", text)
    return " ".join(text.split())


def check_answer(expected: str, given: str, person: str = "") -> tuple[bool, str]:
    """Compare meaningfully: accents, punctuation and an optional subject pronoun."""
    clean_expected = " ".join(expected.split())
    clean_given = " ".join(given.split())
    accepted = {normalize_answer(clean_expected)}
    if person:
        accepted.add(normalize_answer(f"{person} {clean_expected}"))
    normalized = normalize_answer(clean_given)
    if normalized not in accepted:
        return False, f"❌ Not quite. Correct: {clean_expected}"
    if clean_given.lower().rstrip(".!?") != clean_expected.lower() and \
            normalize_answer(clean_given) == normalize_answer(clean_expected):
        return True, f"✅ Correct, but watch the accent: {clean_expected}"
    return True, "✅ Correct."


def format_tense_line(value: str, tense: str) -> str:
    forms = conjugate(value, tense)
    return " · ".join(f"{label}: {item}" for label, item in zip(PERSON_LABELS, forms))


def format_form_lab(value: str) -> list[str]:
    item = verb(value)
    present = conjugate(item.infinitive, "present")
    preterite = conjugate(item.infinitive, "preterite")
    future = conjugate(item.infinitive, "future")
    return [
        f"• {item.infinitive} — infinitive · base form after querer, poder, ir a, tener que",
        f"• {present[0]} — yo · present · main verb for now or habits",
        f"• {preterite[0]} — yo · past · a finished action",
        f"• {future[0]} — yo · future · a plan (ir + a + infinitive)",
        f"• {gerund(item.infinitive)} — gerund · after estar, action in progress",
        f"• {participle(item.infinitive)} — participle · after haber",
    ]


def format_tense_table(value: str, past_tense: str = "preterite") -> list[str]:
    item = verb(value)
    if past_tense not in TENSES:
        raise ValueError(f"Unknown past tense: {past_tense}.")
    present = conjugate(item.infinitive, "present")
    past = conjugate(item.infinitive, past_tense)
    future = conjugate(item.infinitive, "future")
    label = TENSE_LABELS[past_tense]
    lines = [f"TENSE TABLE — {item.infinitive}", f"present · {label} · future"]
    for index, person in enumerate(PERSON_LABELS):
        lines.append(f"{person}: {present[index]} · {past[index]} · {future[index]}")
    return lines
