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
            db.execute("DELETE FROM credits")

    def simulate(self, mode="run", ticket="Screen shattered", days=18, stop=False, offline="none"):
        with self.client.websocket_connect("/live", headers={"origin":"http://testserver"}) as ws:
            ws.send_json(dict(mode=mode, ticket=ticket, days=days, offline=offline))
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
