"""A conversation-first Spanish curriculum with reliable grammar anchors.

Each unit answers three questions the learner asked: why the pattern works,
which word form to choose, and how to build a sentence. The AI contextualizes
the unit; this file owns the progression and the fixed grammar.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Frame:
    spanish: str
    english: str
    hint: str


@dataclass(frozen=True)
class FormNote:
    form: str
    use: str


@dataclass(frozen=True)
class ChoiceDrill:
    prompt: str
    options: tuple[str, ...]
    answer: str
    why: str


@dataclass(frozen=True)
class Unit:
    key: str
    number: int
    level: str
    title: str
    goal: str
    explanation: str
    english_bridge: str
    mandarin_bridge: str
    formula: str
    focus_verbs: tuple[str, ...]
    tenses: tuple[str, ...]
    frames: tuple[Frame, ...]
    form_notes: tuple[FormNote, ...]
    pitfall: str
    choices: tuple[ChoiceDrill, ...]

    @property
    def past_tense(self) -> str:
        return {"imperfect": "imperfect", "perfect": "perfect"}.get(self.key, "preterite")

    @property
    def drill_tense(self) -> str:
        if self.key == "future":
            return "future"
        if self.key in ("preterite", "preterite-irregular"):
            return "preterite"
        if self.key in ("imperfect", "perfect"):
            return self.key
        return "present"


UNITS: tuple[Unit, ...] = (
    Unit(
        key="skeleton",
        number=1,
        level="A1",
        title="Build a sentence, not a word list",
        goal="Make useful sentences and stop translating word by word.",
        explanation=(
            "A Spanish sentence needs a verb in the form that matches the subject. "
            "Subject pronouns are optional because the verb ending already says who does it. "
            "Start with a chunk you can reuse: soy + noun, tengo + noun, quiero + infinitive."
        ),
        english_bridge=(
            "English needs 'I/you/he' and often 'do' in questions. Spanish packs the person "
            "into the verb ending, so 'hablo' already means 'I speak'."
        ),
        mandarin_bridge=(
            "Mandarin verbs do not change: 我吃, 你吃, 他吃. Spanish changes the ending: como, "
            "comes, come. Mandarin uses 不 for negation; Spanish puts no before the verb."
        ),
        formula="subject (optional) + conjugated verb + object/detail",
        focus_verbs=("ser", "tener", "querer"),
        tenses=("present", "preterite", "future"),
        frames=(
            Frame("Soy ___.", "I am ___.", "Use ser for identity, origin or profession."),
            Frame("Tengo ___.", "I have ___.", "Tener is also used for age: tengo 30 años."),
            Frame("Quiero ___.", "I want ___.", "For an action, use the infinitive: quiero salir."),
        ),
        form_notes=(
            FormNote("infinitive (hablar, comer, vivir)", "The dictionary/base form. Use it after querer, poder, ir a and tener que."),
            FormNote("conjugated verb (hablo, como, vivo)", "The main verb. Its ending must match the subject and the time."),
            FormNote("noun + article (el/la/un/una)", "Spanish nouns have gender. Learn the article with the noun."),
        ),
        pitfall="Do not translate English 'do' into questions: ¿Hablas inglés? not ¿Do hablas inglés?",
        choices=(
            ChoiceDrill("Quiero ___ un café.", ("pedir", "pido", "pidiendo"), "pedir", "After querer, use the infinitive."),
            ChoiceDrill("Yo ___ estudiante.", ("soy", "estoy", "es"), "soy", "Use ser for identity and profession."),
            ChoiceDrill("Ella ___ dos hermanos.", ("tiene", "tener", "teniendo"), "tiene", "The main verb agrees with ella: tiene."),
        ),
    ),
    Unit(
        key="present",
        number=2,
        level="A1",
        title="Present tense: what you do",
        goal="Say what you do, what you need and what you want right now.",
        explanation=(
            "Take the infinitive, drop -ar, -er or -ir, then add the ending for the subject. "
            "The present covers both 'I work' and 'I am working'. The ending carries the person, "
            "so yo trabajo and trabajo mean the same thing."
        ),
        english_bridge=(
            "English separates 'I work' (habit) from 'I am working' (now). Spanish usually uses "
            "one present form for both."
        ),
        mandarin_bridge=(
            "Mandarin does not conjugate: 我工作, 你工作, 他工作. Spanish changes the ending: "
            "trabajo, trabajas, trabaja. Use time words like hoy or todos los días to make the time clear."
        ),
        formula="verb stem + -o/-as/-a/-amos/-an (or -o/-es/-e/-emos/-en / -o/-es/-e/-imos/-en)",
        focus_verbs=("hablar", "comer", "vivir"),
        tenses=("present", "preterite", "future"),
        frames=(
            Frame("Hablo ___.", "I speak ___.", "Drop -ar from hablar and add -o."),
            Frame("¿Comes ___?", "Do you eat ___?", "The tú form of comer is comes."),
            Frame("Vivo en ___.", "I live in ___.", "The yo form of vivir is vivo."),
        ),
        form_notes=(
            FormNote("infinitive (hablar)", "Use after querer, poder, ir a and tener que. It is not the main verb."),
            FormNote("present ending (hablo, hablas, habla)", "Use when the verb is the main verb and the action is now or habitual."),
            FormNote("gerund (hablando)", "Use after estar for an action in progress."),
        ),
        pitfall="Do not stack two conjugated verbs: quiero como is wrong; use quiero comer.",
        choices=(
            ChoiceDrill("Yo ___ español.", ("hablo", "hablar", "hablando"), "hablo", "The main verb for yo takes -o: hablo."),
            ChoiceDrill("Nosotros ___ tacos.", ("comemos", "comer", "comiendo"), "comemos", "The nosotros form of comer is comemos."),
            ChoiceDrill("¿Tú ___ en Singapur?", ("vives", "vivir", "viviendo"), "vives", "The tú form of vivir is vives."),
        ),
    ),
    Unit(
        key="future",
        number=3,
        level="A1",
        title="Future: plans with ir a + infinitive",
        goal="Say what you are going to do today, tomorrow and this weekend.",
        explanation=(
            "Use the present form of ir + a + the unchanged infinitive. This is the everyday "
            "future, like English 'going to'. Only ir changes; the main verb stays in the infinitive."
        ),
        english_bridge=(
            "English 'I am going to play' maps almost word for word: voy a jugar. Do not conjugate "
            "the second verb."
        ),
        mandarin_bridge=(
            "Mandarin often uses 要, 会 or 打算 + verb. Spanish changes ir (voy, vas, va) and leaves "
            "the main verb alone: voy a jugar."
        ),
        formula="ir (present) + a + infinitive",
        focus_verbs=("jugar", "salir", "hacer"),
        tenses=("present", "preterite", "future"),
        frames=(
            Frame("Voy a ___.", "I am going to ___.", "Use the infinitive after a."),
            Frame("¿Vas a ___?", "Are you going to ___?", "The tú form of ir is vas."),
            Frame("No vamos a ___.", "We are not going to ___.", "Put no before ir."),
        ),
        form_notes=(
            FormNote("ir (voy, vas, va, vamos, van)", "This is the only verb that changes in the future pattern."),
            FormNote("infinitive (jugar)", "It stays unchanged after a: voy a jugar, not voy a juego."),
            FormNote("no + ir", "Negation goes before the conjugated verb: no voy a salir."),
        ),
        pitfall="Never conjugate the second verb: voy a juego is wrong; say voy a jugar.",
        choices=(
            ChoiceDrill("Voy a ___ mañana.", ("jugar", "juego", "jugando"), "jugar", "After ir a, use the infinitive."),
            ChoiceDrill("Ella ___ a estudiar.", ("va", "voy", "vas"), "va", "The ella form of ir is va."),
            ChoiceDrill("Nosotros no ___ a trabajar hoy.", ("vamos", "voy", "van"), "vamos", "The nosotros form of ir is vamos."),
        ),
    ),
    Unit(
        key="preterite",
        number=4,
        level="A1",
        title="Past: completed actions with the preterite",
        goal="Say what you did yesterday, last night and last week.",
        explanation=(
            "Use the preterite for a finished action at a specific time: ayer, anoche, la semana "
            "pasada. The ending carries both past and person. Regular -ar verbs take -é, -aste, "
            "-ó; -er and -ir verbs take -í, -iste, -ió."
        ),
        english_bridge=(
            "English often adds 'did' or '-ed'. Spanish changes the verb ending instead: 'I ate' "
            "is comí, not did comer."
        ),
        mandarin_bridge=(
            "Mandarin often marks completion with 了 or makes the time clear from context. The "
            "verb itself does not change. Spanish changes the ending: como → comí."
        ),
        formula="-ar: -é/-aste/-ó/-amos/-aron · -er/-ir: -í/-iste/-ió/-imos/-ieron",
        focus_verbs=("hablar", "comer", "vivir", "beber"),
        tenses=("present", "preterite", "future"),
        frames=(
            Frame("Ayer ___.", "Yesterday I ___.", "Use the preterite after ayer."),
            Frame("Anoche ___.", "Last night I ___.", "Anoche is a finished time, so use the preterite."),
            Frame("La semana pasada ___.", "Last week I ___.", "The whole week is finished."),
        ),
        form_notes=(
            FormNote("preterite ending (hablé, comí, viví)", "Use for a finished action at a specific time."),
            FormNote("present ending (hablo, como, vivo)", "Use for now or a habit, not for ayer."),
            FormNote("time marker (ayer, anoche, la semana pasada)", "These signal the preterite in conversation."),
        ),
        pitfall="Do not use the present for a finished past action: *ayer como tacos is wrong; say ayer comí tacos.",
        choices=(
            ChoiceDrill("Ayer ___ café.", ("bebí", "beber", "bebiendo"), "bebí", "Ayer signals a finished action: bebí."),
            ChoiceDrill("Anoche ___ tacos.", ("comí", "comer", "comiendo"), "comí", "The yo preterite of comer is comí."),
            ChoiceDrill("Ellos ___ a Madrid.", ("viajaron", "viajar", "viajando"), "viajaron", "The ellos preterite of viajar is viajaron."),
        ),
    ),
    Unit(
        key="gerund",
        number=5,
        level="A1",
        title="Right now: estar + gerund",
        goal="Say what is happening at this moment.",
        explanation=(
            "Use estar + gerund for an action in progress right now. The gerund never changes "
            "for the subject; estar carries the person and the time. Form it with -ando for -ar "
            "verbs and -iendo for -er/-ir verbs."
        ),
        english_bridge=(
            "English 'I am eating' changes am/is/are. Spanish changes estar: estoy comiendo, "
            "está comiendo. The gerund stays the same."
        ),
        mandarin_bridge=(
            "Mandarin can use 正在 + verb for an action in progress. Spanish uses estar + gerund "
            "and still conjugates estar."
        ),
        formula="estar (conjugated) + -ando/-iendo",
        focus_verbs=("hacer", "leer", "comer"),
        tenses=("present", "preterite", "future"),
        frames=(
            Frame("Estoy ___.", "I am ___ing.", "Use the gerund after estar."),
            Frame("¿Qué estás ___?", "What are you ___ing?", "The tú form of estar is estás."),
            Frame("Estamos ___.", "We are ___ing.", "The nosotros form of estar is estamos."),
        ),
        form_notes=(
            FormNote("gerund (haciendo, leyendo, comiendo)", "Use after estar; it does not change for the subject."),
            FormNote("estar (estoy, estás, está)", "This is the verb that changes for person and tense."),
            FormNote("present (hago)", "Use for a habit or a general fact, not 'right now'."),
        ),
        pitfall="Do not conjugate the gerund: *estoy hago is wrong; say estoy haciendo.",
        choices=(
            ChoiceDrill("Estoy ___ un libro.", ("leyendo", "leer", "leo"), "leyendo", "After estar, use the gerund: leyendo."),
            ChoiceDrill("Ella está ___ la tarea.", ("haciendo", "hacer", "hace"), "haciendo", "The gerund of hacer is haciendo."),
            ChoiceDrill("¿Qué estás ___?", ("comiendo", "comer", "como"), "comiendo", "After estar, use the gerund: comiendo."),
        ),
    ),
    Unit(
        key="irregular-present",
        number=6,
        level="A2",
        title="High-frequency irregulars: ser, estar, ir, tener, hacer",
        goal="Use the five verbs that appear in almost every conversation.",
        explanation=(
            "The most useful verbs are irregular in the present. Learn the yo form first, then "
            "the pattern. Ser = identity/origin; estar = state/location; ir = go; tener = have; "
            "hacer = do/make. These verbs also power tener que + infinitive and ir a + infinitive."
        ),
        english_bridge=(
            "English 'be' is also irregular (am/is/are). Spanish has two 'to be' verbs: ser for "
            "identity and estar for state or location."
        ),
        mandarin_bridge=(
            "Mandarin 是 covers identity and 在 covers location; Spanish splits them between ser "
            "and estar. Mandarin 有 maps to tener and 做 to hacer."
        ),
        formula="learn the yo form, then the ending pattern",
        focus_verbs=("ser", "estar", "ir", "tener", "hacer"),
        tenses=("present", "preterite", "future"),
        frames=(
            Frame("Soy ___.", "I am ___.", "Identity, origin, profession."),
            Frame("Estoy ___.", "I am ___.", "Feelings, states, location."),
            Frame("Tengo que ___.", "I have to ___.", "Tener que + infinitive = obligation."),
        ),
        form_notes=(
            FormNote("ser (soy, eres, es)", "Identity, origin, profession, essential traits."),
            FormNote("estar (estoy, estás, está)", "Feelings, temporary states, location."),
            FormNote("tener que + infinitive", "Obligation: tengo que salir = I have to go out."),
            FormNote("ir a + infinitive", "Plan: voy a salir = I'm going to go out."),
        ),
        pitfall="Do not use ser for a temporary state: *soy cansado is wrong; say estoy cansado.",
        choices=(
            ChoiceDrill("Yo ___ de Singapur.", ("soy", "estoy", "es"), "soy", "Origin uses ser."),
            ChoiceDrill("Ahora ___ cansado.", ("estoy", "soy", "es"), "estoy", "A temporary state uses estar."),
            ChoiceDrill("Yo ___ a la escuela todos los días.", ("voy", "voy a", "ir"), "voy", "Use the conjugated verb ir: voy."),
        ),
    ),
    Unit(
        key="preterite-irregular",
        number=7,
        level="A2",
        title="Past irregulars you will actually use",
        goal="Tell a short story about what happened without freezing on irregular verbs.",
        explanation=(
            "Some very common verbs have irregular preterite stems: fui, hice, tuve, estuve, "
            "pude, quise, vine, dije, jugué, salí. Learn them as chunks, then add the same "
            "endings: -e, -iste, -o, -imos, -ieron (with some spelling changes)."
        ),
        english_bridge=(
            "English has irregular past forms too: go → went, have → had. Spanish irregulars are "
            "similar memorized chunks, not a new tense."
        ),
        mandarin_bridge=(
            "Mandarin does not change the verb for past; it adds 了 or a time word. Spanish changes "
            "the verb itself, so these forms need deliberate practice."
        ),
        formula="irregular stem + preterite ending",
        focus_verbs=("ir", "hacer", "tener", "estar", "poder", "querer", "venir", "decir", "jugar", "salir"),
        tenses=("present", "preterite", "future"),
        frames=(
            Frame("Ayer ___.", "Yesterday I ___.", "Use the preterite for the finished event."),
            Frame("La semana pasada ___.", "Last week I ___.", "A finished time frame."),
            Frame("No ___ porque ___.", "I didn't ___ because ___.", "Put no before the verb."),
        ),
        form_notes=(
            FormNote("fui / hice / tuve / estuve", "High-frequency irregular preterites. Learn the yo form first."),
            FormNote("pude / quise / vine / dije", "Irregular stems; the endings are still preterite endings."),
            FormNote("jugué / salí", "Spelling changes keep the sound: jugué, not jugé."),
        ),
        pitfall="Do not regularize these: *hací is wrong; the yo preterite of hacer is hice.",
        choices=(
            ChoiceDrill("Ayer ___ al cine.", ("fui", "ir", "iba"), "fui", "The yo preterite of ir is fui."),
            ChoiceDrill("Anoche ___ la tarea.", ("hice", "hacer", "hacía"), "hice", "The yo preterite of hacer is hice."),
            ChoiceDrill("No ___ venir.", ("pude", "puedo", "poder"), "pude", "A finished failed attempt uses the preterite: pude."),
        ),
    ),
    Unit(
        key="perfect",
        number=8,
        level="A2",
        title="Experience: haber + past participle",
        goal="Talk about what you have done and ask 'Have you ever...?'",
        explanation=(
            "Use the present perfect for experience or a past action connected to now: 'I have "
            "eaten', 'Have you ever...?'. Form it with he/has/ha/hemos/han + the past participle. "
            "The participle does not change for the subject."
        ),
        english_bridge=(
            "English 'have/has + past participle' maps closely: he comido = I have eaten. The "
            "auxiliary changes, not the participle."
        ),
        mandarin_bridge=(
            "Mandarin uses 过 for experience and 了 for completion. Spanish uses haber + participle "
            "for experience and does not change the participle for the subject."
        ),
        formula="he/has/ha/hemos/han + participle (-ado/-ido)",
        focus_verbs=("hacer", "ver", "comer", "vivir"),
        tenses=("present", "perfect", "future"),
        frames=(
            Frame("He ___.", "I have ___.", "Use the participle after haber."),
            Frame("¿Has ___ alguna vez?", "Have you ever ___?", "Alguna vez = ever."),
            Frame("Todavía no he ___.", "I haven't ___ yet.", "Todavía no = not yet."),
        ),
        form_notes=(
            FormNote("haber (he, has, ha, hemos, han)", "This is the auxiliary that changes for person."),
            FormNote("participle (hecho, visto, comido)", "Use after haber; it does not agree with the subject."),
            FormNote("preterite (hice)", "Use for a finished event at a specific time, not experience."),
        ),
        pitfall="Do not put the participle in the yo form: *he hice is wrong; say he hecho.",
        choices=(
            ChoiceDrill("He ___ la tarea.", ("hecho", "hacer", "haciendo"), "hecho", "After haber, use the participle: hecho."),
            ChoiceDrill("¿Has ___ esa película?", ("visto", "ver", "viendo"), "visto", "The participle of ver is visto."),
            ChoiceDrill("Todavía no he ___.", ("comido", "comer", "comiendo"), "comido", "After haber, use the participle: comido."),
        ),
    ),
    Unit(
        key="imperfect",
        number=9,
        level="B1",
        title="Background past: the imperfect",
        goal="Describe how things used to be and set the scene for a story.",
        explanation=(
            "Use the imperfect for ongoing or habitual past situations ('used to') and the "
            "preterite for completed events. They often combine: estaba en casa cuando llamaste. "
            "The imperfect describes the background; the preterite moves the story forward."
        ),
        english_bridge=(
            "English 'used to' or 'was doing' often maps to the imperfect. 'I lived there' can be "
            "either vivía (used to) or viví (for a finished period), depending on meaning."
        ),
        mandarin_bridge=(
            "Mandarin often uses 以前/那时候 + verb, or 着/在 for ongoing background. Spanish marks "
            "the difference in the verb ending: vivía vs viví."
        ),
        formula="-ar: -aba/-abas/-aba/-ábamos/-aban · -er/-ir: -ía/-ías/-ía/-íamos/-ían",
        focus_verbs=("hablar", "tener", "estar", "hacer"),
        tenses=("present", "imperfect", "future"),
        frames=(
            Frame("Cuando era niño, ___.", "When I was a child, I used to ___.", "The imperfect sets the background."),
            Frame("Antes ___.", "Before, I used to ___.", "Antes signals a habit in the past."),
            Frame("Estaba ___ cuando ___.", "I was ___ing when ___.", "Background + interrupting event."),
        ),
        form_notes=(
            FormNote("imperfect (hablaba, comía, vivía)", "Ongoing or habitual past: 'used to', 'was doing'."),
            FormNote("preterite (hablé, comí, viví)", "A completed event at a specific time."),
            FormNote("cuando + preterite", "The interrupting event is usually preterite: estaba comiendo cuando llamaste."),
        ),
        pitfall="Do not use the preterite for every past idea: habits and background need the imperfect.",
        choices=(
            ChoiceDrill("Cuando era niño, ___ mucho.", ("jugaba", "jugué", "jugar"), "jugaba", "A childhood habit uses the imperfect: jugaba."),
            ChoiceDrill("Antes ___ en Madrid.", ("vivía", "viví", "vivir"), "vivía", "Antes signals a habitual past: vivía."),
            ChoiceDrill("Estaba ___ cuando llamaste.", ("comiendo", "comí", "comer"), "comiendo", "The background action is estar + gerund."),
        ),
    ),
)

UNIT_TOTAL = len(UNITS)
_LEVEL_RANK = {"A1": 1, "A2": 2, "B1": 3, "B2": 4}


def level_rank(level: str) -> int:
    return _LEVEL_RANK.get(level.upper(), 1)


def units_for_level(level: str) -> tuple[Unit, ...]:
    rank = level_rank(level)
    eligible = tuple(unit for unit in UNITS if level_rank(unit.level) <= rank)
    return eligible or (UNITS[0],)


def unit_for_count(level: str, count: int) -> Unit:
    eligible = units_for_level(level)
    return eligible[max(0, count) % len(eligible)]


def unit_by_key(key: str) -> Unit | None:
    return next((unit for unit in UNITS if unit.key == key), None)


def unit_by_number(number: int) -> Unit | None:
    return next((unit for unit in UNITS if unit.number == number), None)


def resolve_unit(value: str, level: str = "A1") -> Unit | None:
    value = value.strip().lower()
    if not value:
        return None
    if value.isdigit():
        return unit_by_number(int(value))
    return unit_by_key(value)
