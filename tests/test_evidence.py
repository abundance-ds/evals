import json
import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from harbor_dash.evidence import file_evidence, trial_evidence
from harbor_dash.files import directory, read
from harbor_dash.redact import redact


class EvidenceTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name) / "trial"
        self.root.mkdir()

    def put(self, name, value):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(value, bytes):
            path.write_bytes(value)
        else:
            path.write_text(value if isinstance(value, str) else json.dumps(value))
        return path

    def files(self):
        return {f["name"]: f for f in trial_evidence(self.root)["files"]}

    def preview(self, name, value):
        self.put(name, value)
        return file_evidence(self.root, self.files()[name]["key"])

    def test_allowed_settings_only(self):
        self.put(
            "config.json",
            {
                "agent": {"name": "pi", "model_name": "provider/model", "kwargs": {"api_key": "hidden"}},
                "environment": {"env": {"foo": "hidden"}, "type": "docker", "record": False},
                "source_trial": {"action": "regrade", "path": "/hidden"},
            },
        )
        for path in [
            "lock.json",
            "agent/raw.jsonl",
            "artifacts/.env",
            "artifacts/a.pem",
            "artifacts/credentials.json",
            "artifacts/id_rsa",
            "workspace/file.txt",
        ]:
            self.put(path, "hidden")
        info = trial_evidence(self.root)
        self.assertEqual(info["files"], [])
        self.assertEqual(
            info["settings"],
            {
                "agent.name": "pi",
                "agent.model_name": "provider/model",
                "environment.type": "docker",
                "environment.record": False,
                "source_trial.action": "regrade",
            },
        )

    def test_link_escape_and_stale_catalog(self):
        path = self.put("artifacts/ok.txt", "ok")
        key = self.files()["artifacts/ok.txt"]["key"]
        elsewhere = self.root.parent / "elsewhere"
        elsewhere.write_text("hidden")
        path.unlink()
        path.symlink_to(elsewhere)
        (path.parent / "linked").symlink_to(self.root.parent)
        os.link(elsewhere, path.parent / "hardlink")
        os.mkfifo(path.parent / "pipe")
        self.assertFalse(self.files())
        for unsafe in (key, "../../etc/passwd", "a" * 24, "/tmp", ""):
            with self.assertRaises(ValueError):
                file_evidence(self.root, unsafe)
        with directory(self.root) as root:
            with self.assertRaises(ValueError):
                read(root, ("..", "elsewhere"), 100)
            with self.assertRaises(OSError):
                read(root, ("artifacts", "linked", "elsewhere"), 100)

    def test_multistep_trajectory(self):
        data = {
            "steps": [
                {
                    "step_id": 2,
                    "timestamp": "2026-01-02T03:04:05Z",
                    "source": "agent",
                    "message": [
                        {"type": "text", "text": "Hi"},
                        {"type": "image", "source": {"path": "hidden"}},
                    ],
                    "tool_calls": [
                        {
                            "tool_call_id": "id",
                            "function_name": "write",
                            "arguments": {"auth_token": "hidden", "text": "ok"},
                        }
                    ],
                    "observation": {"results": [{"source_call_id": "id", "content": "written"}]},
                    "metrics": {"cost_usd": 0, "prompt_tokens": 130, "logprobs": ["hidden"]},
                    "extra": {"data": "hidden"},
                }
            ]
        }
        result = self.preview("steps/one/agent/trajectory.json", data)
        self.assertNotIn("hidden", json.dumps(result))
        step = result["steps"][0]
        self.assertEqual(step["message"], "Hi\n[image]")
        self.assertEqual(step["calls"][0]["id"], step["results"][0]["id"])
        self.assertEqual(step["metrics"]["cost_usd"], "0")
        with patch("harbor_dash.evidence.TRAJECTORY", 128):
            self.assertIn("notice", self.preview("agent/trajectory.json", data))

    def test_long_trajectory_content_is_complete_and_filtered(self):
        long_text = "x" * 60_000 + " after the previous cutoff"
        data = {
            "steps": [
                {
                    "message": [{"type": "text", "text": long_text}],
                    "tool_calls": [{"arguments": {"text": long_text, "api_key": "hidden"}}],
                    "observation": {"results": [{"content": long_text + "\npassword=hidden"}]},
                    "reasoning_content": "hidden",
                    "extra": {"text": "hidden"},
                    "metrics": {"logprobs": ["hidden"]},
                }
            ]
        }
        preview = self.preview("agent/trajectory.json", data)
        self.assertNotIn("hidden", json.dumps(preview))
        self.assertFalse(preview["truncated"])
        (step,) = preview["steps"]
        self.assertEqual(step["message"], long_text)
        self.assertEqual(json.loads(step["calls"][0]["args"])["text"], long_text)
        self.assertEqual(step["results"][0]["text"], long_text + "\n[redacted]")
        self.assertFalse(step["limited"])

    def test_large_trajectory_retains_final_steps(self):
        data = {
            "steps": [
                {"message": "Start"},
                {"observation": {"results": [{"content": "First" + "x" * 8000 + "Last"}]}},
                {"message": "Done"},
            ]
        }
        with patch("harbor_dash.evidence.TRAJECTORY_TEXT", 2000):
            preview = self.preview("agent/trajectory.json", data)
        self.assertTrue(preview["truncated"])
        start, middle, end = preview["steps"]
        self.assertEqual((start["message"], end["message"]), ("Start", "Done"))
        self.assertTrue(middle["limited"])
        text = middle["results"][0]["text"]
        self.assertIn("[truncated]", text)
        self.assertTrue(text.startswith("First") and text.endswith("Last"))
        self.assertLess(len(text), 2000)

        with patch("harbor_dash.evidence.MAX_STEPS", 2):
            preview = self.preview("agent/trajectory.json", data)
        self.assertTrue(preview["truncated"])
        self.assertEqual([step["id"] for step in preview["steps"]], ["1", "3"])

    def test_verifier_and_csv(self):
        check = {"name": "format", "verdict": "fail", "detail": "Basic (expected Advanced)"}
        output = self.preview(
            "verifier/reward-details.json", {"assertions": [check], "env": {"a": "hidden"}}
        )
        self.assertNotIn("hidden", repr(output))
        self.assertEqual(output["assertions"][0]["verdict"], "fail")
        self.assertEqual(output["assertions"][0]["detail"], check["detail"])
        table = self.preview("artifacts/submission/data.csv", '\ufeffid,comment,token\n1,"a,b",hidden\n')
        self.assertEqual(table["rows"][1], ["1", "a,b", "[redacted]"])
        self.assertTrue(self.preview("artifacts/long.tsv", "x\ty\n" * 202)["truncated"])

    def test_result_settings_fallback(self):
        self.put(
            "result.json",
            {
                "config": {
                    "agent": {
                        "kwargs": {"temperature": 0.1, "other": "hidden", "thinking": {"prompt": "hidden"}}
                    }
                }
            },
        )
        self.assertEqual(trial_evidence(self.root)["settings"], {"agent.kwargs.temperature": 0.1})

    def test_logs_and_partial_files(self):
        self.assertIn("notice", self.preview("agent/trajectory.json", "{"))
        self.assertIn("notice", self.preview("artifacts/partial.json", "{"))
        self.assertIn("notice", self.preview("artifacts/image", b"\x00binary"))
        log = self.preview("trial.log", "x" * 300000)
        self.assertTrue(log["truncated"])
        self.assertEqual(len(log["text"]), 262144)
        for text in [
            "API_KEY=hidden",
            "authorization: Bearer hidden",
            "password='hidden'",
            "https://a:hidden@example.com",
            "sk-" + "hidden" * 7,
            "AIza" + "hidden" * 6,
        ]:
            self.assertNotIn("hidden", redact(text))
