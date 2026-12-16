"""Optional, dataset-scoped descriptions for the results table."""

import os
import tomllib

from .files import directory, read
from .redact import SECRET, description

_LIMIT = 256 * 1024
_REQUIRED = ("key", "title", "section", "description")


def _metric(record):
    if not isinstance(record, dict):
        return None
    metric = {key: description(record.get(key)) for key in _REQUIRED}
    if not all(metric.values()) or metric["key"] != record["key"]:
        return None
    for key in ("short", "note", "scoring"):
        if text := description(record.get(key)):
            metric[key] = text
    criteria = record.get("criteria")
    if isinstance(criteria, list):
        metric["criteria"] = [text for value in criteria if (text := description(value))]
    tiers = record.get("tiers")
    if isinstance(tiers, dict):
        metric["tiers"] = {
            label: text
            for label, value in tiers.items()
            if label == description(label) and not SECRET.search(label) and (text := description(value))
        }
    return metric


def _guide(dataset):
    # Both the dataset and its sibling must be direct, unlinked entries in
    # the operator-selected parent. Never derive paths from job metadata.
    with directory(dataset.parent) as parent:
        with directory(dataset.name, parent) as folder:
            try:
                os.stat("task.toml", dir_fd=folder, follow_symlinks=False)
            except FileNotFoundError:
                pass
            else:
                return None  # --tasks points at an individual task
        raw = read(parent, (dataset.name + ".metrics.toml",), _LIMIT)
    if len(raw) > _LIMIT:
        return None
    data = tomllib.loads(raw.decode("utf-8"))
    source = description(data.get("source"))
    records = data.get("metrics")
    if source and isinstance(records, list):
        metrics = [item for record in records if (item := _metric(record))]
        if metrics:
            guide = {"source": source, "metrics": metrics}
            groups = data.get("assertion_rewards")
            if isinstance(groups, dict):
                guide["assertionRewards"] = {
                    group: key
                    for group, key in groups.items()
                    if group == description(group) and isinstance(key, str) and key == description(key)
                }
            return guide


def metric_guides(datasets):
    guides = {}
    for dataset in datasets:
        try:
            if dataset.name == description(dataset.name) and (guide := _guide(dataset)):
                guides[dataset.name] = guide
        except (OSError, ValueError, RecursionError, OverflowError):
            continue  # optional, including while a guide is being edited
    return guides
