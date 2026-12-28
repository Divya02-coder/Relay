"""Run against an isolated SQLite snapshot store or a disposable TEST_DATABASE_URL."""
import os
import tempfile
import unittest
from unittest.mock import patch

import server


class Hosted(unittest.TestCase):
    def test_separate_browsers_and_restart(self):
        from fastapi.testclient import TestClient
        with tempfile.TemporaryDirectory() as temp, patch.object(server, "DB", temp + "/test.sqlite"), \
             patch.dict(os.environ, RELAY_HOSTED="1", DATABASE_URL=os.getenv("TEST_DATABASE_URL", "")):
            origin = {"origin": "http://testserver"}
            job = dict(mode="run", order_id="ORD-1001", ticket="Screen shattered", days=18)
            with TestClient(server.app) as client:
                self.assertTrue(client.get("/healthz").json()["ready"])
                self.assertEqual(client.get("/history").json()["scores"]["Iris"], 50)
                first = client.cookies.get("relay_demo")
                with client.websocket_connect("/live", headers=origin) as a:
                    a.send_json(job)
                    self.assertEqual(a.receive_json()["score"], 55)
                    client.cookies.clear()
                    self.assertEqual(client.get("/history").json()["scores"]["Iris"], 50)
                    second = client.cookies.get("relay_demo")
                    self.assertNotEqual(first, second)
                    with client.websocket_connect("/live", headers=origin) as b:
                        b.send_json(job)
                        for _ in range(2):
                            self.assertEqual(b.receive_json()["score"], 55)
                            b.send_text("next")
                        self.assertIn("Within", b.receive_json()["result"])
                    with client.websocket_connect("/live", headers=origin) as b:
                        b.send_json(dict(job, mode="rate"))
                        self.assertEqual(b.receive_json()["score"], 57)
                    a.send_text("stop")
            with TestClient(server.app) as client:
                client.cookies.set("relay_demo", first, domain="testserver.local")
                self.assertEqual(client.get("/history").json()["scores"]["Vale"], 50)
                client.cookies.set("relay_demo", second, domain="testserver.local")
                self.assertEqual(client.get("/history").json()["scores"]["Vale"], 57)
                with client.websocket_connect("/live", headers=origin) as b:
                    b.send_json(dict(job, mode="rate"))
                    self.assertEqual(b.receive_json()["result"], "Review blocked")


if __name__ == "__main__":
    unittest.main()
