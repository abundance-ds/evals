"""Generate deterministic synthetic Harbor records for local dashboard QA only.

Usage: python3 tests/sample_jobs.py "$(mktemp -d)"
No model, environment or Harbor installation is required.
"""

import argparse
import hashlib
import json
import random
from datetime import datetime, timedelta, timezone
from pathlib import Path

TASKS = (
    "normalize-currency parse-iso-date flatten-object preserve-null sort-events merge-streams "
    "group-transactions identify-duplicates filter-columns infer-types decode-unicode parse-headers "
    "normalize-whitespace escape-fields split-records validate-schema summarize-records format-report "
    "weighted-mean sliding-window find-outliers segment-series cyclic-buffer smooth-noise "
    "resample-hourly clip-range compute-distance generate-percentiles integrate-signal "
    "fit-line estimate-trend detect-spikes"
).split()
MODELS = "alder birch cedar dogwood elm fir ginkgo hazel iris juniper kapok larch".split()
START = datetime(2026, 8, 1, 10, tzinfo=timezone.utc)


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8") as file:
        json.dump(data, file)


def write_evidence(folder, result, quality, date):
    """A synthetic transcript and its files. No tool or model is invoked."""
    task = result["task_name"]
    rewards = result["verifier_result"]["rewards"]
    assertions = []
    if "reward" in rewards:
        assertions.append(
            dict(
                name="round-trip",
                reward_key="reward",
                verdict="pass" if quality > 0.6 else "fail",
                about="Does a record survive conversion and its inverse?",
                detail=f"Simulated quality {quality:.4f}",
            )
        )
    write(folder / "verifier/reward-details.json", dict(rewards=rewards, assertions=assertions))
    rows = "record,value\n" + "".join(f"{n},example-{n}\n" for n in range(1, 13))
    write(folder / "artifacts/summary.json", dict(synthetic=True, task=task))
    (folder / "artifacts/records.csv").write_text(rows, encoding="utf-8")
    (folder / "trial.log").write_text(f"Simulating {task}\n", encoding="utf-8")

    steps = [dict(source="user", message=f"Transform the example records for {task}.")]
    for command, output in (
        ("cat input.csv", rows),
        ("python transform.py input.csv", "Wrote records.csv"),
        ("cat records.csv", rows),
        ("python validate.py records.csv", "Read 12 records"),
    ):
        call_id = f"call-{len(steps)}"
        steps.append(
            dict(
                source="agent",
                message="",
                tool_calls=[
                    dict(tool_call_id=call_id, function_name="bash", arguments=dict(command=command))
                ],
                observation=dict(results=[dict(source_call_id=call_id, content=output)]),
            )
        )
    steps.append(dict(source="agent", message="The example records are in records.csv."))
    for i, step in enumerate(steps, 1):
        step.update(step_id=i, timestamp=(date + timedelta(seconds=i)).isoformat())
    write(
        folder / "agent/trajectory.json",
        dict(
            schema_version="ATIF-v1.8",
            session_id=result["id"],
            agent=dict(
                name="sample-agent", version="1.0", model_name=result["config"]["agent"]["model_name"]
            ),
            steps=steps,
        ),
    )


def make_jobs(root):
    rng = random.Random(42)
    # The first two jobs share many tasks. Last two systems are alternate
    # configurations of existing models. Regrades replace only a subset.
    plans = [
        ("records-baseline", "records", range(18), range(14), 2),
        ("records-repeats", "records", range(4, 14), range(8), 2),
        ("signals-baseline", "signals", range(18, 32), range(13), 2),
        ("records-regrade", "records", range(4), range(14), 2),
    ]
    for day, (label, dataset, tasks, systems, repeats) in enumerate(plans):
        job = root / ("synthetic-" + label)
        start = START + timedelta(days=day)
        regrade = label.endswith("regrade")
        count = 0
        for t in tasks:
            name = TASKS[t]
            version = 2 if regrade or (day == 1 and t == 5) else 1
            checksum = hashlib.sha256(f"{name}-{version}".encode()).hexdigest()
            for s in systems:
                if s >= 10 and (t + s) % 4 == 0:
                    continue
                for attempt in range(repeats):
                    uid = f"{t:02}-{s:02}-{attempt}"
                    folder = job / f"{name}__{uid}"
                    config = dict(
                        task=dict(name=name),
                        agent=dict(
                            name="sample-agent",
                            model_name="synthetic/" + MODELS[s % len(MODELS)],
                            kwargs=dict(temperature=0.8 if s >= 12 else 0.2, reasoning_effort="low"),
                        ),
                    )
                    if regrade:
                        config["source_trial"] = dict(action="regrade", trial_id="sample-0-" + uid)
                    date = start + timedelta(seconds=count * 10)
                    count += 1
                    target = 0.43 + 0.04 * s + 0.055 * (t % 9 - 4)
                    quality = round(min(1, max(0, rng.gauss(target, 0.15))), 4)
                    rewards = {"reward": quality, "net points": round(14 * quality - 7, 3)}
                    if count % 6:
                        rewards["schema_match"] = int(quality > 0.55)
                    error = None
                    if count % 43 == 0:
                        error = "RewardFileNotFoundError"
                        rewards = {}
                    elif count % 29 == 0:
                        error = "ApiRateLimitError"
                    elif count % 19 == 0:
                        error = "AgentTimeoutError"
                        rewards["reward"] = 0
                    elif count % 17 == 0:
                        del rewards["reward"]
                    seconds = 300 if error == "AgentTimeoutError" else rng.uniform(8, 40 + s * 10)
                    finish = date + timedelta(seconds=seconds)
                    usage = dict(
                        n_input_tokens=rng.randint(4000, 17000),
                        n_output_tokens=int(seconds * 22),
                        n_cache_tokens=rng.randint(0, 3000),
                    )
                    if s != 11:
                        usage["cost_usd"] = round((s + 1) * seconds / 6000, 6)
                    result = dict(
                        id=f"sample-{day}-{uid}",
                        trial_name=folder.name,
                        task_name=name,
                        source=dataset,
                        task_checksum=checksum,
                        config=config,
                        started_at=date.isoformat(),
                        finished_at=finish.isoformat(),
                        agent_info=dict(version="1.0"),
                        agent_result=None if regrade else usage,
                        agent_execution=None
                        if regrade
                        else dict(started_at=date.isoformat(), finished_at=finish.isoformat()),
                        exception_info=dict(exception_type=error) if error else None,
                        reward_valid=error in (None, "AgentTimeoutError"),
                        verifier_result=dict(rewards=rewards),
                    )
                    write(folder / "result.json", result)
                    # A complete set of previews for one job keeps the demo small.
                    if label == "records-repeats":
                        write_evidence(folder, result, quality, date)
        write(
            job / "result.json",
            dict(
                id=job.name,
                config=dict(job_name=job.name),
                started_at=start.isoformat(),
                finished_at=(start + timedelta(seconds=count * 10 + 300)).isoformat(),
                n_total_trials=count,
            ),
        )
    pending = root / "synthetic-pending"
    write(
        pending / "result.json",
        dict(
            id=pending.name,
            config=dict(job_name=pending.name),
            started_at=(START + timedelta(days=5)).isoformat(),
            finished_at=None,
            n_total_trials=24,
        ),
    )
    write(pending / "estimate-trend__pending/config.json", dict(task=dict(name="estimate-trend")))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    target = parser.parse_args().directory
    target.mkdir(exist_ok=True)
    if target.is_symlink() or any(target.iterdir()):
        parser.error("Choose an empty temporary directory")
    make_jobs(target)
    print(target.resolve())
