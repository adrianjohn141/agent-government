"""Behavior tests use real days and saves with only model responses substituted."""

import json
import unittest
from copy import deepcopy
from dataclasses import replace

from tests.fake_model import FakeModel, speaker
from town import civic, dealings, learning, mind, strategy
from town.day import MOST_PROMPT, Day
from town.people import call_newcomers, starting_town
from town.record import Record, snapshot
from town.work import Work, live_day, makes, possible_work
from town.world import STORE, Child, Law, town_from_dict, town_to_dict


def only(name, value, otherwise="none"):
    return lambda role, _: value if speaker(role) == name else otherwise


class Society(unittest.TestCase):
    def setUp(self):
        self.db = Record(":memory:")
        self.addCleanup(self.db.close)
        self.start = self.db.load_town(starting_town)
        self.day = Day(self.start, self.db, FakeModel())
        self.day._wake()
        self.s = self.day.town.society
        self.m = self.s["minds"]["Tamsin"]

    def act(self, who, what, other="Odo", **kw):
        civic.act(
            self.day,
            who,
            dict(
                {
                    "initiative": what,
                    "with_person": other,
                    "resource": "food",
                    "quantity": 2,
                    "within": 2,
                    "skill": "farm",
                    "topic_detail": "Grain guild",
                },
                **kw,
            ),
        )

    def test_old_save_replay_and_isolation(self):
        old = town_to_dict(self.start)
        old.pop("society")
        original = town_from_dict(old)
        first = Day(original, self.db, FakeModel()).live()
        saved = deepcopy(first)
        unfinished = Day(first, self.db, FakeModel())
        unfinished._wake()
        dealings.theft(unfinished, "Odo", "Tamsin", "food")
        self.assertEqual(first, saved)
        self.assertNotIn("society", snapshot(first))
        self.assertEqual(self.db.load_town(None), saved)
        again = Day(first, self.db, FakeModel()).live()
        self.assertEqual(self.db.load_town(None), again)
        self.assertEqual(len(self.db.biography("Tamsin")["psychology"]["timeline"]), 2)
        self.assertEqual(again, Day(first, self.db, FakeModel()).live())

    def test_unwitnessed_theft_and_whisper_privacy(self):
        from unittest.mock import patch

        with patch("town.dealings.day_luck") as luck:
            luck.return_value.random.return_value = 0.9
            dealings.theft(self.day, "Odo", "Tamsin", "food")
        for n in ("Tamsin", "Wren"):
            self.assertFalse(self.s["minds"][n]["beliefs"])
            self.assertNotIn("I stole", learning.context(self.day.town, n, "food"))
        self.assertIn("I stole", learning.context(self.day.town, "Odo", "food"))
        dealings.whisper(self.day, "Wren", "Odo", "secret123")
        self.assertNotIn("secret123", learning.context(self.day.town, "Tamsin", "food"))
        self.assertIn("secret123", learning.context(self.day.town, "Odo", "food"))
        self.assertNotIn("secret123", self.day._so_far())

    def test_recall_preserves_important_history(self):
        mind.remember(self.m, 1, "loss", "Odo died during winter", "Odo", 100)
        for d in range(2, 600):
            mind.remember(self.m, d, "meal", "ordinary meal", "", 20)
        self.assertIn("Odo died", mind.recall(self.m, 600, "winter"))
        self.assertEqual(96, len(self.m["memories"]))
        self.assertEqual(599, self.m["memories"][-1]["day"])

    def test_love_and_resentment_can_coexist(self):
        for _ in range(6):
            mind.company(self.day.town, "Tamsin", "Odo")
        for _ in range(3):
            mind.change(self.day.town, "Tamsin", "Odo", -2, "betrayal")
        b = self.m["bonds"]["Odo"]
        self.assertGreater(b["affection"], b["trust"])
        self.assertGreater(self.m["emotions"]["hatred"], 0)
        self.assertGreater(self.m["emotions"]["love"], 0)
        self.assertNotIn("Tamsin", self.s["minds"]["Odo"]["bonds"])
        before = b["resentment"]
        self.act("Tamsin", "forgive")
        self.assertLess(b["resentment"], before)
        mind.observe(self.day.town, 2, "death", "Town", "Odo the builder has died.", None)
        grief = self.m["emotions"]["grief"]
        self.assertGreater(grief, 40)
        mind.dawn(self.day.town)
        self.assertLess(self.m["emotions"]["grief"], grief)

    def test_hunger_raises_reserve_and_revises_advice(self):
        t = self.day.town
        p = replace(t.person("Tamsin"), items={"food": 0})
        t = replace(t.with_person(p), weather="clear")
        works = {n: Work("rest") for n in t.names()}
        learning.predict(self.m, 1, "rest", 90, "expected a meal", "clear")
        after, reports, _ = live_day(t, "clear", works, lambda: 1)
        learning.outcomes(after, works, reports)
        self.assertEqual(self.m["reserve"], 6)
        self.assertEqual(self.m["history"][-1]["error"], 90)
        self.assertGreater(self.m["emotions"]["regret"], 0)
        self.assertIn("6 food", learning.context(after, p.name, "trade"))
        jobs = possible_work(p, t, "clear")
        self.assertEqual(strategy.advice(t, p, jobs)[0], "farm")
        # Equalize yields to isolate the effect of past outcomes.
        p = replace(p, job="builder")
        self.s["resources"]["soil"] = 40
        for _ in range(4):
            learning.learn(self.m, 1, "farm in clear", False)
            learning.learn(self.m, 1, "forage in clear", True)
        self.assertEqual(strategy.advice(t, p, jobs)[0], "forage")

    def test_pledge_end_to_end(self):
        def run(t, action):
            return Day(
                t, self.db, FakeModel(initiative=only("Tamsin", action), with_person="Odo", quantity=2, within=1)
            ).live()

        t = run(self.start, "promise")
        t = run(t, "none")
        t = run(t, "pay")
        self.assertEqual(t.society["contracts"][0]["status"], "paid")
        rows = [r for r in t.society["minds"]["Odo"]["history"] if r.get("contract")]
        self.assertEqual(len(rows), 3)
        self.assertIn("Overdue", rows[1]["outcome"])
        self.assertFalse(any(e["unresolved"] for e in t.society["minds"]["Odo"]["memories"]))

    def test_loans_need_consent_and_cannot_duplicate(self):
        self.act("Tamsin", "grant loan")
        self.assertFalse(self.s["contracts"])
        self.act("Odo", "request loan", "Tamsin")
        self.act("Tamsin", "grant loan")
        self.act("Tamsin", "grant loan")
        self.assertEqual(len(self.s["contracts"]), 1)
        self.assertEqual(self.day.town.person("Tamsin").items["food"], 10)
        self.act("Tamsin", "extend")
        self.assertEqual(self.s["contracts"][0]["due"], 5)
        self.act("Tamsin", "forgive debt")
        self.assertEqual(self.s["contracts"][0]["status"], "forgiven")

    def test_law_creates_auditable_obligation(self):
        self.day.town = replace(
            self.day.town, law=Law("Tamsin", "Relief", rule="give 3 food to Common store in 5 days")
        )
        civic.enact(self.day)
        self.act("Tamsin", "pay", STORE, quantity=3)
        self.assertEqual(self.s["contracts"][0]["status"], "paid")
        self.assertEqual(self.day.town.store["food"], 3)

    def test_institutions_conserve_money(self):
        self.s["projects"]["bank"] = 40
        self.act("Odo", "deposit", "Tamsin")
        self.assertEqual(self.day.town.person("Odo").items["coins"], 4)
        self.act("Odo", "withdraw", "Tamsin", quantity=3)
        self.assertEqual(self.s["treasury"]["Odo"], 2)
        self.act("Odo", "withdraw", "Tamsin")
        self.assertEqual(self.day.town.person("Odo").items["coins"], 6)
        self.act("Odo", "insure", "Tamsin")
        self.day.town = self.day.town.with_person(replace(self.day.town.person("Odo"), health=4))
        civic.generations(self.day)
        self.assertEqual(self.day.town.person("Odo").items["coins"], 6)
        self.assertEqual(self.s["treasury"]["#insurance"], 0)

    def test_teacher_and_culture(self):
        self.m["skills"]["farm"] = 60
        self.act("Odo", "paid training", "Tamsin")
        self.act("Tamsin", "teach")
        self.assertGreater(self.s["minds"]["Odo"]["skills"]["farm"], 0)
        self.assertEqual(self.day.town.person("Tamsin").items["coins"], 4)
        self.act("Tamsin", "join")
        self.act("Tamsin", "found custom")
        self.act("Odo", "observe custom", "Tamsin")
        self.assertEqual(self.s["customs"]["Grain guild"]["followers"], ["Tamsin", "Odo"])
        self.act("Tamsin", "cooperate")
        self.assertFalse(self.s["alliances"])
        self.act("Odo", "cooperate", "Tamsin")
        self.assertTrue(self.s["alliances"])
        self.act("Odo", "leave business", "Tamsin")
        self.assertFalse(self.s["alliances"])

    def test_education_carried_into_adulthood(self):
        child = Child("Ada", 0, ("Odo", "Tamsin"), "farmer")
        self.day.day = 170
        self.day.town = replace(self.day.town, day=170, children=(child,), lineage={"Ada": child.parents})
        self.m["skills"]["farm"] = 60
        mind.remember(self.m, 168, "law", "Food reserve established", "Odo", 80, "public record")
        civic.generations(self.day)
        next_day = Day(replace(self.day.town, day=179), self.db, FakeModel())
        next_day._wake()
        ada = next_day.town.society["minds"]["Ada"]
        self.assertGreater(ada["skills"]["farm"], 0)
        self.assertIn("Food reserve established", str(ada["memories"]))
        self.assertNotIn("Ada", next_day.town.society["education"])

    def test_regeneration_and_investment(self):
        t = self.day.town
        p = t.person("Tamsin")
        baseline = makes(p, "farm", t, "clear")
        self.s["resources"]["soil"] = 0
        self.assertEqual(makes(p, "farm", t, "clear"), baseline - 2)
        self.assertNotIn("build school", possible_work(t.person("Odo"), t, "clear"))
        self.s["discoveries"]["school"] = {"day": 1, "by": "Odo"}
        t, _, _ = live_day(t, "clear", {"Odo": Work("build school"), "Wren": Work("restore soil")}, lambda: 1)
        self.assertEqual(t.society["projects"]["school"], 60)
        self.assertEqual(t.society["resources"]["soil"], 20)
        self.assertEqual(t.person("Odo").items["timber"], 8)
        self.assertEqual(self.s["resources"]["soil"], 0)

    def test_maximum_town_prompts(self):
        t, _ = call_newcomers(self.start, 11, "hunter", "", 1)
        model = FakeModel(
            propose="yes",
            speech=lambda role, prompt: speaker(role) + " proposes " + "x" * 600,
            rule="z" * 200,
            title="x" * 60,
        )
        Day(t, self.db, model).live()
        self.assertLessEqual(max(len(a) + len(b) for a, b in model.seen), MOST_PROMPT)

    def test_new_runtime_is_json_safe(self):
        after = Day(self.start, self.db, FakeModel()).live()
        self.assertEqual(after, town_from_dict(json.loads(json.dumps(town_to_dict(after)))))

    def test_overturned_conviction_is_linked_to_appeal(self):
        self.day.ask = FakeModel(guilty="yes", punishment="warning", overturn="yes")
        dealings.hold_trial(self.day, [("Wren", "Odo", "theft", "I heard a rumour")])
        self.assertEqual(self.s["cases"][0]["penalty"], "warning")
        self.act("Odo", "appeal", "Wren", topic_detail="Wren now disputes the claim")
        self.assertEqual(self.s["cases"][0]["appeal"], "overturned")
        linked = [r["action"] for r in self.s["minds"]["Odo"]["history"] if r.get("chain") == "trial:1:Odo"]
        self.assertEqual(linked, ["accusation", "judgment", "appeal"])
        self.assertEqual(self.m["reputation"]["Odo"]["crime"], 0)

    def test_observed_and_reported_claims_remain_distinct(self):
        mind.claim(self.m, 1, "Tamsin", "I saw Odo take food", "Odo", "witness")
        mind.claim(self.m, 1, "Wren", "Odo was elsewhere", "Odo")
        self.act("Tamsin", "investigate")
        witness, report = self.m["beliefs"]
        self.assertEqual(witness["confidence"], 100)
        self.assertLess(report["confidence"], 100)
        self.assertIn(report["id"], witness["alternatives"])
        self.assertIn(witness["id"], report["alternatives"])
        self.assertFalse(self.s["minds"]["Odo"]["beliefs"])

    def test_consent_separation_and_private_attraction(self):
        self.act("Tamsin", "admire")
        self.assertTrue(self.m["bonds"]["Odo"]["attraction"])
        self.assertNotIn("admire", self.day._so_far())
        self.act("Tamsin", "marry")
        self.assertNotIn("married", self.m["bonds"]["Odo"])
        for _ in range(3):
            dealings.evening(self.day, {"Tamsin": "Odo", "Odo": "Tamsin"})
        self.act("Tamsin", "marry")
        self.assertFalse(self.m["bonds"]["Odo"].get("married"))
        self.act("Odo", "marry", "Tamsin")
        self.assertTrue(self.m["bonds"]["Odo"]["married"])
        self.act("Tamsin", "separate")
        self.assertFalse(self.day.town.person("Odo").partner)
        self.assertTrue(self.m["bonds"]["Odo"]["former"])
        self.assertFalse(self.m["bonds"]["Odo"]["married"])

    def test_goals_morals_and_political_history(self):
        model = FakeModel(
            propose=only("Odo", "yes", "no"),
            plan_1="yes",
            food_share=1,
            goal="save 50 coins",
            principle="compassion",
            reconsider="reinforced",
            priority=80,
            horizon="lifetime",
            initiative="join",
            topic_detail="Civic reform",
        )
        t = Day(self.start, self.db, model).live()
        m = t.society["minds"]["Tamsin"]
        self.assertEqual(m["values"]["compassion"], self.m["values"]["compassion"] + 2)
        self.assertEqual(m["goals"][0]["progress"], 8)
        self.assertEqual(m["faction"], "Civic reform")
        links = [r["action"] for r in m["history"] if r.get("chain") == "law:1"]
        for action in ("private ballot", "law", "required share"):
            self.assertIn(action, links)
        self.assertIn("Tamsin", t.society["movements"]["Civic reform"])

    def test_biography_after_death_and_savings_inheritance(self):
        p = replace(self.day.town.person("Tamsin"), health=1, items={"food": 0, "coins": 0}, partner="Odo")
        self.s["treasury"]["Tamsin"] = 12
        t = self.day.town.with_person(p)
        after = Day(t, self.db, FakeModel(work="rest")).live()
        self.assertNotIn("Tamsin", after.names())
        self.assertGreaterEqual(after.person("Odo").items["coins"], 18)
        Day(after, self.db, FakeModel()).live()
        bio = self.db.biography("Tamsin")
        self.assertEqual(bio["status"], "dead")
        self.assertEqual(bio["psychology"]["mind"]["ended"], 2)
        self.assertIn("estate", [r["action"] for r in bio["psychology"]["timeline"][-1]["history"]])

    def test_skill_mastery_and_resource_costs(self):
        p = self.day.town.person("Tamsin")
        base = makes(p, "farm", self.day.town, "clear")
        for i in range(80):
            mind.practice(self.m, "farm", i)
        self.assertGreater(makes(p, "farm", self.day.town, "clear"), base)
        self.m["skills"]["heal"] = 45
        self.act("Tamsin", "change job", skill="heal")
        self.assertEqual(self.day.town.person("Tamsin").job, "healer")
        from unittest.mock import patch

        with patch("town.environment.day_luck") as luck:
            luck.return_value.randrange.return_value = 0
            t, _, _ = live_day(self.day.town, "clear", {"Odo": Work("research irrigation")}, lambda: 1)
        self.assertIn("irrigation", t.society["discoveries"])
        self.assertEqual(t.person("Odo").items["timber"], 8)
        t, _, _ = live_day(t, "clear", {"Odo": Work("build irrigation")}, lambda: 1)
        self.assertEqual(t.person("Odo").items["timber"], 6)
        self.assertGreater(makes(p, "farm", t, "clear"), base)

    def test_unrelated_people_cannot_read_others_predictions(self):
        model = FakeModel(thought=only("Tamsin", "private-forecast"), lesson=only("Tamsin", "trial-lesson"))
        town = Day(self.start, self.db, model).live()
        self.assertNotIn("private-forecast", str(snapshot(town)))
        self.assertNotIn("trial-lesson", learning.context(town, "Wren", "work"))
        self.assertIn("trial-lesson", learning.context(town, "Tamsin", "work"))

    def test_repeated_deals_adjust_estimate_and_never_guarantee_success(self):
        for _ in range(5):
            outcome = strategy.risk(self.m, 1, "trade", -1, False, "Odo")
        self.assertLess(outcome["forecast"]["chance"], 25)
        self.assertGreater(outcome["forecast"]["chance"], 0)
        unrelated = strategy.risk(self.m, 1, "trade", -1, False, "Wren")
        self.assertEqual(unrelated["forecast"]["chance"], 50)

    def test_personal_ambition_is_a_self_report(self):
        t = Day(
            self.start,
            self.db,
            FakeModel(
                goal="personal",
                ambition="Start a new harvest holiday",
                self_assessment=45,
                horizon="legacy",
                priority=98,
            ),
        ).live()
        goal = t.society["minds"]["Odo"]["goals"][0]
        self.assertEqual(goal["title"], "Start a new harvest holiday")
        self.assertEqual(goal["progress"], 45)
        t = Day(t, self.db, FakeModel(self_assessment=100)).live()
        self.assertEqual(t.society["minds"]["Odo"]["goals"], [])
        self.assertIn("self-reported completion", str(t.society["minds"]["Odo"]["history"]))
        self.assertFalse(t.society["customs"])

    def test_advice_never_overrides_free_choice(self):
        t = Day(self.start, self.db, FakeModel(work="rest", chance=85)).live()
        r = t.society["minds"]["Tamsin"]["history"][-1]
        self.assertNotEqual("rest", r["forecast"]["suggested"])
        self.assertEqual("rest", r["action"])
        self.assertEqual(85, r["forecast"]["chance"])

    def test_real_maximum_with_long_instructions_and_all_offices(self):
        from town.world import Person

        people = tuple(
            Person(
                f"Resident number {i:03d}",
                "farmer",
                ("a" * 200,) * 10,
                {"food": 6},
                diary=("b" * 250,) * 10,
                story="c" * 600,
                notes=("d" * 200,) * 6,
            )
            for i in range(20)
        )
        t = replace(self.day.town, people=people, society={})
        d = Day(t, self.db, FakeModel())
        mind.dawn(d.town)
        names = d.town.names()
        plans = [
            Law(
                n,
                "x" * 60,
                method="council",
                rule="x" * 200,
                council=tuple(names[:5]),
                council_name="c" * 30,
                posts={k: (n, "y" * 30) for k in ("work_chief", "storekeeper", "secretary")},
            )
            for n in names
        ]
        d._vote(plans)
        self.assertTrue(all(len(a) + len(b) <= MOST_PROMPT for a, b in d.ask.seen))
        self.assertTrue(all("Plan 20 by" in b and a.startswith("You are") for a, b in d.ask.seen))

    def test_archived_history_survives_active_memory_cap(self):
        for i in range(160):
            mind.remember(self.m, self.day.day, "event", str(i), weight=50)
            learning.record(self.m, self.day.day, "decision", str(i))
        self.db.finish_day(self.day.town, "Busy day")
        sample = self.db.biography("Tamsin")["psychology"]["timeline"][0]
        self.assertEqual(len(sample["history"]), 160)
        self.assertGreaterEqual(len(sample["memories"]), 160)
        self.assertEqual(len(self.m["memories"]), 96)

    def test_memory_private_after_interrupted_day(self):
        t = Day(self.start, self.db, FakeModel()).live()
        before = self.db.biography("Wren")["psychology"]
        d = Day(t, self.db, FakeModel())
        d._wake()
        dealings.whisper(d, "Odo", "Wren", "tentative story")
        d._show()
        self.assertEqual(before, self.db.biography("Wren")["psychology"])
        replay = Day(t, self.db, FakeModel()).live()
        self.assertNotIn("tentative story", str(replay))

    def test_knowledge_and_repeated_learning(self):
        t = self.start
        for _ in range(5):
            t = Day(t, self.db, FakeModel(work="farm")).live()
        m = t.society["minds"]["Tamsin"]
        self.assertEqual(sum(f["count"] for f in m["knowledge"].values()), 5)
        self.assertGreater(m["skills"]["farm"], 15)
        self.assertGreater(sum(f["wins"] for f in m["strategies"].values()), 0)
        self.assertIn("Observed production", learning.context(t, "Tamsin", "work"))

    def test_public_records_and_private_whispers_have_distinct_provenance(self):
        self.act("Tamsin", "share", topic_detail="I suspect the leader")
        self.assertNotIn("I suspect", self.day._so_far())
        self.assertIn("I suspect", str(self.s["minds"]["Odo"]["beliefs"]))
        self.assertNotIn("I suspect", str(self.s["minds"]["Wren"]["beliefs"]))
        self.act("Tamsin", "campaign", topic_detail="End hunger")
        self.assertIn("End hunger", self.day._so_far())
        self.assertIn("End hunger", str(self.s["minds"]["Wren"]["memories"]))

    def test_trade_history_distinguishes_followup_from_cause(self):
        model = FakeModel(trade_with=only("Tamsin", "Wren", "nobody"), give_item="food", give_amount=2)
        t = Day(self.start, self.db, model).live()
        history = t.society["minds"]["Tamsin"]["history"]
        linked = [h for h in history if h.get("chain") == "trade:1:Tamsin"]
        self.assertEqual(len(linked), 2)
        self.assertTrue(linked[-1]["inferred"])
        self.assertEqual(t.society["minds"]["Wren"]["bonds"]["Tamsin"]["trust"], 59)

    def test_observer_followups_never_identify_thief_to_victim(self):
        from unittest.mock import patch
        with patch("town.dealings.day_luck") as luck:
            luck.return_value.random.return_value = .9
            t = Day(self.start, self.db, FakeModel(steal_from=only("Odo", "Wren", "nobody"))).live()
        links = self.db.biography("Odo")["psychology"]["observer_links"]["theft:1:Odo"]
        self.assertIn("Nobody saw", links[0]["outcome"])
        self.assertTrue(links[1]["inferred"])
        self.assertIn("Wren", links[1]["outcome"])
        self.assertNotIn("Nobody saw", str(t.society["minds"]["Wren"]))
        self.assertNotIn("observer_links", str(t.society))
