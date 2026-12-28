"""Krillion: Fragenliste, Vergleich der Antworten und Spielregeln.

Hier gibt es nichts nachzuspielen: Die Fragen und Antworten liegen nur auf dem
Server, und er wertet jede einzelne Antwort. Der Browser bekommt von einer
Frage nie mehr zu sehen, als view() herausgibt.

Der Stand einer Partie ist ein dict, das als JSON in die Tabelle
krillion_games passt. app.py lädt es, ruft eine Funktion von hier auf und
speichert es wieder.

    {
      "id": str, "mode": "solo" | "duo", "set_id": str,
      "counted": bool,                 # kommt ins Leaderboard
      "players": [{"name", "buddy"}],
      "starter": 0 | 1,                # wer die erste Frage zuerst beantwortet
      "round": 0..6, "phase": "answer" | "reveal" | "done",
      "rounds": [{"results": [Ergebnis | None, ...], "missed": [...]}, ...],
    }

Läuft mit Python 3.9 (Debian 11), also ohne match und ohne X | Y.
"""

import functools
import os
import random
import re
import unicodedata

QUESTIONS_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                              "questions", "krillion.txt")

ROUNDS = 7
MAX_NAME = 16      # Zeichen im Namen des zweiten Spielers
MAX_ANSWER = 80    # Zeichen je Antwort

# Stufen von häufig bis selten: id -> (Name, Punkte)
TIERS = {
    "plankton": ("Plankton", 10),
    "tooclever": ("Too Clever", 15),
    "schooler": ("Schooler", 30),
    "rare": ("Rare", 60),
    "deepcut": ("Deep Cut", 85),
    "krillion": ("One in a Krillion", 100),
}
HONOR_TIER = "rare"   # so viel zählt „Zählt trotzdem“

# Einordnung der Punkte allein: (ab, Stufe)
BANDS = ((0, "plankton"), (151, "schooler"), (251, "rare"), (351, "deepcut"), (450, "krillion"))

# Begleiter: id -> Name
BUDDIES = {
    "krill": "Krill",
    "schooler": "Fisch",
    "rare": "Kalmar",
    "deepcut": "Anglerfisch",
    "evil": "Hexenkrill",
}

_random = random.SystemRandom()


class QuestionError(Exception):
    """Die Fragenliste ist fehlerhaft."""


class RuleError(Exception):
    """Der Schritt passt nicht zum Stand der Partie. str() ist der API-Code."""


# --------------------------------------------------------------------------
# Vergleich von Eingabe und Antwort
# --------------------------------------------------------------------------
_ARTICLES = re.compile(r"^(?:der|die|das|den|ein|eine|einen|the|an|le|la|les|il) +")
# re.ASCII: Als Teil eines Wortes gelten hier nur a bis z, 0 bis 9 und _, Umlaute
# also nicht. Ohne das ergäben Einträge der Liste andere Schlüssel.
_AND = re.compile(r"&|\b(?:und|and)\b", re.ASCII)
_SPACE = re.compile(r"[\s\ufeff]+")
_LETTERS = str.maketrans({"ß": "ss", "æ": "ae", "œ": "oe", "ø": "o", "ł": "l",
                          "đ": "d", "ð": "d", "þ": "th", "ı": "i"})
_UMLAUTS = str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue"})
_ACCENTS = re.compile("[\u0300-\u036f]")
_REST = re.compile(r"[^a-z0-9]")


def _squash(text):
    """Kleinbuchstaben und Ziffern ohne Akzente, Leerzeichen und Satzzeichen."""
    text = unicodedata.normalize("NFKD", text.translate(_LETTERS))
    text = _ACCENTS.sub("", text).replace("+", "plus").replace("#", "sharp")
    return _REST.sub("", text)


def keys_for(value):
    """Alle Schreibweisen, unter denen ein Wort gilt: Umlaute als „a“ und „ae“,
    mit und ohne Artikel. „und“, „and“ und „&“ zählen nicht mit."""
    text = unicodedata.normalize("NFC", str(value)).lower()
    text = _SPACE.sub(" ", _AND.sub(" ", text)).strip()
    keys = []
    for form in (text, text.translate(_UMLAUTS)):
        for key in (_squash(form), _squash(_ARTICLES.sub("", form))):
            if key and key not in keys:
                keys.append(key)
    return keys


def distance(a, b, limit):
    """Tippfehler zwischen zwei Wörtern (Levenshtein), Abbruch oberhalb von limit."""
    if abs(len(a) - len(b)) > limit:
        return limit + 1
    row = list(range(len(b) + 1))
    for i, char in enumerate(a, start=1):
        following = [i]
        for j, other in enumerate(b, start=1):
            following.append(min(following[j - 1] + 1, row[j] + 1, row[j - 1] + (char != other)))
        if min(following) > limit:
            return limit + 1
        row = following
    return row[-1]


def _allowance(length):
    """Kurze Wörter müssen stimmen, ab 4 Zeichen gilt ein Tippfehler, ab 8 zwei."""
    return 0 if length < 4 else 1 if length < 8 else 2


def match_answer(typed, question):
    """(Antwort, True) bei einem Treffer, (Antwort, False) bei einem Tippfehler,
    sonst (None, False). Passt ein Tippfehler zu mehreren Antworten gleich gut,
    gibt es keinen Vorschlag, ebenso wenig bei einem Namen, den mehrere tragen."""
    typed_keys = keys_for(typed)
    for key, answer in question["keys"]:
        if key in typed_keys:
            return answer, True
    if not question["shared"].isdisjoint(typed_keys):
        return None, False

    best, best_steps, tie = None, None, False
    for key, answer in question["keys"]:
        for mine in typed_keys:
            limit = _allowance(len(mine))
            if not limit:
                continue
            steps = distance(mine, key, limit)
            if steps > limit:
                continue
            if best is None or steps < best_steps:
                best, best_steps, tie = answer, steps, False
            elif steps == best_steps and answer is not best:
                tie = True
    return (None if tie else best), False


# --------------------------------------------------------------------------
# Fragenliste (Format: siehe den Kopf von questions/krillion.txt)
# --------------------------------------------------------------------------
_TIER_BY_NAME = {name.lower(): tier for tier, (name, _score) in TIERS.items()}
_LABEL = re.compile(r"^([^:|=]+):\s*(.*)$")


def make_question(text, hint="", answers=()):
    """answers: Einträge {"answer", "tier", "aliases"}."""
    question = {"text": text, "hint": hint, "answers": list(answers)}
    question["keys"] = [(key, entry) for entry in question["answers"]
                        for word in [entry["answer"]] + entry["aliases"]
                        for key in keys_for(word)]
    question["shared"] = _shared_names(question["answers"])
    return question


def _shared_names(answers):
    """Womit mehrere Antworten enden, etwa ein Nachname. Weitere Schreibweisen zählen nicht."""
    seen, shared = set(), set()
    for entry in answers:
        own = set(keys_for(entry["answer"].split()[-1]))
        shared |= seen & own
        seen |= own
    return frozenset(shared)


def parse_questions(text):
    """Liest die Liste. Wirft QuestionError mit der Zeilennummer."""
    sets, current, raw_question, tier = [], None, None, None
    for number, raw in enumerate(text.splitlines(), start=1):
        line = raw.strip()

        def fail(message):
            raise QuestionError("Zeile %d: %s" % (number, message))

        if not line or line.startswith("//"):
            continue
        if line.startswith("## "):
            if current is None:
                fail("Frage ohne Satz darüber")
            raw_question, tier = {"text": line[3:].strip(), "hint": "", "answers": []}, None
            current["questions"].append(raw_question)
            continue
        if line.startswith("# "):
            current, raw_question = {"id": line[2:].strip(), "questions": []}, None
            sets.append(current)
            continue
        if raw_question is None:
            fail("Zeile gehört zu keiner Frage")

        label = _LABEL.match(line)
        name = label.group(1).strip().lower() if label else None
        rest = line
        if name == "hinweis":
            raw_question["hint"] = label.group(2).strip()
            continue
        if name in _TIER_BY_NAME:
            tier, rest = _TIER_BY_NAME[name], label.group(2)
        elif tier is None:
            fail("unbekannte Stufe „%s“" % (label.group(1) if label else line))
        for part in rest.split("|"):
            words = [word.strip() for word in part.split(" = ") if word.strip()]
            if words:
                raw_question["answers"].append(
                    {"answer": words[0], "tier": tier, "aliases": words[1:]})
    for entry in sets:
        entry["questions"] = [make_question(**q) for q in entry["questions"]]
    return sets


def validate_sets(sets):
    """Alle Fehler als lesbare Sätze; leer heißt in Ordnung."""
    errors, ids, texts = [], set(), set()
    for entry in sets:
        if entry["id"] in ids:
            errors.append("%s: Name doppelt vergeben" % entry["id"])
        ids.add(entry["id"])
        if len(entry["questions"]) != ROUNDS:
            errors.append("%s: %d statt %d Fragen" % (entry["id"], len(entry["questions"]), ROUNDS))
        for question in entry["questions"]:
            where = "%s, „%s“" % (entry["id"], question["text"])
            if question["text"] in texts:
                errors.append("%s: Frage doppelt" % where)
            texts.add(question["text"])
            errors.extend("%s: %s" % (where, problem) for problem in _question_problems(question))
    if not sets:
        errors.append("Die Liste enthält keinen Satz")
    return errors


def _question_problems(question):
    owner = {}   # Schreibweise -> Antwort, zu der sie gehört
    for entry in question["answers"]:
        own = {}
        for word in [entry["answer"]] + entry["aliases"]:
            keys = keys_for(word)
            if not keys:
                yield "„%s“ enthält keine Buchstaben oder Ziffern" % word
            for index, key in enumerate(keys):
                if key in owner:
                    yield "„%s“ gehört zu „%s“ und „%s“" % (word, owner[key], entry["answer"])
                if index == 0 and own.get(key, word) != word:
                    yield "Variante „%s“ ist überflüssig, „%s“ deckt sie ab" % (word, own[key])
                own.setdefault(key, word)
        for key in own:
            owner[key] = entry["answer"]
    for tier in ("plankton", "krillion"):
        if not any(entry["tier"] == tier for entry in question["answers"]):
            yield "keine Antwort mit %s" % TIERS[tier][0]


@functools.lru_cache(maxsize=1)
def load_sets():
    """Die geprüfte Liste. Erst beim ersten Aufruf gelesen: Ein Fehler darin
    trifft nur Krillion, nicht die übrigen Spiele."""
    with open(QUESTIONS_FILE, encoding="utf-8") as fh:
        sets = parse_questions(fh.read())
    errors = validate_sets(sets)
    if errors:
        raise QuestionError("Fehler in %s:\n%s" % (QUESTIONS_FILE, "\n".join(errors)))
    return sets


# --------------------------------------------------------------------------
# Spielregeln
# --------------------------------------------------------------------------
def choose_set(sets, plays, last=None):
    """Name des nächsten Satzes: einer von denen, die am seltensten dran waren,
    nie zweimal hintereinander derselbe. plays: {Name: wie oft gespielt}."""
    ids = [entry["id"] for entry in sets]
    open_ids = [i for i in ids if i != last] or ids
    fewest = min(plays.get(i, 0) for i in open_ids)
    return _random.choice([i for i in open_ids if plays.get(i, 0) == fewest])


def clean_players(mode, username, players):
    """Der erste Spieler heißt immer wie der Account. RuleError bei gleichen Namen."""
    raw = players if isinstance(players, list) else []
    buddies = list(BUDDIES)
    team = []
    for index in range(1 if mode == "solo" else 2):
        entry = raw[index] if index < len(raw) and isinstance(raw[index], dict) else {}
        name = username
        if index:
            typed = entry.get("name")
            name = " ".join(typed.split())[:MAX_NAME] if isinstance(typed, str) else ""
            name = name or "Spieler 2"
        buddy = entry.get("buddy")
        team.append({"name": name, "buddy": buddy if buddy in buddies else buddies[index]})
    if len(team) == 2 and team[0]["name"].casefold() == team[1]["name"].casefold():
        raise RuleError("same_name")
    return team


def new_game(game_id, mode, set_id, team, counted=False, starter=0):
    game = {"id": game_id, "mode": mode, "set_id": set_id, "counted": counted,
            "players": team, "starter": starter if mode == "duo" else 0,
            "round": 0, "phase": "answer", "rounds": []}
    _open_round(game)
    return game


def _open_round(game):
    game["rounds"].append({"results": [None] * len(game["players"]), "missed": []})


def _questions(game, sets):
    return next(entry["questions"] for entry in sets if entry["id"] == game["set_id"])


def is_current(game, sets):
    """Gibt es den Satz der Partie noch (nach einem Update der Liste)?"""
    return any(entry["id"] == game["set_id"] for entry in sets)


def order(game):
    """Reihenfolge der Spieler in dieser Runde; wer anfängt, wechselt jede Frage."""
    count = len(game["players"])
    return [(game["starter"] + game["round"] + i) % count for i in range(count)]


def active(game):
    """Wer gerade antwortet; None nach dem Aufdecken."""
    if game["phase"] != "answer":
        return None
    results = game["rounds"][game["round"]]["results"]
    return next((player for player in order(game) if results[player] is None), None)


def score_of(game, player):
    return sum(r["results"][player]["score"] for r in game["rounds"] if r["results"][player])


def _choose_missed(question, results):
    """Bis zu drei seltene Antworten, auf die niemand kam: je eine der oberen Stufen."""
    given = {result["answer"] for result in results}
    missed = []
    for tier in ("krillion", "deepcut", "rare"):
        left = [e["answer"] for e in question["answers"]
                if e["tier"] == tier and e["answer"] not in given]
        if left:
            missed.append({"answer": _random.choice(left), "tier": tier})
    return missed


def answer(game, sets, round_no, player, typed=None, skip=False, honor=False):
    """Wertet eine Eingabe und ändert game nur, wenn sie zählt.

    Liefert (Status, Vorschlag). Status: accepted, unknown (nicht in der Liste)
    oder suggestion (Tippfehler). „Zählt trotzdem“ (honor) gibt es nur zu zweit:
    Allein bekäme damit jede beliebige Eingabe Punkte fürs Leaderboard."""
    # type() statt isinstance(): Auch False und 0.0 sind gleich 0.
    if (type(round_no) is not int or type(player) is not int
            or round_no != game["round"] or player != active(game)):
        raise RuleError("already_answered")
    question = _questions(game, sets)[game["round"]]

    if skip:
        result = {"answer": None, "tier": None, "score": 0, "honor": False}
    else:
        typed = typed.strip()[:MAX_ANSWER] if isinstance(typed, str) else ""
        if not typed:
            raise RuleError("empty_answer")
        entry, exact = match_answer(typed, question)
        if exact:
            tier = entry["tier"]
            result = {"answer": entry["answer"], "tier": tier, "score": TIERS[tier][1], "honor": False}
        elif honor and game["mode"] == "duo":
            result = {"answer": typed, "tier": HONOR_TIER, "score": TIERS[HONOR_TIER][1], "honor": True}
        elif entry:
            return "suggestion", entry["answer"]
        else:
            return "unknown", None

    current = game["rounds"][game["round"]]
    current["results"][player] = result
    if active(game) is None:
        game["phase"] = "reveal"
        current["missed"] = _choose_missed(question, current["results"])
    return "accepted", None


def advance(game):
    """Nächste Frage oder, nach der letzten, das Ende der Partie."""
    if game["phase"] != "reveal":
        raise RuleError("not_revealed")
    if game["round"] + 1 < ROUNDS:
        game["round"] += 1
        game["phase"] = "answer"
        _open_round(game)
    else:
        game["phase"] = "done"


def view(game, sets):
    """Was der Browser wissen darf: Die erste Antwort bleibt verdeckt, bis alle
    geantwortet haben, und spätere Fragen kommen gar nicht vor."""
    questions = _questions(game, sets)
    now = questions[game["round"]]
    rounds = game["rounds"][:game["round"]] if game["phase"] == "answer" else game["rounds"]
    scores = [sum(r["results"][i]["score"] for r in rounds) for i in range(len(game["players"]))]
    return {
        "id": game["id"],
        "mode": game["mode"],
        "counted": game["counted"],
        "phase": game["phase"],
        "round": game["round"],
        "active": active(game),
        "order": order(game),
        "answered": [r is not None for r in game["rounds"][game["round"]]["results"]],
        "players": [dict(p, score=scores[i]) for i, p in enumerate(game["players"])],
        "question": {"text": now["text"], "hint": now["hint"]},
        "rounds": [dict(r, question=questions[i]["text"]) for i, r in enumerate(rounds)],
    }


def answers_of(game, sets, round_no):
    """Alle gültigen Antworten einer Frage, seltene zuerst. Erst nach dem Aufdecken."""
    if (isinstance(round_no, bool) or not isinstance(round_no, int)
            or not 0 <= round_no < len(game["rounds"])
            or (round_no == game["round"] and game["phase"] == "answer")):
        raise RuleError("not_revealed")
    question = _questions(game, sets)[round_no]
    return sorted(({"answer": e["answer"], "tier": e["tier"]} for e in question["answers"]),
                  key=lambda e: (-TIERS[e["tier"]][1], _squash(e["answer"].lower())))
