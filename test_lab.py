import unittest
from tempfile import TemporaryDirectory
from pathlib import Path
import server


class Lab(unittest.TestCase):
    def test_lab(self):
        from fastapi.testclient import TestClient
        with TemporaryDirectory() as folder:
            previous = server.DB
            self.addCleanup(setattr, server, "DB", previous)
            server.DB = str(Path(folder) / "test.sqlite")
            with TestClient(server.app) as client:
                def simulate(mode, ticket="Screen shattered", days=18, stop=False):
                    with client.websocket_connect("/live", headers={"origin":"http://testserver"}) as ws:
                        ws.send_json(dict(mode=mode,ticket=ticket,days=days))
                        while True:
                            event = ws.receive_json()
                            if event.get("result") or "error" in event or stop:
                                return event
                            ws.send_text("next")
                for phrase, deadline in [("Screen shattered",30),("Too small",14),("Got red instead of green",7)]:
                    self.assertIn("Within", simulate("run",phrase,deadline)["result"])
                    self.assertIn("Outside", simulate("run",phrase,deadline+1)["result"])
                for text in ["not broken", "wrong item and cracked", "Sky?"]:
                    self.assertIn("Human", simulate("run",text)["result"])
                self.assertIn("error", simulate("run",days=-1))
                before = client.get("/history").json()
                self.assertEqual(before["scores"],dict(Iris=80,Pine=80,Vale=80))
                imp = simulate("imp")["scores"]
                self.assertEqual((imp["Ash"],imp["Vale"]),(35,50))
                fake = simulate("fake")["scores"]
                self.assertEqual(fake["Ash"],50)
                self.assertEqual([fake["Echo"+str(i)] for i in range(1,4)],[35]*3)
                bad = simulate("bad","Sky?",31)
                self.assertIn("Recovered · Outside",bad["result"])
                self.assertEqual((bad["scores"]["Ash"],bad["scores"]["Vale"]),(35,55))
                self.assertEqual(client.get("/history").json(),before)
                simulate("run",stop=True)
            with TestClient(server.app) as client:
                self.assertEqual(client.get("/history").json()["scores"],dict(Iris=85,Pine=80,Vale=80))


if __name__ == "__main__":
    unittest.main()
