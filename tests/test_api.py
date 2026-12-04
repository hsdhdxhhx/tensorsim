"""FastAPI endpoint integration tests using TestClient."""

from __future__ import annotations

import unittest
from fastapi.testclient import TestClient

from tensorsim.server import app
from tensorsim.simulator import load_preset_scenario


class TestAPI(unittest.TestCase):
    def setUp(self) -> None:
        self.client = TestClient(app)

    def test_health_and_dashboard(self) -> None:
        r = self.client.get("/api/health")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["status"], "ok")

        dash = self.client.get("/")
        self.assertEqual(dash.status_code, 200)
        self.assertIn("TensorSim", dash.text)

    def test_scenarios_and_simulate(self) -> None:
        s_res = self.client.get("/api/scenarios")
        self.assertEqual(s_res.status_code, 200)
        self.assertGreaterEqual(len(s_res.json()["scenarios"]), 5)

        cfg = load_preset_scenario("weight_copying")
        cfg.epochs = 15
        sim_res = self.client.post("/api/simulate", json=cfg.model_dump())
        self.assertEqual(sim_res.status_code, 200)
        body = sim_res.json()
        self.assertEqual(len(body["timeline"]), 15)
        self.assertIn("audit", body)

    def test_compare_sweep_and_markdown_export(self) -> None:
        cfg = load_preset_scenario("collusion_cartel")
        cfg.epochs = 15

        comp = self.client.post("/api/compare", json=cfg.model_dump())
        self.assertEqual(comp.status_code, 200)
        self.assertIn("delta", comp.json())

        sweep = self.client.post(
            "/api/sweep",
            json={"config": cfg.model_dump(), "param": "kappa", "values": [0.3, 0.5]},
        )
        self.assertEqual(sweep.status_code, 200)
        self.assertEqual(len(sweep.json()["results"]), 2)

        md = self.client.post("/api/report/markdown", json=cfg.model_dump())
        self.assertEqual(md.status_code, 200)
        self.assertIn("TensorSim Incentive Security Audit Report", md.text)


if __name__ == "__main__":
    unittest.main()
