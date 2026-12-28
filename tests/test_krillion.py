"""Krillion: Vergleich der Antworten, Fragenliste, Regeln und API.

Gespielt wird mit einer kleinen erfundenen Liste. Die echte (questions/krillion.txt)
wird nur auf ihren Aufbau geprüft; wer hier mitliest, soll sie noch spielen können.
"""

import json
import sqlite3
import unittest
from unittest import mock

import krillion_engine as engine
from tests import support

arcade = support.arcade

TIERS = list(engine.TIERS)


def sample_sets(count=3):
    """Sätze mit sieben Fragen; je Stufe eine Antwort wie „krillion a0“ (Satz a, Frage 0)."""
    sets = []
    for letter in "abcdefgh"[:count]:
        questions = [engine.make_question(
            "Frage %s%d" % (letter, i), "Hinweis", [
                {"answer": "%s %s%d" % (tier, letter, i), "tier": tier, "aliases": []}
                for tier in TIERS]) for i in range(engine.ROUNDS)]
        sets.append({"id": "Satz %s" % letter, "questions": questions})
    return sets


def entry(answer, tier="plankton", *aliases):
    return {"answer": answer, "tier": tier, "aliases": list(aliases)}


class MatchTest(unittest.TestCase):
    # Alles erfunden; test_sample_gives_nothing_away achtet darauf.
    QUESTION = engine.make_question("Test", answers=[
        entry("Quorvaxin", "krillion", "Kworvaxin"), entry("Zwäb"), entry("Knauße", "rare"),
        entry("São Vélto und Grímpa", "krillion", "São Vélto"), entry("Die Plumpfflöte"),
        entry("T++"), entry("T"), entry("T#"), entry("Zirbelix 1", "plankton", "Zirbelix"),
        entry("Zirbelix 2"),
    ])

    def match(self, typed):
        found, exact = engine.match_answer(typed, self.QUESTION)
        return found and found["answer"], exact

    def test_spelling_variants_count(self):
        for answer, variants in {
            "Zwäb": ("Zwäb", "zwaeb", "ZWAB", " der Zwäb ", "Zwa\u0308b"),
            "Knauße": ("Knauße", "knausse", "KNAUSSE"),
            "São Vélto und Grímpa": ("Sao Velto and Grimpa", "São Vélto & Grímpa", "sao velto"),
            "Die Plumpfflöte": ("Plumpfflöte", "die plumpffloete", "die\u00a0Plumpfflöte"),
            "Quorvaxin": ("Kworvaxin",),
            "T++": ("t++",), "T": ("t",), "T#": ("T-Sharp",),
        }.items():
            for typed in variants:
                with self.subTest(typed=typed):
                    self.assertEqual(self.match(typed), (answer, True))

    def test_typos_are_only_suggested(self):
        self.assertEqual(self.match("Quorvaxni"), ("Quorvaxin", False))
        self.assertEqual(self.match("Zweb"), ("Zwäb", False))

    def test_short_unknown_and_ambiguous_input_finds_nothing(self):
        for typed in ("", "   ", "!!!", "xy", "Wumpold", "Zirbelix 3"):
            with self.subTest(typed=typed):
                self.assertEqual(self.match(typed), (None, False))

    def test_shared_name_gets_no_suggestion(self):
        """„Knorpf“ tragen zwei; der Tippfehler zu „Knorps“ wäre jemand ganz anderes."""
        question = engine.make_question("Test", answers=[
            entry("Zwilla Knorpf"), entry("Ombert Knorpf", "rare"), entry("Knorps", "krillion"),
            entry("Ombert Wuzzel", "rare", "Wuzzel", "Fips Plomm"), entry("Omberta", "krillion"),
            entry("Drulle Plomm"), entry("Plomms", "krillion")])
        for typed, expected in {
            "Knorpf": (None, False), "knorpf!": (None, False),
            # Gleicher Anfang oder gleiches Ende einer weiteren Schreibweise sperrt nichts.
            "Ombert": ("Omberta", False), "Plomm": ("Plomms", False),
            "Zwilla Knorpf": ("Zwilla Knorpf", True), "Wuzzel": ("Ombert Wuzzel", True),
            "Knorp": ("Knorps", False), "Zwilla Knorf": ("Zwilla Knorpf", False),
        }.items():
            with self.subTest(typed=typed):
                found, exact = engine.match_answer(typed, question)
                self.assertEqual((found and found["answer"], exact), expected)

    def test_helpers(self):
        self.assertEqual(sorted(engine.keys_for("Äther")), ["aether", "ather"])
        self.assertEqual(engine.distance("kitten", "sitting", 9), 3)
        self.assertEqual(engine.distance("kurz", "sehrvielaenger", 2), 3)
        # Umlaute sind keine Wortzeichen: „und“ davor oder danach steht für sich.
        self.assertEqual(engine.keys_for("grüund"), ["gru", "grue"])


class QuestionListTest(unittest.TestCase):
    def test_real_list_is_valid(self):
        sets = engine.load_sets()
        self.assertEqual(engine.validate_sets(sets), [])
        for s in sets:
            for number, question in enumerate(s["questions"], start=1):
                count = len(question["answers"])
                if count < 25:
                    self.fail("%s, Frage %d: %d Antworten, mindestens 25 müssen es sein"
                              % (s["id"], number, count))

    def test_sample_gives_nothing_away(self):
        """Die Beispielfrage oben verrät keine echte Antwort, auch bei einem Fehler nicht."""
        questions = [q for s in engine.load_sets() for q in s["questions"]]
        for number, item in enumerate(MatchTest.QUESTION["answers"], start=1):
            for word in [item["answer"]] + item["aliases"]:
                if any(engine.match_answer(word, q)[1] for q in questions):
                    self.fail("Eintrag %d der Beispielfrage steht in der echten Liste" % number)

    def test_every_word_of_the_real_list_is_recognised(self):
        for s in engine.load_sets():
            for number, question in enumerate(s["questions"], start=1):
                for item in question["answers"]:
                    for word in [item["answer"]] + item["aliases"]:
                        found, exact = engine.match_answer(word, question)
                        if found is not item or not exact:
                            self.fail("%s, Frage %d: „%s“ wird nicht erkannt" % (s["id"], number, word))

    def test_format(self):
        sets = engine.parse_questions(
            "// Notiz\n# Satz 1\n## Nenne eine Farbe\nHinweis: kurz\n"
            "Plankton: Rot | Blau\n  | Grün\nOne in a Krillion: Zinnober = Vermillon\n")
        question = sets[0]["questions"][0]
        self.assertEqual((sets[0]["id"], question["text"], question["hint"]),
                         ("Satz 1", "Nenne eine Farbe", "kurz"))
        self.assertEqual([a["answer"] for a in question["answers"]], ["Rot", "Blau", "Grün", "Zinnober"])
        self.assertEqual(question["answers"][3]["aliases"], ["Vermillon"])

    def test_mistakes_are_named(self):
        errors = "\n".join(engine.validate_sets(engine.parse_questions(
            "# A\n## Frage eins\nPlankton: Eins = Zwei | Drei\nRare: zwei | drei\n")))
        for text in ("1 statt 7 Fragen", "„zwei“ gehört zu „Eins“", "„drei“ gehört zu „Drei“",
                     "keine Antwort mit One in a Krillion"):
            self.assertIn(text, errors)
        for text, message in (("# A\n## Frage\nSelten: Eins", "Zeile 3: unbekannte Stufe"),
                              ("## Frage", "Frage ohne Satz"), ("# A\nPlankton: x", "keiner Frage")):
            with self.assertRaisesRegex(engine.QuestionError, message):
                engine.parse_questions(text)

    def test_browser_cannot_fetch_the_list(self):
        c = support.client()
        support.register(c)
        for path in ("/questions/krillion.txt", "/static/questions/krillion.txt",
                     "/static/../questions/krillion.txt", "/static/%2e%2e/questions/krillion.txt"):
            with self.subTest(path=path):
                self.assertEqual(c.get(path).status_code, 404)


class ChooseSetTest(unittest.TestCase):
    def test_a_set_returns_only_after_all_others(self):
        sets, plays, last, seen = sample_sets(5), {}, None, []
        for _ in range(15):
            last = engine.choose_set(sets, plays, last)
            plays[last] = plays.get(last, 0) + 1
            seen.append(last)
        for start in (0, 5, 10):
            self.assertEqual(len(set(seen[start:start + 5])), 5)
        self.assertNotIn(True, [a == b for a, b in zip(seen, seen[1:])])

    def test_single_set_may_repeat(self):
        self.assertEqual(engine.choose_set(sample_sets(1), {"Satz a": 3}, "Satz a"), "Satz a")


class RulesTest(unittest.TestCase):
    def test_a_game_has_seven_questions(self):
        self.assertEqual(engine.ROUNDS, 7)
        sets = sample_sets(1)
        for mode, count in (("solo", 1), ("duo", 2)):
            with self.subTest(mode=mode):
                team = [{"name": str(i), "buddy": "krill"} for i in range(count)]
                game, asked = engine.new_game("x", mode, "Satz a", team), 0
                while game["phase"] != "done":
                    for _ in range(count):
                        engine.answer(game, sets, game["round"], engine.active(game), skip=True)
                    engine.advance(game)
                    asked += 1
                self.assertEqual(asked, 7)


class ApiTest(unittest.TestCase):
    def setUp(self):
        self.sets = sample_sets()
        patcher = mock.patch.object(engine, "load_sets", return_value=self.sets)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.c = support.client()
        self.name = support.register(self.c)

    # -- Helfer ------------------------------------------------------------
    def post(self, path, status=200, client=None, **data):
        r = (client or self.c).post("/api/krillion/" + path, json=data)
        self.assertEqual(r.status_code, status, r.get_data(as_text=True))
        return r.get_json()

    def state(self, client=None):
        return (client or self.c).get("/api/krillion/state").get_json()

    def start(self, mode="solo", **data):
        return self.post("start", mode=mode, **data)["game"]

    def send(self, game, status=200, **data):
        body = {"game_id": game["id"], "round": game["round"], "player": game["active"], **data}
        return self.post("answer", status=status, **body)

    @staticmethod
    def best(game, tier="krillion"):
        return game["question"]["text"].replace("Frage", tier)

    def play_solo(self, game, tier="krillion"):
        for _ in range(engine.ROUNDS):
            self.assertEqual(self.send(game, answer=self.best(game, tier))["status"], "accepted")
            game = self.post("next", game_id=game["id"])["game"]
        return game

    def scores(self):
        db = sqlite3.connect(arcade.DB_PATH)
        self.addCleanup(db.close)
        return [r[0] for r in db.execute(
            "SELECT s.score FROM scores s JOIN users u ON u.id = s.user_id "
            "WHERE u.username = ? AND s.game = 'krillion' ORDER BY s.id", (self.name,))]

    # -- Allein ------------------------------------------------------------
    def test_solo_game_reaches_the_leaderboard(self):
        game = self.start()
        self.assertTrue(game["counted"])
        self.assertEqual([p["name"] for p in game["players"]], [self.name])
        game = self.play_solo(game)
        self.assertEqual((game["phase"], game["players"][0]["score"]), ("done", 700))
        self.assertEqual((game["standing"]["best"], game["standing"]["new_best"]), (700, True))
        self.assertEqual(self.scores(), [700])
        board = self.c.get("/api/leaderboard?game=krillion").get_json()
        self.assertIn({"username": self.name, "score": 700, "lines": 0, "level": 1}, board["leaderboard"])
        self.assertIn("Krillion", self.c.get("/").get_data(as_text=True))
        self.post("next", status=409, game_id=game["id"])   # kein zweiter Eintrag
        self.assertEqual(self.scores(), [700])

    def test_each_set_counts_once(self):
        for new in (2, 1, 0):
            game = self.start()
            self.assertTrue(game["counted"])
            self.assertEqual(self.state()["sets"], {"new": new, "total": 3})
            self.play_solo(game, "rare")
        game = self.play_solo(self.start())
        self.assertFalse(game["counted"])
        self.assertIsNone(game["standing"])
        self.assertEqual(self.scores(), [420, 420, 420])

    def test_quitting_uses_up_the_set(self):
        game = self.start()
        self.assertIsNone(self.post("quit", game_id=game["id"])["game"])
        self.assertEqual(self.state()["sets"]["new"], 2)
        self.assertEqual(self.scores(), [])

    def test_a_duo_uses_up_the_set_too(self):
        for _ in range(3):
            self.post("quit", game_id=self.start("duo")["id"])
        self.assertFalse(self.start()["counted"])

    def test_no_honor_points_alone(self):
        game = self.start()
        self.assertEqual(self.send(game, answer="frei erfunden", honor=True)["status"], "unknown")
        self.assertEqual(self.state()["game"]["phase"], "answer")

    def test_typo_is_suggested_and_not_rated(self):
        game = self.start()
        answer = self.best(game)
        reply = self.send(game, answer=answer.replace("krillion", "krilion"))
        self.assertEqual((reply["status"], reply["suggestion"]), ("suggestion", answer))
        self.assertEqual(reply["game"]["phase"], "answer")

    # -- Zu zweit ----------------------------------------------------------
    def test_duo_game(self):
        game = self.start("duo", players=[{"name": "egal"}, {"name": "  Gast   Zwei ", "buddy": "rare"}])
        self.assertEqual([p["name"] for p in game["players"]], [self.name, "Gast Zwei"])
        self.assertEqual(game["players"][1]["buddy"], "rare")
        expected = [0, 0]
        moves = [({"answer": None}, 100), ({"answer": "Selbst ausgedacht", "honor": True}, 60),
                 ({"skip": True}, 0)]
        for number in range(engine.ROUNDS):
            first, second = game["order"]
            self.assertEqual(first, number % 2)   # wer anfängt, wechselt
            self.assertEqual(game["active"], first)
            secret = self.best(game)
            self.send(dict(game, active=second), status=409, answer=secret)   # nicht an der Reihe

            one = self.send(game, answer=secret)
            self.assertEqual((one["game"]["phase"], one["game"]["active"]), ("answer", second))
            self.assertEqual([p["score"] for p in one["game"]["players"]], expected)
            self.assertNotIn(secret, json.dumps(one))   # bleibt verdeckt
            self.assertNotIn("Frage a%d" % (number + 1), json.dumps(one))
            self.post("next", status=409, game_id=game["id"])
            r = self.c.get("/api/krillion/answers?game_id=%s&round=%d" % (game["id"], number))
            self.assertEqual(r.status_code, 409)
            expected[first] += 100

            move, points = moves[number % len(moves)]
            move = dict(move, answer=secret) if "answer" in move and move["answer"] is None else move
            two = self.send(one["game"], **move)["game"]
            expected[second] += points
            self.assertEqual((two["phase"], two["active"]), ("reveal", None))
            shown = two["rounds"][number]
            self.assertEqual(shown["results"][second]["score"], points)
            self.assertEqual(shown["results"][second]["honor"], bool(move.get("honor")))
            given = {r["answer"] for r in shown["results"]}
            self.assertTrue(shown["missed"])
            for item in shown["missed"]:
                self.assertNotIn(item["answer"], given)
                self.assertGreaterEqual(engine.TIERS[item["tier"]][1], 60)
            self.assertEqual([p["score"] for p in two["players"]], expected)
            game = self.post("next", game_id=game["id"])["game"]
        self.assertEqual(game["phase"], "done")
        self.assertIsNone(game["standing"])
        self.assertEqual(self.scores(), [])   # ohne Leaderboard
        answers = self.c.get("/api/krillion/answers?game_id=%s&round=0" % game["id"]).get_json()["answers"]
        self.assertEqual([a["tier"] for a in answers], TIERS[::-1])

    def test_next_duo_starts_with_the_other_player(self):
        def finish(game):
            for _ in range(engine.ROUNDS):
                game = self.send(game, skip=True)["game"]
                game = self.send(game, skip=True)["game"]
                game = self.post("next", game_id=game["id"])["game"]
        game = self.start("duo")
        self.assertEqual(game["order"], [0, 1])
        finish(game)
        self.assertEqual(self.start("duo")["order"], [1, 0])

    def test_names(self):
        game = self.start("duo", players=[None, {"name": "x" * 40}])
        self.assertEqual(game["players"][1]["name"], "x" * engine.MAX_NAME)
        self.post("quit", game_id=game["id"])
        for players in (None, "quatsch", [], [{}, {"name": " "}], [{}, {"name": 7, "buddy": ["x"]}]):
            with self.subTest(players=players):
                game = self.start("duo", players=players)
                self.assertEqual(game["players"][1], {"name": "Spieler 2", "buddy": "schooler", "score": 0})
                self.post("quit", game_id=game["id"])
        reply = self.post("start", status=409, mode="duo", players=[{}, {"name": self.name.upper()}])
        self.assertEqual(reply["error"], "same_name")

    # -- Stand auf dem Server ------------------------------------------------
    def test_reload_continues_where_it_was(self):
        game = self.start()
        self.assertEqual(self.state()["game"], game)
        revealed = self.send(game, skip=True)["game"]
        self.assertEqual(self.state()["game"], revealed)

    def test_running_game_is_not_replaced(self):
        game = self.start()
        reply = self.post("start", status=409, mode="solo")
        self.assertEqual((reply["error"], reply["game"]["id"]), ("game_running", game["id"]))
        self.assertEqual(self.state()["sets"]["new"], 2)

    def test_simultaneous_starts_open_one_game(self):
        """Ein anderer Tab startet, während dieser noch seinen Fragensatz wählt."""
        def no_game():
            pass

        def finished_game():
            self.play_solo(self.start())

        def removed_set():
            game = self.start()
            self.sets[:] = [s for s in sample_sets(5) if s["id"][-1] != game["question"]["text"][-2]]

        choose = engine.choose_set
        for before in (no_game, finished_game, removed_set):
            with self.subTest(before=before.__name__):
                self.c = support.client()
                self.name = support.register(self.c)
                self.sets[:] = sample_sets()
                before()
                new, other = self.state()["sets"]["new"], []

                def slow(*args):
                    if not other:
                        other.append(None)   # der Start des anderen Tabs landet auch hier
                        other[0] = self.start()
                    return choose(*args)

                with mock.patch.object(engine, "choose_set", slow):
                    reply = self.post("start", status=409, mode="solo")
                self.assertEqual((reply["error"], reply["game"]), ("conflict", other[0]))
                self.assertEqual(self.state(), {"game": other[0], "sets": {**reply["sets"], "new": new - 1}})

    def test_second_tab_gets_the_current_state(self):
        game = self.start()
        self.send(game, skip=True)
        reply = self.send(game, status=409, skip=True)
        self.assertEqual((reply["error"], reply["game"]["phase"]), ("already_answered", "reveal"))

    def test_simultaneous_answers_count_once(self):
        game = self.start()
        original = engine.answer

        def slow(*args, **kwargs):
            db = sqlite3.connect(arcade.DB_PATH)   # ein zweiter Tab ist schneller
            db.execute("UPDATE krillion_games SET version = version + 1 WHERE id = ?", (game["id"],))
            db.commit()
            db.close()
            return original(*args, **kwargs)

        with mock.patch.object(engine, "answer", slow):
            self.assertEqual(self.send(game, status=409, skip=True)["error"], "conflict")
        self.assertEqual(self.state()["game"]["phase"], "answer")

    def test_games_of_other_accounts_are_out_of_reach(self):
        game = self.start()
        other = support.client()
        support.register(other)
        self.assertIsNone(self.state(other)["game"])
        for path, extra in (("answer", {"round": 0, "player": 0, "skip": True}), ("next", {})):
            self.assertEqual(self.post(path, status=409, client=other, game_id=game["id"], **extra)["error"],
                             "not_active")
        self.post("quit", client=other, game_id=game["id"])
        self.assertEqual(self.state()["game"]["id"], game["id"])

    def test_removed_set_ends_the_game(self):
        game = self.start()
        self.sets[:] = [s for s in sample_sets(4) if s["id"][-1] != game["question"]["text"][-2]]
        self.assertIsNone(self.state()["game"])
        self.assertTrue(self.start()["counted"])

    def test_bad_requests(self):
        game = self.start()
        for data in ({"round": "0", "player": 0}, {"round": False, "player": 0}, {"player": 1, "round": 0},
                     {"player": None, "round": 0}, {"player": False, "round": 0},
                     {"player": 0.0, "round": 0}, {"player": 0, "round": 0.0},
                     {"player": "0", "round": 0}, {"player": [0], "round": 0}):
            with self.subTest(data=data):
                self.post("answer", status=409, game_id=game["id"], skip=True, **data)
        for answer in (None, "  ", 5, ["x"]):
            self.assertEqual(self.send(game, status=409, answer=answer)["error"], "empty_answer")
        self.assertEqual(self.send(game, answer="x" * 5000)["status"], "unknown")
        for body in ("[]", "kaputt", '"x"', ""):
            for path in ("answer", "next"):
                r = self.c.post("/api/krillion/" + path, data=body, content_type="application/json")
                self.assertEqual(r.status_code, 409)
            r = self.c.post("/api/krillion/quit", data=body, content_type="application/json")
            self.assertEqual(r.status_code, 200)
        self.post("quit", game_id=game["id"])
        self.post("start", status=400, mode="trio")
        r = self.c.get("/api/krillion/answers?game_id=%s&round=x" % game["id"])
        self.assertEqual(r.status_code, 409)

    def test_login_is_required(self):
        c = support.client()
        for path in ("state", "answers"):
            self.assertEqual(c.get("/api/krillion/" + path).status_code, 401)
        for path in ("start", "answer", "next", "quit"):
            self.assertEqual(c.post("/api/krillion/" + path, json={}).status_code, 401)

    def test_deleting_the_account_deletes_the_game(self):
        self.start()
        admin = support.client()
        support.make_admin(support.register(admin))
        db = sqlite3.connect(arcade.DB_PATH)
        self.addCleanup(db.close)
        uid = db.execute("SELECT id FROM users WHERE username = ?", (self.name,)).fetchone()[0]
        with admin.session_transaction() as s:
            token = s["_csrf"]
        admin.post("/admin/users/%d/delete" % uid, data={"csrf_token": token})
        for table in ("krillion_games", "krillion_sets"):
            rows = db.execute("SELECT COUNT(*) FROM %s WHERE user_id = ?" % table, (uid,)).fetchone()[0]
            self.assertEqual(rows, 0, table)

    def test_page_shows_the_rules_from_the_engine(self):
        html = self.c.get("/games/krillion").get_data(as_text=True)
        rules = json.loads(html.split('id="kr-rules">')[1].split("</script>")[0])
        self.assertEqual([t["id"] for t in rules["tiers"]], TIERS)
        self.assertEqual((rules["bands"][0]["min"], rules["bands"][-1]["max"]), (0, 700))
        for before, after in zip(rules["bands"], rules["bands"][1:]):
            self.assertEqual(before["max"] + 1, after["min"])
        for name, score in engine.TIERS.values():
            self.assertIn("<dt>%s</dt><dd>%d</dd>" % (name, score), html)


if __name__ == "__main__":
    unittest.main()
