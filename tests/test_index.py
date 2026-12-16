"""Small Harbor documents, with no dependency on a local run or Harbor install."""

import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from harbor_dash.index import Index

TIMING = {"started_at": "2026-03-04T10:00:00Z", "finished_at": "2026-03-04T10:00:04.5Z"}


class IndexTest(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.jobs = self.root / "jobs"
        self.index = Index(self.jobs)

    def write(self, name, data):
        file = self.jobs / name
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(json.dumps(data))
        return file

    def test_job_or_collection_and_system_identity(self):
        self.write("run/result.json", dict(id="r", n_total_trials=4, **TIMING))
        self.write("run/config.json", dict(job_name="Test", agents=[dict(name="oracle")]))
        self.write("run/lock.json", dict(harbor=dict(version="0.28.0")))
        for i, (digest, temperature) in enumerate([("a", 0), ("a", 0), ("b", 0), ("b", 1)]):
            agent = dict(
                name="cli",
                model_name="vendor/model",
                kwargs=dict(temperature=temperature, password="HIDDEN", reasoning_effort="low"),
            )
            self.write(
                f"run/task{i}/lock.json",
                dict(
                    task=dict(name="task", source="suite", digest="v2"),
                    agent=agent,
                    skills=[dict(name="skill", digest=digest, source="/private/HIDDEN")],
                ),
            )
            self.write(
                f"run/task{i}/result.json",
                dict(
                    id=f"t{i}",
                    task_name="task",
                    task_checksum="v1",
                    agent_info=dict(version="1.2"),
                    config=dict(env=dict(KEY="HIDDEN")),
                    verifier_result=dict(rewards={"x": 0.1, "y": -3, "z": float("nan")}),
                ),
            )
        self.write(
            "run/task0/verifier/reward-details.json",
            dict(
                assertions=[
                    dict(name="a", verdict="pass", detail="HIDDEN"),
                    dict(name="b", verdict="fail"),
                    dict(name="c", verdict="skipped"),
                ]
            ),
        )
        s = self.index.snapshot()
        self.assertEqual(s, Index(self.jobs / "run").snapshot())
        self.assertNotIn("HIDDEN", json.dumps(s, allow_nan=False))
        self.assertEqual(len(s["systems"]), 3)
        self.assertEqual(s["systems"][0]["model"], "vendor/model")
        self.assertEqual(s["systems"][0]["effort"], "low")
        (job,) = s["jobs"]
        self.assertEqual((job["name"], job["expected"], job["harbor"]), ("Test", 4, "0.28.0"))
        t = s["trials"][0]
        self.assertEqual((t["dataset"], t["digest"]), ("suite", "v2"))
        self.assertEqual(t["checks"], {"a": 1, "b": 0})
        self.assertEqual(t["rewards"], {"x": 0.1, "y": -3})
        self.assertTrue(t["valid"])

    def test_static_check_descriptions_only(self):
        self.write("j/t/result.json", dict(task_name="example"))
        self.write(
            "j/t/verifier/reward-details.json",
            dict(
                assertions=[
                    dict(name="a", verdict="pass", about="Static", description="HIDDEN", detail="HIDDEN"),
                    dict(name="b", verdict="fail", about=" ", description="Fallback", reasoning="HIDDEN"),
                    dict(name="c", verdict="fail", about="No access. api_key=HIDDEN"),
                    dict(name="d", verdict="fail", about={"text": "HIDDEN"}, detail="HIDDEN"),
                    dict(name="e", verdict="pass", about="x" * 2000),
                    dict(name="f", verdict="skipped", about="HIDDEN"),
                ]
            ),
        )
        snapshot = self.index.snapshot()
        self.assertNotIn("HIDDEN", json.dumps(snapshot))
        checks = snapshot["trials"][0]["checkDescriptions"]
        self.assertEqual(
            checks, {"a": "Static", "b": "Fallback", "c": "No access. [redacted]", "e": "x" * 1024}
        )

    def test_assertion_contributors(self):
        self.write(
            "j/t/result.json",
            dict(task_name="example", source="other", verifier_result=dict(rewards={"reward": 0, "x": 1})),
        )
        self.write(
            "j/t/verifier/reward-details.json",
            dict(
                assertions=[
                    dict(name="exact", group="x", verdict="pass"),
                    dict(name="legacy", level="x", verdict="fail"),
                    dict(name="unrelated", group="item", verdict="pass"),
                    dict(name="reward", verdict="fail"),
                    dict(name="explicit", group="x", reward_key="reward", verdict="pass"),
                    dict(name="many", reward_keys=["x", "reward", "x", "absent", {}], verdict="pass"),
                    dict(name="absent", group="x", contributes_to="missing", verdict="fail"),
                    dict(name="conflict", group="x", verdict="pass"),
                    dict(name="conflict", group="reward", verdict="pass"),
                    dict(name="ignored", group="x", verdict="skipped"),
                ]
            ),
        )
        (row,) = self.index.snapshot()["trials"]
        self.assertEqual(
            row["checkRewards"],
            {
                "exact": ["x"],
                "legacy": ["x"],
                "explicit": ["reward"],
                "many": ["x", "reward"],
                "absent": [],
                "conflict": [],
            },
        )
        self.assertEqual(row["checkGroups"]["legacy"], "x")
        self.assertNotIn("conflict", row["checkGroups"])
        self.assertNotIn("ignored", row["checkGroups"])

    def test_only_implicit_unmatched_groups_allow_guide_links(self):
        self.write(
            "j/t/result.json",
            dict(task_name="example", source="records", verifier_result=dict(rewards={"quality": 1})),
        )
        self.write(
            "j/t/verifier/reward-details.json",
            dict(
                assertions=[
                    dict(name="columns", group="schema", level="gate", verdict="pass"),
                    dict(name="order", group="schema", reward_keys=[], verdict="fail"),
                    dict(name="types", group="schema", reward_key="missing", verdict="pass"),
                    dict(name="values", group="quality", verdict="pass"),
                    dict(name="ambiguous", group="schema", verdict="fail"),
                    dict(name="ambiguous", group="other", verdict="pass"),
                ]
            ),
        )
        (row,) = self.index.snapshot()["trials"]
        self.assertEqual(row["checkGroups"]["columns"], "schema")
        self.assertNotIn("columns", row["checkRewards"])
        self.assertNotIn("ambiguous", row["checkGroups"])
        self.assertEqual(
            row["checkRewards"],
            {"order": [], "types": [], "values": ["quality"], "ambiguous": []},
        )

    def test_adhoc_tasks_and_provider_qualified_models(self):
        for trial, provider, model in [
            ("a", "provider-a", "base"),
            ("b", "provider-b", "base"),
            ("c", "provider-b", "provider-b/base"),
            ("d", "harbor-skip-parsing", "provider-a/base"),
        ]:
            self.write(
                f"job/{trial}/result.json",
                dict(
                    id=trial,
                    task_name="solo",
                    source=None,
                    agent_info=dict(name="bot", model_info=dict(provider=provider, name=model)),
                ),
            )
        snapshot = self.index.snapshot()
        self.assertEqual({row["dataset"] for row in snapshot["trials"]}, {"adhoc"})
        self.assertEqual(
            {system["model"] for system in snapshot["systems"]}, {"provider-a/base", "provider-b/base"}
        )

    def test_regrades_multiple_sources_and_missing_original(self):
        for job in ("a", "b", "c", "d"):
            self.write(f"{job}/result.json", dict(id=job, stats={}))
        for t in ("a", "b"):
            self.write(
                f"{t}/trial/result.json",
                dict(
                    id=t,
                    task_name="example",
                    agent_execution=TIMING,
                    agent_info=dict(name="bot", model_info=dict(name=t)),
                    agent_result=dict(cost_usd=1.2, n_input_tokens=31, n_cache_tokens=8),
                ),
            )
        for job, trial, parent in [
            ("c", "x", "a"),
            ("c", "y", "b"),
            ("c", "z", "missing"),
            ("d", "w", "x"),
        ]:
            self.write(
                f"{job}/{trial}/result.json",
                dict(
                    id=trial,
                    task_name="example",
                    config=dict(source_trial=dict(trial_id=parent)),
                    reward_valid=True,
                    exception_info=dict(exception_type="AgentTimeoutError"),
                    verifier_result=dict(rewards=dict(points=0)),
                    agent_result=dict(cost_usd=0),
                ),
            )
        s = self.index.snapshot()
        self.assertEqual(s["jobs"][2]["sources"], ["a", "b"])
        rows = {r["id"]: r for r in s["trials"]}
        end = rows["w"]
        self.assertEqual((end["origin"], end["source"]), ("a", "x"))
        self.assertEqual(end["system"], rows["a"]["system"])
        self.assertEqual((end["seconds"], end["cost"], end["input"], end["cache"]), (4.5, 1.2, 31, 8))
        self.assertTrue(end["valid"])
        self.assertEqual(end["error"], "AgentTimeoutError")
        self.assertEqual(rows["z"]["origin"], "missing")
        self.assertIsNone(rows["z"]["seconds"])

    def test_source_id_fallback_without_following_recorded_paths(self):
        source = self.write(
            "original/t/result.json", dict(id="original", task_name="example", agent_execution=TIMING)
        )
        for name, cfg in [("null", {"trial_id": None}), ("absent", {}), ("missing", {})]:
            cfg.update(action="regrade", path=str(source.parent))
            self.write(
                f"again/{name}/result.json",
                dict(task_name="example", id=name, config=dict(source_trial=cfg)),
            )
            if name != "missing":
                self.write(f"again/{name}/lock.json", dict(source_trial=dict(trial_id="original")))
        snapshot = self.index.snapshot()
        self.assertNotIn(str(source.parent), json.dumps(snapshot))
        rows = {r["id"]: r for r in snapshot["trials"]}
        for name in ("null", "absent"):
            self.assertEqual(rows[name]["origin"], "original")
            self.assertEqual(rows[name]["seconds"], 4.5)
        self.assertIsNone(rows["missing"]["source"])
        self.assertEqual(rows["missing"]["origin"], "missing")
        self.assertTrue(rows["missing"]["regrade"])
        self.assertIsNone(rows["missing"]["seconds"])
        (warning,) = snapshot["warnings"]
        self.assertIn("missing", warning)
        self.assertIn("cannot be deduplicated", warning)
        self.assertEqual(snapshot, self.index.snapshot())

    def test_skill_variant_is_a_safe_display_hint_only(self):
        self.write("job/t/result.json", dict(task_name="example"))
        original_id = None
        for source, expected in [
            ("/HIDDEN/skills/skill", "default"),
            ("skills/short/skill", "short"),
            (r"C:\HIDDEN\skills\v2.0-a_b\skill", "v2.0-a_b"),
            ("skills/a/b/skill", None),
            ("skills/short/different", None),
            ("skills/../skill", None),
            ("skills/long label/skill", None),
            ("skills/" + "a" * 33 + "/skill", None),
            ("skills/secretHIDDEN/skill", None),
            ("skills/sk-HIDDEN/skill", None),
            ("/HIDDEN/projects/short/skill", None),
            ([], None),
        ]:
            with self.subTest(source=source):
                self.write(
                    "job/t/lock.json", dict(skills=[dict(name="skill", digest="same", source=source)])
                )
                (system,) = self.index.snapshot()["systems"]
                self.assertEqual(system.get("skillVariant"), expected)
                self.assertNotIn("HIDDEN", json.dumps(system))
                original_id = original_id or system["id"]
                self.assertEqual(system["id"], original_id)

    def test_step_usage(self):
        step = dict(
            agent_result=dict(cost_usd=1, n_output_tokens=3),
            agent_execution=TIMING,
            exception_info=dict(exception_type="ApiError"),
        )
        self.write(
            "j/t/result.json",
            dict(
                started_at="2026-03-04T09:00:00Z",
                step_results=[step, step],
                reward_valid=False,
                verifier_result=dict(rewards=dict(foo=1)),
            ),
        )
        (row,) = self.index.snapshot()["trials"]
        self.assertEqual((row["cost"], row["output"], row["seconds"]), (2, 6, 9))
        self.assertEqual(row["executed"], "2026-03-04T10:00:00+00:00")
        self.assertEqual(row["error"], "ApiError")
        self.assertFalse(row["valid"])
        self.assertIsNone(row["input"])

    def test_refresh_and_incomplete_files(self):
        self.write("j/lock.json", dict(trials=[{}, {}]))
        file = self.write("j/t/result.json", {})
        file.write_text("{")
        self.write("j/u/config.json", {"agent": {}})
        first = self.index.snapshot()
        self.assertEqual(first["jobs"][0]["expected"], 2)
        self.assertEqual(first["trials"], [])
        self.assertTrue(first["warnings"])
        self.write("j/t/result.json", dict(task_name="example", id="T"))
        changed = self.index.snapshot()
        self.assertEqual(self.index.trial_dir("T"), file.parent)
        with patch("harbor_dash.index._read", side_effect=AssertionError):
            self.assertEqual(changed, self.index.snapshot())
        file.unlink()
        self.assertFalse(self.index.snapshot()["trials"])
        self.assertIsNone(self.index.trial_dir("T"))

    def test_ignore_links_and_hidden_sources(self):
        outside = self.write("../outside/result.json", dict(task_name="outside"))
        directory = self.write("j/t/result.json", dict(task_name="safe", id="s")).parent
        (directory / "verifier").symlink_to(outside.parent)
        (directory.parent / "link").symlink_to(outside.parent)
        (directory / "config.json").symlink_to(outside)
        self.write("j/.sources/result.json", dict(task_name="copy"))
        (row,) = self.index.snapshot()["trials"]
        self.assertEqual(row["task"], "safe")
        self.assertIsNone(self.index.trial_dir("../outside"))
        directory.rename(directory.with_name("moved"))
        directory.symlink_to(outside.parent)
        self.assertIsNone(self.index.trial_dir("s"))

    def test_bare_trial_collection_and_malformed_fields(self):
        self.write(
            "job/t/result.json",
            dict(
                task_name="x",
                source=[],
                config=42,
                agent_result=1,
                verifier_result={"rewards": []},
                started_at="yesterday",
                step_results=[{}, 4],
            ),
        )
        self.assertEqual(self.index.snapshot(), Index(self.jobs / "job").snapshot())
