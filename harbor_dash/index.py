"""Read-only, dependency-free projections of local Harbor jobs.

Only immediate job/trial directories and known JSON documents are indexed.
Source paths in recorded configs are never followed.
"""

import hashlib
import json
import os
import re
import stat
from datetime import datetime
from pathlib import Path
from threading import RLock

from . import files
from .redact import SECRET, description, redact


def _obj(value):
    return value if isinstance(value, dict) else {}


def _objects(value):
    return [v for v in value if isinstance(v, dict)] if isinstance(value, list) else []


def _name(*values):
    for value in values:
        if isinstance(value, str) and value.strip():
            value = value.strip().encode("utf-8", "replace").decode()
            if "://" in value or value.startswith(("/", "~/", "./", "../")) or "\\" in value:
                value = value.replace("\\", "/").rstrip("/").rsplit("/", 1)[-1]
            return redact(value[:256])


def _hash(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()[:20]


def _number(value):
    if type(value) in (float, int) and abs(value) < 1e100:
        return value


def _date(value):
    if isinstance(value, str):
        try:
            return datetime.fromisoformat(value).isoformat()
        except (ValueError, OverflowError):
            pass


def _seconds(timing):
    start = _date(timing.get("started_at"))
    end = _date(timing.get("finished_at"))
    if start and end:
        try:
            seconds = (datetime.fromisoformat(end) - datetime.fromisoformat(start)).total_seconds()
            return seconds if seconds >= 0 else None
        except TypeError:  # mixed naive and offset-aware datetimes
            pass


def _total(values):
    present = [v for v in values if v is not None]
    return sum(present) if present else None


def _skill_variant(skill):
    """Return only the optional folder label, never resolve the recorded path."""
    source = skill.get("source")
    if not isinstance(source, str) or "://" in source:
        return None
    parts = source.replace("\\", "/").rstrip("/").rsplit("/", 3)
    if len(parts) < 2 or not parts[-1] or parts[-1] != skill.get("name"):
        return None
    if parts[-2] == "skills":
        return "default"
    if len(parts) < 3 or parts[-3] != "skills":
        return None
    label = parts[-2]
    if (
        re.fullmatch(r"[a-zA-Z0-9._-]{1,32}", label)
        and label not in (".", "..")
        and not SECRET.search(label)
        and redact(label) == label
        and not re.search(r"(?i)^(sk-|gh[pousr]_|github_pat_|AIza|AKIA|ASIA|xox.-|bearer)", label)
    ):
        return label


def _system(result, config, lock):
    info = _obj(result.get("agent_info"))
    locked = _obj(lock.get("agent"))
    agent = {**locked, **_obj(config.get("agent"))}
    kwargs = {**_obj(locked.get("kwargs")), **_obj(agent.get("kwargs"))}
    model = _name(agent.get("model_name"), locked.get("model_name"))
    if not model:
        # Without the configured slug, Harbor may store the provider separately.
        model_info = _obj(info.get("model_info"))
        model = _name(model_info.get("name"))
        provider = _name(model_info.get("provider"))
        if model and provider and provider not in ("unknown", "harbor-skip-parsing"):
            if not model.startswith(provider + "/"):
                model = f"{provider}/{model}"
    locked_skills = _objects(lock.get("skills"))
    skills = [
        dict(name=_name(skill.get("name")), digest=_name(skill.get("digest"))) for skill in locked_skills
    ]
    if not skills and isinstance(agent.get("skills"), list):
        skills = [
            dict(name=_name(name.split("/")[-1]), digest=None)
            for name in agent["skills"]
            if isinstance(name, str)
        ]
    # Only expose named, non-secret controls. Never return arbitrary kwargs,
    # environment variables, endpoint URLs, traces, prompts, or skill paths.
    settings = {}
    for key in (
        "temperature",
        "top_p",
        "max_tokens",
        "max_turns",
        "max_steps",
        "max_output_tokens",
        "thinking_budget",
        "seed",
    ):
        if (value := _number(kwargs.get(key))) is not None:
            settings[key] = value
    for key in ("override_timeout_sec", "max_timeout_sec"):
        if (value := _number(agent.get(key))) is not None:
            settings[key] = value
    instructions = [_name(i.get("digest")) for i in _objects(lock.get("extra_instructions"))]
    if instructions:
        settings["instructions"] = _hash(instructions)
    system = dict(
        model=model or "unknown",
        agent=_name(agent.get("name"), info.get("name")) or "unknown",
        version=_name(info.get("version"), kwargs.get("version")),
        effort=_name(kwargs.get("reasoning_effort"), kwargs.get("thinking")),
        skills=skills,
        settings=settings,
    )
    system["id"] = "system-" + _hash(system)
    variants = {_skill_variant(skill) for skill in locked_skills}
    if len(variants) == 1 and None not in variants:
        system["skillVariant"] = variants.pop()
    return system


def _scores(values):
    return {
        key: value for k, value in _obj(values).items() if (key := _name(k)) and _number(value) is not None
    }


def _contributors(assertion, group, rewards):
    # Explicit links override group conventions, even if a named score is
    # absent in this trial. Never infer an aggregate from a lone reward.
    links = []
    explicit = False
    for key in ("reward_key", "reward_keys", "reward", "rewards", "contributes_to"):
        if key in assertion:
            explicit = True
            value = assertion[key]
            for name in value if isinstance(value, list) else [value]:
                if isinstance(name, str) and name in rewards and name not in links:
                    links.append(name)
    if explicit:
        return links
    # Only an absent link allows a dataset guide to supply the association.
    return [group] if group in rewards else None


def _checks(details, rewards):
    checks, groups, links, descriptions = {}, {}, {}, {}
    for assertion in _objects(details.get("assertions")):
        name, verdict = _name(assertion.get("name")), assertion.get("verdict")
        if name and verdict in ("pass", "fail"):
            duplicate = name in checks
            checks[name] = int(verdict == "pass")
            text = description(assertion.get("about"), 1024) or description(
                assertion.get("description"), 1024
            )
            if text:
                descriptions[name] = text
            raw_group = assertion.get("group")
            if not isinstance(raw_group, str) or not raw_group.strip():
                raw_group = assertion.get("level")
            group = _name(raw_group)
            if group != raw_group:
                # Redacted or shortened labels cannot establish an exact match.
                group = None
            parents = _contributors(assertion, group, rewards)
            if duplicate and (groups.get(name) != group or links.get(name) != parents):
                # The flat checks map cannot distinguish contradictory records.
                groups.pop(name, None)
                links[name] = []
                continue
            if group:
                groups[name] = group
            if parents is not None:
                links[name] = parents
    return checks, groups, links, descriptions


def _trial(path, result, config, lock, details):
    task = _obj(lock.get("task"))
    cfg_task = _obj(config.get("task"))
    source = _obj(config.get("source_trial"))
    locked_source = _obj(lock.get("source_trial"))
    regrade = bool(source or locked_source)
    steps = _objects(result.get("step_results"))
    errors = [
        _obj(record.get("exception_info"))
        for record in [result, *steps]
        if record.get("exception_info") is not None
    ]
    rewards = _scores(_obj(result.get("verifier_result")).get("rewards"))
    valid = result.get("reward_valid")
    if not isinstance(valid, bool):
        valid = bool(rewards) and all(
            _obj(e.get("policy")).get("has_valid_reward") is not False for e in errors
        )

    # Harbor stores aggregates OR per-step contexts. Summing both overcounts.
    contexts = (
        [_obj(result.get("agent_result"))]
        if isinstance(result.get("agent_result"), dict)
        else [_obj(step.get("agent_result")) for step in steps]
    )
    timing = _obj(result.get("agent_execution"))
    timings = [timing] if timing else [_obj(step.get("agent_execution")) for step in steps]
    seconds = _total(_seconds(t) for t in timings)
    executed = next((start for t in timings if (start := _date(t.get("started_at")))), None)

    def usage(key):
        return _total(_number(context.get(key)) for context in contexts)

    uid = _name(result.get("id")) or "trial-" + _hash([path.parent.name, path.name])
    # Match JobStats.increment for tasks run outside a named dataset.
    dataset = _name(result.get("source"), task.get("source"), cfg_task.get("source")) or "adhoc"
    checks, groups, links, descriptions = _checks(details, rewards)
    return dict(
        id=uid,
        dir=_name(path.name),
        dataset=dataset,
        task=_name(
            result.get("task_name"), task.get("name"), cfg_task.get("name"), path.name.split("__")[0]
        )
        or "unknown",
        digest=_name(task.get("digest"), result.get("task_checksum"), task.get("version")),
        source=_name(source.get("trial_id"), locked_source.get("trial_id")),
        regrade=regrade,
        started=_date(result.get("started_at")),
        finished=_date(result.get("finished_at")),
        executed=None if regrade else executed or _date(result.get("started_at")),
        seconds=seconds,
        wall=_seconds(result),
        steps=len(steps),
        cost=usage("cost_usd"),
        input=usage("n_input_tokens"),
        output=usage("n_output_tokens"),
        cache=usage("n_cache_tokens"),
        error=(_name(errors[0].get("exception_type")) or "Exception") if errors else None,
        valid=valid,
        rewards=rewards,
        checks=checks,
        checkGroups=groups,
        checkRewards=links,
        checkDescriptions=descriptions,
    )


def _job(path, result, config, lock):
    stats = _obj(result.get("stats"))
    expected = _number(result.get("n_total_trials"))
    if expected is None and isinstance(lock.get("trials"), list):
        expected = len(lock["trials"])
    return dict(
        id=_name(result.get("id")) or "job-" + _hash(path.name),
        name=_name(config.get("job_name"), path.name),
        dir=_name(path.name),
        recordedCost=_number(stats.get("cost_usd")),
        metrics={
            _name(name): [_scores(metric) for metric in _objects(_obj(group).get("metrics"))]
            for name, group in _obj(stats.get("evals")).items()
            if _name(name)
        },
        started=_date(result.get("started_at")) or _date(lock.get("created_at")),
        finished=_date(result.get("finished_at")),
        expected=expected,
        harbor=_name(_obj(lock.get("harbor")).get("version")),
        regrade=any(s.get("action") == "regrade" for s in _objects(config.get("source_jobs"))),
    )


def _link(trials, jobs):
    """Attach the original agent context, preserving each independent verdict."""
    for row in trials.values():
        job = jobs[row["job"]]
        job["regrade"] |= row["regrade"]
        parent = trials.get(row["source"])
        if parent and parent["job"] not in job["sources"]:
            job["sources"].append(parent["job"])
        seen = set()
        current = row
        while current["source"] and current["source"] in trials:
            seen.add(current["id"])
            if current["source"] in seen:
                current = None
                break
            current = trials[current["source"]]
        if current is None:
            row["origin"] = row["id"]
            continue
        row["origin"] = current["source"] or current["id"]
        if current is not row:
            for field in ("system", "executed", "seconds", "cost", "input", "output", "cache"):
                if current[field] is not None:
                    row[field] = current[field]


def _children(path):
    try:
        with os.scandir(path) as entries:
            return sorted(
                path / entry.name
                for entry in entries
                if not entry.name.startswith(".") and entry.is_dir(follow_symlinks=False)
            )
    except OSError:
        return []


def _stamp(path):
    try:
        s = path.lstat()
        if stat.S_ISREG(s.st_mode):
            return s.st_ino, s.st_size, s.st_mtime_ns, s.st_ctime_ns
    except OSError:
        pass


def _read(root, path, size):
    limit = 64 << 20 if path.name == "lock.json" else 8 << 20
    if size > limit:
        raise ValueError
    with files.directory(root) as folder:
        data = files.read(folder, path.relative_to(root).parts, size)
    if len(data) != size:
        raise ValueError
    value = json.loads(data)
    if not isinstance(value, dict):
        raise ValueError
    return value


class Index:
    """Cache sanitized projections by file metadata, never raw configs or logs."""

    def __init__(self, root: Path):
        self.root = Path(root).resolve()
        self._lock = RLock()
        self._cache = {}
        self._paths = {}

    def trial_dir(self, id: str) -> Path | None:
        with self._lock:
            path = self._paths.get(id)
            try:
                if path and path.is_dir() and path.resolve() == path:
                    return path
            except (OSError, RuntimeError):
                pass
            return None

    def snapshot(self):
        with self._lock:
            return self._scan()

    def _scan(self):
        warnings, cache, paths = [], {}, {}
        jobs, trials, systems = {}, {}, {}

        def project(path, trial=False):
            files = [path / f for f in ("result.json", "config.json", "lock.json")]
            if not (path / "verifier").is_symlink():
                files.append(path / "verifier" / "reward-details.json")
            signature = tuple(_stamp(f) for f in files)
            if not any(signature):
                return None
            previous = cache.get(path) or self._cache.get(path)
            if previous and previous[0] == signature:
                cache[path] = previous
                warnings.extend(previous[2])
                return previous[1]

            issues = []

            def read(i):
                if i >= len(files) or not signature[i]:
                    return {}
                try:
                    return _read(self.root, files[i], signature[i][1])
                except (OSError, ValueError, RecursionError, OverflowError):
                    issues.append(f"{_name(path.name)} · unreadable {files[i].name}")
                    return {}

            result = read(0)
            config = _obj(result.get("config")) or read(1)
            lock = read(2)
            value = None
            if any(
                k in result
                for k in (
                    "task_name",
                    "trial_name",
                    "agent_info",
                    "verifier_result",
                    "agent_result",
                    "step_results",
                )
            ):
                row = _trial(path, result, config, lock, read(3))
                if row["regrade"] and not row["source"]:
                    issues.append(
                        f"{row['dir']} · Missing source trial ID. "
                        "This regrade cannot be deduplicated against its original."
                    )
                value = (row, _system(result, config, lock))
            elif trial:
                if signature[0] and not issues:
                    issues.append(f"{_name(path.name)} · incomplete trial result")
                elif not signature[0] and (config or lock):
                    issues.append(f"{_name(path.name)} · no trial result yet")
            elif (
                "stats" in result
                or "n_total_trials" in result
                or "job_name" in config
                or "trials" in lock
                or "agents" in config
            ):
                value = _job(path, result, config, lock)
            cache[path] = (signature, value, issues)
            warnings.extend(issues)
            return value

        direct = project(self.root)
        children = _children(self.root)
        if isinstance(direct, dict):
            candidates = [(self.root, direct)]
        else:
            candidates = [(d, project(d)) for d in children]
            # A job can survive the loss of all job-level JSON, e.g. a
            # collection of exported trials. Recognize it by its children.
            if any(isinstance(record, dict) for _, record in candidates):
                candidates = [(d, meta) for d, meta in candidates if not isinstance(meta, tuple)]
            elif any(isinstance(record, tuple) for _, record in candidates):
                candidates = [(self.root, None)]
        for directory, metadata in candidates:
            entries = []
            for folder in children if directory == self.root else _children(directory):
                record = project(folder, trial=True)
                if isinstance(record, tuple):
                    entries.append((folder, *record))
            if not metadata and not entries:
                continue
            job = dict(metadata or _job(directory, {}, {}, {}), sources=[])
            if job["id"] in jobs:
                warnings.append(f"{job['name']} · duplicate job ID skipped")
                continue
            jobs[job["id"]] = job
            for folder, trial, system in entries:
                if trial["id"] in trials:
                    warnings.append(f"{trial['dir']} · duplicate trial ID skipped")
                    continue
                previous = systems.get(system["id"])
                if previous and previous.get("skillVariant") != system.get("skillVariant"):
                    # The same skill content can live under different names.
                    system = {k: v for k, v in system.items() if k != "skillVariant"}
                systems[system["id"]] = system
                trials[trial["id"]] = dict(trial, job=job["id"], system=system["id"])
                paths[trial["id"]] = folder

        _link(trials, jobs)
        active = {t["system"] for t in trials.values()}
        self._cache, self._paths = cache, paths
        return dict(
            jobs=list(jobs.values()),
            trials=list(trials.values()),
            warnings=warnings,
            systems=[s for key, s in systems.items() if key in active],
        )
