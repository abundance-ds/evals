"""Loopback integration tests. No Docker, installed package, or UI build required."""

import gzip
import json
import unittest
from http.client import HTTPConnection
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from unittest.mock import patch

from harbor_dash.__main__ import serve

GUIDE = """
source = "Example rubric"
private = "HIDDEN"
assertion_rewards = { accuracy = "reward", invalid = 3, other = "/private/HIDDEN/file" }

[[metrics]]
key = "check:scope"
title = "Scope"
section = "Documentation"
short = "Model scope"
description = "Does the summary define the scope?"
criteria = ["A", "B", 3, {other = "HIDDEN"}]
note = "Password: HIDDEN"
scoring = "Read /private/HIDDEN/file"
tiers = { Basic = "First", Advanced = "Second", Absent = "Third", api_key = "HIDDEN" }
reasoning = "HIDDEN"

[[metrics]]
key = "reward"
title = "Accuracy"
section = "Scores"
description = "Fraction correct"
"""


class HTTPTest(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.write("static/index.html", "<title>Results</title>")
        self.enterContext(patch("harbor_dash.__main__.STATIC", self.root / "static"))
        self.write("jobs/j/result.json", '{"id":"job","n_total_trials":1}')
        self.write(
            "jobs/j/t/result.json",
            json.dumps(
                {
                    "task_name": "demo",
                    "id": "T",
                    "agent_result": {"cost_usd": 0.02},
                    "verifier_result": {"rewards": {"score": 0.0, "missing": float("inf")}},
                }
            ),
        )
        self.write("jobs/j/t/config.json", '{"agent":{"name":"cli","env":{"A":"HIDDEN"}}}')
        self.write("jobs/j/t/artifacts/list.csv", "col1,col2\none,two")
        self.write("data/one/task.toml", '[metadata]\ncategory="math"\nprivate="HIDDEN"')
        self.write("data/one/instruction.md", "Find 2+2.")
        self.write("other/multi/task.toml", '[[steps]]\nname="first"\n[[steps]]\nname="second"')
        self.write("other/multi/steps/first/instruction.md", "Read.")
        self.write("other/multi/steps/second/instruction.md", "Solve.")
        server = self.enterContext(
            serve(self.root / "jobs", [self.root / "data", self.root / "other/multi"], 0)
        )
        self.port = server.server_port
        thread = Thread(target=server.serve_forever, args=(0.01,), daemon=True)
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(server.shutdown)

    def write(self, name, text):
        file = self.root / name
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(text)
        return file

    def request(self, path, status=200, method="GET", headers=None):
        client = HTTPConnection("127.0.0.1", self.port, timeout=3)
        try:
            client.request(method, path, headers=headers or {})
            response = client.getresponse()
            body = response.read()
            self.assertEqual(response.status, status)
            self.assertNotIn(b"HIDDEN", body)
            if method == "HEAD":
                self.assertEqual(body, b"")
                return
            if method == "GET":
                self.assertEqual(response.getheader("X-Content-Type-Options"), "nosniff")
                self.assertEqual(response.getheader("Cache-Control"), "no-store")
                if path == "/":
                    self.assertEqual(response.getheader("Content-Type"), "text/html")
                    return body
                self.assertEqual(response.getheader("Content-Type"), "application/json")
                if response.getheader("Content-Encoding") == "gzip":
                    body = gzip.decompress(body)
                self.assertNotIn(b"HIDDEN", body)
                return json.loads(body, parse_constant=self.fail)
        finally:
            client.close()

    def test_conditional_refresh(self):
        def get(tag=""):
            client = HTTPConnection("127.0.0.1", self.port, timeout=3)
            try:
                client.request("GET", "/api/results", headers={"If-None-Match": tag})
                response = client.getresponse()
                return response.status, response.getheader("ETag"), response.read()
            finally:
                client.close()

        status, tag, _ = get()
        self.assertEqual(status, 200)
        self.assertTrue(tag)
        self.assertEqual(get(tag), (304, tag, b""))
        self.write("jobs/j/u/result.json", '{"task_name":"new","id":"U"}')
        status, new_tag, body = get(tag)
        self.assertEqual(status, 200)
        self.assertNotEqual(tag, new_tag)
        self.assertEqual(len(json.loads(body)["trials"]), 2)

    def test_routes(self):
        self.assertIn(b"Results", self.request("/"))
        self.request("/api/results", method="HEAD")
        self.request("/api/results", 403, headers={"Host": "malicious.example"})
        self.request("/api/results", 403, headers={"Sec-Fetch-Site": "cross-site"})
        self.request("/api/results", 501, method="POST")
        for path in (
            "/../jobs/j/t/config.json",
            "/%2e%2e/jobs/j/t/config.json",
            "/api/trial",
            "/api/trial?id=../../jobs/j/t",
            "/api/other",
        ):
            self.request(path, 404)

    def test_metric_guides(self):
        self.assertEqual(self.request("/api/results")["metricGuides"], {})
        self.write("other/multi.metrics.toml", GUIDE)
        self.write("data/one.metrics.toml", GUIDE)
        self.assertEqual(self.request("/api/results")["metricGuides"], {})
        guide = self.write("data.metrics.toml", GUIDE)
        result = self.request("/api/results")
        self.assertEqual(list(result["metricGuides"]), ["data"])
        data = result["metricGuides"]["data"]
        self.assertEqual(data["source"], "Example rubric")
        self.assertEqual(data["assertionRewards"], {"accuracy": "reward"})
        self.assertEqual([m["key"] for m in data["metrics"]], ["check:scope", "reward"])
        check = data["metrics"][0]
        self.assertEqual(check["short"], "Model scope")
        self.assertEqual(check["criteria"], ["A", "B"])
        self.assertEqual(list(check["tiers"]), ["Basic", "Advanced", "Absent"])
        self.assertEqual(check["note"], "[redacted]")
        self.assertEqual(check["scoring"], "Read [path]")
        guide.unlink()
        self.assertEqual(self.request("/api/results")["metricGuides"], {})

    def test_invalid_guides_do_not_break_results(self):
        guide = self.root / "data.metrics.toml"
        outside = self.write("outside", GUIDE)
        guide.symlink_to(outside)
        self.assertEqual(self.request("/api/results")["metricGuides"], {})
        guide.unlink()
        guide.hardlink_to(outside)
        self.assertEqual(self.request("/api/results")["metricGuides"], {})
        guide.unlink()
        for invalid in (
            b"[[metrics",
            b"\xff",
            b'source = "Guide"\nmetrics = [1, {key = 42}]',
            GUIDE.encode() + b" " * (256 * 1024),
        ):
            guide.write_bytes(invalid)
            results = self.request("/api/results")
            self.assertEqual(results["metricGuides"], {})
            self.assertEqual(results["trials"][0]["id"], "T")

    def test_results_and_evidence(self):
        rows = self.request("/api/results")["trials"]
        (trial,) = rows
        self.assertEqual(trial["rewards"], {"score": 0})
        self.assertIs(trial["valid"], True)
        self.assertIsNone(trial["seconds"])
        self.assertIsInstance(trial["cost"], float)
        catalog = self.request("/api/trial?id=T")
        self.assertEqual(catalog["settings"]["agent.name"], "cli")
        (item,) = catalog["files"]
        self.assertEqual(item["name"], "artifacts/list.csv")
        self.request("/api/file?id=T&key=../config.json", 404)
        key = item["key"]
        file = self.request(f"/api/file?id=T&key={key}")
        self.assertEqual(file["rows"][1], ["one", "two"])
        (self.root / "jobs/j/t/artifacts/list.csv").unlink()
        self.request(f"/api/file?id=T&key={key}", 404)

    def test_task_definitions(self):
        self.write("data/broken/task.toml", "[invalid")
        self.write("data/linked/task.toml", "[task]")
        hidden = self.write("outside", "HIDDEN")
        (self.root / "data/linked/instruction.md").symlink_to(hidden)
        self.write("data/large/task.toml", "[task]")
        self.write("data/large/instruction.md", "x" * 70000)
        data = self.request("/api/tasks", headers={"Accept-Encoding": "gzip"})
        tasks = {d["task"]: d for d in data}
        self.assertNotIn("broken", tasks)
        self.assertEqual(tasks["linked"]["prompts"], [])
        self.assertIs(tasks["large"]["prompts"][0]["truncated"], True)
        self.assertEqual(tasks["one"]["fields"], {"metadata.category": "math"})
        self.assertEqual(tasks["one"]["prompts"][0]["text"], "Find 2+2.")
        self.assertEqual([p["step"] for p in tasks["multi"]["prompts"]], ["first", "second"])
        self.assertEqual([p["text"] for p in tasks["multi"]["prompts"]], ["Read.", "Solve."])
