"""Read-only, bounded previews of Harbor trial outputs. All paths are server-selected."""

import csv
import hashlib
import io
import json
import math
import os
import re
import stat
from itertools import islice
from pathlib import Path

from .files import directory, read
from .redact import SECRET, redact

PREVIEW = 256 * 1024
TRAJECTORY = 16 * 1024 * 1024
TRAJECTORY_TEXT = 3_000_000
MAX_STEPS = 2000
MAX_FILES = 400
MAX_ENTRIES = 4000

# Only scalar settings. Never return raw config, lock, agent sessions, env or kwargs.
SETTINGS = {
    "": ("timeout_multiplier", "agent_timeout_multiplier", "verifier_timeout_multiplier"),
    "task": ("name", "git_commit_id"),
    "agent": (
        "name",
        "model_name",
        "model_api_format",
        "override_timeout_sec",
        "override_setup_timeout_sec",
        "max_timeout_sec",
        "resume_trajectory",
    ),
    "agent.kwargs": ("temperature", "reasoning_effort", "thinking", "max_tokens", "seed"),
    "environment": (
        "type",
        "force_build",
        "delete",
        "record",
        "override_cpus",
        "override_memory_mb",
        "override_storage_mb",
        "override_gpus",
    ),
    "verifier": ("disable", "override_timeout_sec", "max_timeout_sec"),
    "source_trial": ("action", "type", "trial_id"),
}
_SKIP = re.compile(r"(?i)^(id_rsa|id_ed25519|config\.json|lock\.json)$|\.(key|pem|p12|pfx|env)$")


def _dict(value):
    return value if isinstance(value, dict) else {}


def _array(value):
    return value if isinstance(value, list) else []


def _kind(parts):
    if parts[0] == "steps":
        parts = parts[2:]
    if len(parts) < 2:
        return "logs" if parts and parts[0] in ("exception.txt", "trial.log") else None
    if parts[0] in ("agent", "user-agent"):
        if parts[-1] == "trajectory.json":
            return "trajectory"
        return "logs" if parts[-1].endswith((".log", "-stdout.txt", "-stderr.txt")) else None
    return parts[0] if parts[0] in ("artifacts", "verifier") else None


def _catalog(root):
    files = {}
    remaining = MAX_ENTRIES

    def scan(folder, path):
        nonlocal remaining
        with os.scandir(folder) as entries:
            for entry in entries:
                if remaining <= 0 or len(files) >= MAX_FILES:
                    return
                remaining -= 1
                name = entry.name
                if name.startswith(".") or SECRET.search(name) or _SKIP.search(name):
                    continue
                if redact(name) != name or not name.isprintable():
                    continue
                if (not path or (path[0] == "steps" and len(path) == 2)) and name not in (
                    "steps",
                    "agent",
                    "user-agent",
                    "artifacts",
                    "verifier",
                    "exception.txt",
                    "trial.log",
                ):
                    continue
                parts = (*path, name)
                try:
                    info = entry.stat(follow_symlinks=False)
                    if stat.S_ISDIR(info.st_mode) and len(parts) < 14:
                        with directory(name, folder) as child:
                            scan(child, parts)
                    elif stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and _kind(parts):
                        key = hashlib.sha256("/".join(parts).encode()).hexdigest()[:24]
                        files[key] = (parts, info.st_size)
                except OSError:
                    continue

    scan(root, ())
    return files, remaining <= 0 or len(files) >= MAX_FILES


def _parse(data):
    try:
        return _dict(json.loads(data))
    except (ValueError, RecursionError):
        return {}


def _settings(root):
    data = {}
    for name in ("config.json", "result.json"):
        try:
            data = _parse(read(root, (name,), PREVIEW))
        except (OSError, ValueError):
            continue
        if name == "result.json":
            data = _dict(data.get("config"))
        if data:
            break
    settings = {}
    for section, keys in SETTINGS.items():
        values = data
        if section:
            for name in section.split("."):
                values = _dict(values.get(name))
        for key in keys:
            value = values.get(key)
            if (
                isinstance(value, str)
                and len(value) < 256
                and "://" not in value
                and not value.startswith("/")
            ):
                value = redact(value)
            elif not isinstance(value, (int, float)) or (
                isinstance(value, float) and not math.isfinite(value)
            ):
                continue
            settings[f"{section}.{key}" if section else key] = value
    return settings


def trial_evidence(trial_dir: Path) -> dict:
    with directory(trial_dir) as root:
        files, limited = _catalog(root)
        settings = _settings(root)
    return {
        "settings": settings,
        "limited": limited,
        "files": [
            {"key": key, "name": "/".join(parts), "kind": _kind(parts), "bytes": size}
            for key, (parts, size) in sorted(files.items(), key=lambda item: item[1][0])
        ],
    }


def _safe(value, depth=0):
    """Filter structured fields before converting JSON to a text preview."""
    if depth > 16:
        return "[nested data omitted]"
    if isinstance(value, dict):
        return {
            redact(k): "[redacted]" if SECRET.search(k) else _safe(v, depth + 1) for k, v in value.items()
        }
    if isinstance(value, list):
        return [_safe(x, depth + 1) for x in value]
    if isinstance(value, str):
        return redact(value)
    if isinstance(value, float) and not math.isfinite(value):
        return None
    return value


def _text(value, limit=None):
    if value is None:
        return ""
    text = redact(value) if isinstance(value, str) else json.dumps(_safe(value), ensure_ascii=False)
    return text if limit is None or len(text) <= limit else text[:limit] + " … [truncated]"


def _content(value):
    if isinstance(value, list):
        return _text(
            "\n".join(
                str(part.get("text") or f"[{part.get('type', 'media')}]")
                for part in value
                if isinstance(part, dict)
            )
        )
    return _text(value)


def _fit_steps(steps):
    """Keep short messages intact and share remaining space among long outputs."""
    sizes = [len(json.dumps(step, ensure_ascii=False)) for step in steps]
    total = sum(sizes)
    if total <= TRAJECTORY_TEXT:
        return

    fields = []
    for step in steps:
        fields.append((step, step, "message"))
        fields.extend((step, call, "args") for call in step["calls"])
        fields.extend((step, result, "text") for result in step["results"])
    remaining = TRAJECTORY_TEXT - total + sum(len(obj[key]) for _, obj, key in fields)
    fields.sort(key=lambda f: len(f[1][f[2]]))
    marker = " … [truncated] … "
    for count, (step, obj, key) in enumerate(fields):
        text = obj[key]
        allowance = max(0, remaining // (len(fields) - count))
        if len(text) > allowance:
            edge = max(0, (allowance - len(marker)) // 2)
            obj[key] = text[:edge] + marker + text[len(text) - edge:]
            step["limited"] = True
        remaining -= len(obj[key])

    # In pathological traces the call metadata alone can exhaust the budget.
    if remaining < 0:
        sizes = [len(json.dumps(step, ensure_ascii=False)) for step in steps]
        total = sum(sizes)
        while total > TRAJECTORY_TEXT and len(steps) > 1:
            middle = (len(steps) - 1) // 2
            total -= sizes.pop(middle)
            steps.pop(middle)


def _trajectory(data):
    raw = _array(_parse(data).get("steps"))
    if not raw:
        return {"notice": "No readable ATIF steps."}
    steps = []
    indices = range(len(raw))
    if len(raw) > MAX_STEPS:
        half = MAX_STEPS // 2
        indices = [*indices[:half], *indices[-half:]]
    for index in indices:
        step = _dict(raw[index])
        calls = _array(step.get("tool_calls"))
        results = _array(_dict(step.get("observation")).get("results"))
        metrics = _dict(step.get("metrics"))
        item = {
            "id": _text(step.get("step_id", index + 1), 50),
            "time": _text(step.get("timestamp"), 64),
            "source": _text(step.get("source"), 64),
            "message": _content(step.get("message")),
            "calls": [
                {
                    "id": _text(c.get("tool_call_id"), 128),
                    "name": _text(c.get("function_name"), 128),
                    "args": _text(c.get("arguments")),
                }
                for c in calls[:100]
                if isinstance(c, dict)
            ],
            "results": [
                {"id": _text(r.get("source_call_id"), 128), "text": _content(r.get("content"))}
                for r in results[:100]
                if isinstance(r, dict)
            ],
            "metrics": {
                k: _text(metrics[k], 48)
                for k in ("prompt_tokens", "completion_tokens", "cost_usd")
                if metrics.get(k) is not None
            },
            "limited": len(calls) > 100 or len(results) > 100,
        }
        steps.append(item)
    _fit_steps(steps)
    return {"steps": steps, "truncated": len(steps) != len(raw) or any(s["limited"] for s in steps)}


def _csv(text, delimiter):
    reader = csv.reader(io.StringIO(text, newline=""), delimiter=delimiter)
    rows = []
    limited = False
    try:
        for i, row in enumerate(islice(reader, 201)):
            if i == 200:
                limited = True
                break
            if i == 0:
                hidden = {n for n, col in enumerate(row) if SECRET.search(col)}
            limited |= len(row) > 60
            rows.append(
                [
                    "[redacted]" if i and n in hidden else _text(cell, 8192)
                    for n, cell in enumerate(row[:60])
                ]
            )
    except csv.Error:
        return {"notice": "CSV preview unavailable."}
    return {"rows": rows, "truncated": limited}


def _preview(parts, data):
    if _kind(parts) == "trajectory":
        if len(data) > TRAJECTORY:
            return {"notice": "Trajectory exceeds the 16 MiB preview limit."}
        return _trajectory(data)
    if b"\x00" in data:
        return {"notice": "Binary file."}
    truncated = len(data) > PREVIEW
    text = data[:PREVIEW].decode("utf-8-sig", "replace")
    ext = Path(parts[-1]).suffix.lower()
    if ext in (".csv", ".tsv"):
        preview = _csv(text, "," if ext == ".csv" else "\t")
    elif ext == ".json":
        try:
            content = _safe(json.loads(text))
        except (ValueError, RecursionError):
            return {"notice": "JSON exceeds 256 KiB." if truncated else "Incomplete or invalid JSON."}
        preview = {"text": json.dumps(content, indent=2, ensure_ascii=False)}
        if _kind(parts) == "verifier":
            assertions = _array(_dict(content).get("assertions"))
            truncated = truncated or len(assertions) > 1000
            preview["assertions"] = [
                {k: _text(a.get(k), 4096) for k in ("name", "verdict", "about", "detail", "group")}
                for a in assertions[:1000]
                if isinstance(a, dict)
            ]
    else:
        preview = {"text": redact(text)}
    preview["truncated"] = truncated or preview.get("truncated", False)
    return preview


def file_evidence(trial_dir: Path, key: str) -> dict:
    """Resolve an opaque ID against the current catalog, never a request path."""
    if not isinstance(key, str) or not re.fullmatch("[0-9a-f]{24}", key):
        raise ValueError("Invalid file ID")
    try:
        with directory(trial_dir) as root:
            catalog, _ = _catalog(root)
            parts, _ = catalog[key]
            limit = TRAJECTORY if _kind(parts) == "trajectory" else PREVIEW
            data = read(root, parts, limit)
    except (OSError, KeyError) as exc:
        raise ValueError("File unavailable") from exc
    return _preview(parts, data)
