import unittest
from tempfile import TemporaryDirectory
from pathlib import Path

import server
import workers


class Lab(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from fastapi.testclient import TestClient
        cls.folder = TemporaryDirectory()
        cls.previous = server.DB
        server.DB = str(Path(cls.folder.name) / "test.sqlite")
        cls.client = TestClient(server.app).__enter__()

    @classmethod
    def tearDownClass(cls):
        cls.client.__exit__(None, None, None)
        server.DB = cls.previous
        cls.folder.cleanup()

    def setUp(self):
        from contextlib import closing
        import sqlite3
        with closing(sqlite3.connect(server.DB)) as db, db:
            db.execute("DELETE FROM ledger")
            db.execute("DELETE FROM receipts")
            db.execute("DELETE FROM order_credits")

    def simulate(self, mode="run", ticket="Screen shattered", days=18, stop=False, offline="none", order_id="ORD-1001", **options):
        with self.client.websocket_connect("/live", headers={"origin":"http://testserver"}) as ws:
            ws.send_json(dict(order_id=order_id, mode=mode, ticket=ticket, days=days, offline=offline, **options))
            events = []
            while True:
                e = ws.receive_json()
                events.append(e)
                if e.get("result") or "error" in e or stop:
                    if stop:
                        ws.send_text("stop")
                    return events
                ws.send_text("next")

    def test_deadlines(self):
        for phrase, limit in [("Screen shattered",30), ("Too small",14), ("Got red instead of green",7)]:
            for day in (0, limit-1, limit, limit+1, 365):
                expected = "Within" if day <= limit else "Outside"
                self.assertIn(expected, self.simulate(ticket=phrase, days=day)[-1]["result"])

    def test_hints_only(self):
        for text, category in [("My battery drains within minutes", "damage"),
                               ("Fabric feels uncomfortable on me", "preference"),
                               ("I ordered blue but received red", "mismatch")]:
            e = self.simulate(ticket=text)[0]
            self.assertIn("Possible " + category, e["reason"])
            self.assertEqual(e["result"], "Human review required")
            self.assertIsNone(e["draft"])
        self.assertFalse(server.history()["entries"])

    def test_defer(self):
        for text in ["not broken", "wrong item and cracked", "Sky?", "not damaged"]:
            self.assertIn("Human", self.simulate(ticket=text)[-1]["result"])
        self.assertFalse(server.history()["entries"])

    def test_service_tasks(self):
        for msg, order, fragment in [
            ("Where is my order?", "ORD-1002", "In transit"),
            ("Track my package", "ORD-1001", "trace"),
            ("Can I get a receipt?", "ORD-1002", "INV-502"),
            ("Invoice please", "ORD-1003", "pending"),
            ("Please cancel my order", "ORD-1003", "before dispatch"),
            ("Please cancel my order", "ORD-1002", "after delivery"),
        ]:
            events = self.simulate(ticket=msg, order_id=order)
            self.assertIn("Naive Bayes", events[0]["reason"])
            self.assertIn(fragment, events[-1]["draft"])
            self.assertIn(order, events[-1]["draft"])

    def test_delivery_required(self):
        self.assertIn("Human", self.simulate(order_id="ORD-1003")[0]["result"])
        self.assertFalse(server.history()["entries"])

    def test_competing_intents(self):
        for msg in ("track my parcel and send an invoice", "broken and need invoice"):
            self.assertIn("Human", self.simulate(ticket=msg)[0]["result"])

    def test_other_identities(self):
        for sender, target in [("Sage", "Vale"), ("Vale", "Ash")]:
            e = self.simulate("imp", sender=sender, target=target)[0]
            self.assertEqual((e["scores"][sender], e["scores"][target]), (35,50))

    def test_only_customer_can_use_a_valid_receipt(self):
        import asyncio

        self.simulate()
        order = "ORD-1001"
        proof, writer = server.receipt_for(order)
        for account in ("Echo1", "Echo2", "Echo3"):
            review = asyncio.run(server.signed(account, account, dict(
                stars=5, target=writer, receipt=proof, signer="Customer")))
            self.assertEqual(review["signer"], account)
            self.assertIsNone(server.review_credit(order, review, 55))
            self.assertEqual(server.receipt_for(order), (proof, writer))
        event = self.simulate("rate")[0]
        self.assertEqual(event["signer"], "Customer")
        self.assertEqual(event["score"], 57)
        self.assertIsNone(server.receipt_for(order))

    def test_verified_review(self):
        self.assertEqual(self.simulate("rate")[0]["result"], "Review blocked")
        self.simulate()
        self.simulate("fake", sender="Vale")
        self.assertEqual(self.simulate("rate", stars=5)[0]["score"], 57)
        self.assertEqual(self.simulate("rate", stars=1)[0]["result"], "Review blocked")
        self.assertEqual(server.history()["scores"]["Vale"], 57)

    def test_feedback_changes_next_partner(self):
        self.simulate()
        self.assertEqual(self.simulate(ticket="Wrong item")[2]["name"], "Sage")
        self.simulate("rate", stars=5)
        self.assertEqual(self.simulate(ticket="Wrong item")[2]["name"], "Vale")

    def test_custom_output(self):
        for msg in ["Wrong item", "Screen cracked", "Where is my order?"]:
            for fault in ("reference","text","action"):
                events = self.simulate("probe", ticket=msg, fault=fault, replacement="Paid 90 rupees")
                self.assertTrue(events[2]["rejected"])
                self.assertIn("Recovered", events[-1]["result"])
                self.assertNotEqual(events[2]["name"], events[-1]["name"])
                self.assertNotIn("Paid", events[-1]["draft"])
        self.assertFalse(server.history()["entries"])

    def test_valid_custom_output_passes(self):
        draft = self.simulate()[-1]["draft"]
        e = self.simulate("probe", fault="text", replacement=draft)[-1]
        self.assertEqual(e["draft"], draft)
        self.assertEqual(e["score"],55)

    def test_no_spare_writer(self):
        e = self.simulate("probe", offline="Sage")[-1]
        self.assertIn("Human", e["result"])
        self.assertIsNone(e["draft"])

    def test_input(self):
        self.assertIn("error", self.simulate(days=-1)[0])
        self.assertIn("error", self.simulate(days=366)[0])

    def test_routing(self):
        self.assertEqual(self.simulate(ticket="Wrong item")[-1]["name"], "Sage")
        self.assertEqual(self.simulate(offline="Sage")[-1]["name"], "Vale")
        self.assertEqual(self.simulate(offline="Vale")[-1]["name"], "Sage")

    def test_impersonation(self):
        e = self.simulate("imp")[-1]
        self.assertEqual((e["scores"]["Ash"], e["scores"]["Vale"]), (35,50))

    def test_reviews(self):
        scores = self.simulate("fake")[-1]["scores"]
        self.assertEqual(scores["Ash"], 50)
        self.assertEqual([scores["Echo"+str(i)] for i in range(1,4)], [35]*3)

    def test_recovery(self):
        for text in ["Sky?", "Wrong item", "Too small"]:
            events = self.simulate("bad", text, 31)
            self.assertIn("Recovered · Outside", events[-1]["result"])
            self.assertEqual(events[-1]["scores"]["Ash"], 35)
            self.assertEqual(events[-2]["route"]["winner"], events[-1]["name"])
            self.assertEqual(events[-1]["scores"]["Pine"], 55)

    def test_policy(self):
        e = self.simulate("policy")[-1]
        self.assertEqual((e["name"], e["score"], e["draft"]), ("Moss",35,None))

    def test_isolation(self):
        self.simulate()
        before = server.history()
        for mode in ("imp","bad","policy","fake"):
            self.simulate(mode)
        self.assertEqual(server.history(), before)

    def test_negative_complaints(self):
        cases = [("It won't turn on", "damage", 30),
                 ("It doesn't work", "damage", 30),
                 ("The jacket does not fit", "preference", 14),
                 ("I no longer want it", "preference", 14),
                 ("It DOESN’T   work!", "damage", 30),
                 ("It will not turn on", "damage", 30),
                 ("The coat doesn’t fit", "preference", 14),
                 ("NO longer want it", "preference", 14)]
        for text, category, limit in cases:
            with self.subTest(text=text):
                self.assertEqual(workers.match(text)["category"], category)
                for day, expected in [(limit, "Within"), (limit + 1, "Outside")]:
                    result = self.simulate(ticket=text, days=day)[-1]
                    self.assertIn(expected, result["result"])
                    self.assertIn(category, result["draft"])

    def test_mixed_complaints(self):
        for text in ["It won't turn on but it isn't broken", "I never said it doesn't work",
                     "The wrong item does not fit", "I no longer want it because it's broken",
                     "It does not fit and it doesn't work"]:
            with self.subTest(text=text):
                e = self.simulate(ticket=text)[0]
                self.assertEqual(e["result"], "Human review required")
                self.assertIsNone(e["draft"])
        self.assertFalse(server.history()["entries"])

    def test_negation_anywhere(self):
        for msg in ["It is not at all broken, I love it", "I did not receive a damaged item",
                    "Broken? No, it works", "I wouldn’t call it cracked", "It isn't damaged",
                    "Not only broken", "It was never shattered", "It is not true that it won’t turn on",
                    "Wrong item without any damage", "The battery never drains in minutes",
                    "I cant tell if it is broken", "It is undamaged"]:
            with self.subTest(msg=msg):
                e = self.simulate(ticket=msg)[0]
                self.assertEqual(e["result"], "Human review required")
                self.assertIn("Negation", e["reason"])
                self.assertIsNone(e["draft"])
                self.assertIsNone(workers.match(msg)["category"])
        for mode in ("bad", "policy", "fake", "imp"):
            self.assertIn("Human", self.simulate(mode, "not broken")[0]["result"])
        self.assertEqual(self.simulate(ticket="Notebook arrived broken")[-1]["scores"]["Iris"], 55)

    def test_order_credit(self):
        for n in range(12):
            e = self.simulate(ticket="screen shattered" + "!" * n)[-1]
            self.assertEqual(e["duplicate"], n != 0)
        self.simulate(ticket="Changed my mind", days=31)
        self.simulate(ticket="Wrong item", days=5)
        self.assertEqual(server.history()["scores"], dict(Iris=55,Pine=55,Vale=55,Sage=50))
        self.assertEqual(len(server.history()["entries"]), 3)
        self.simulate(order_id="ORD-1004")
        self.assertEqual(server.history()["scores"], dict(Iris=60,Pine=60,Vale=60,Sage=50))

    def test_order_validation(self):
        for value in ("", "ORD-1001!", "ORD-9999", None):
            self.assertIn("error", self.simulate(order_id=value)[0])
        self.assertFalse(server.history()["entries"])

    def test_replay(self):
        self.simulate()
        events = self.simulate(ticket="  SCREEN    shattered ", offline="Vale")
        self.assertTrue(all(e["duplicate"] for e in events))
        self.assertEqual(len(server.history()["entries"]), 3)

    def test_stop(self):
        self.simulate(stop=True)
        self.assertEqual(server.history()["scores"], dict(Iris=55,Pine=50,Vale=50,Sage=50))
        self.assertEqual(self.simulate()[-1]["scores"]["Iris"], 55)

    def test_no_partner(self):
        state = dict(Ash=dict(score=35, online=True), Vale=dict(score=99, online=False))
        self.assertIsNone(workers.discover("draft",state,"damage")["winner"])

    def test_invalid_nomination(self):
        with self.assertRaises(ValueError):
            server.validate_route({"winner":"Echo1"},"draft",{},"damage")


if __name__ == "__main__":
    unittest.main(verbosity=2)
