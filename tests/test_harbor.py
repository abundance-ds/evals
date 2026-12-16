"""Optional contract test using Harbor's own serializers. No jobs are run."""

import unittest
from datetime import datetime, timedelta, timezone
from importlib.util import find_spec
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from harbor_dash.index import Index


@unittest.skipUnless(find_spec("harbor"), "install harbor==0.28.0 to test its on-disk schema")
class HarborCompatibility(unittest.TestCase):
    def test_native_results(self):
        from harbor.models.job.result import JobResult, JobStats
        from harbor.models.trial.result import TrialResult

        with TemporaryDirectory() as work:
            jobs = Path(work) / "jobs"
            start = datetime(2026, 1, 1, tzinfo=timezone.utc)
            trials = []
            for name, dataset, fields in [
                ("single", None, dict(agent_result=dict(cost_usd=0.1, n_input_tokens=20))),
                (
                    "multi",
                    "records",
                    dict(
                        step_results=[
                            dict(step_name="prepare", agent_result=dict(cost_usd=0.02, n_input_tokens=10)),
                            dict(step_name="verify", agent_result=dict(cost_usd=0.03, n_output_tokens=5)),
                        ]
                    ),
                ),
            ]:
                job = jobs / name
                trial = job / "convert__example"
                trial.mkdir(parents=True)
                task = Path(work) / "convert"
                result = TrialResult(
                    task_name=task.name,
                    trial_name=trial.name,
                    trial_uri=trial.as_uri(),
                    task_id={"path": task},
                    source=dataset,
                    task_checksum="1" * 64,
                    config={"task": {"path": task}, "agent": {"name": "oracle"}},
                    agent_info={"name": "oracle", "version": "1"},
                    verifier_result={"rewards": {"accuracy": 0.75, "valid": 1.0}},
                    started_at=start,
                    finished_at=start + timedelta(seconds=10),
                    **fields,
                )
                meta = JobResult(
                    id=uuid4(),
                    started_at=start,
                    finished_at=result.finished_at,
                    n_total_trials=1,
                    stats=JobStats(),
                )
                (job / "result.json").write_text(meta.model_dump_json())
                (trial / "result.json").write_text(result.model_dump_json())
                (row,) = Index(job).snapshot()["trials"]
                self.assertEqual(row["dataset"], dataset or "adhoc")
                self.assertEqual(row["rewards"], result.verifier_result.rewards)
                self.assertEqual(row["valid"], result.reward_valid)
                self.assertEqual(
                    (row["input"], row["cache"], row["output"], row["cost"]),
                    result.compute_token_cost_totals(),
                )
                trials.append(row)
            self.assertCountEqual(Index(jobs).snapshot()["trials"], trials)
