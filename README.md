# Evals

A local, read-only dashboard for [Harbor](https://github.com/harbor-framework/harbor) by Abundance Decision Systems. Compare systems across jobs, explore the trade-off between score and cost per trial, and trace a result back to its verifier checks and trajectory.

## Run locally

Use Python 3.11+ on macOS or Linux with npm and Node 20.19+ or 22.12+. From the repository root, point the launcher at a directory of Harbor jobs or a single job.

```sh
./harbor-dash /path/to/jobs
```

Open [127.0.0.1:8777](http://127.0.0.1:8777/). The first launch installs the frontend dependencies and builds the UI. Subsequent launches reuse that build. Press Control-C to stop the server. Use `--port 0` for another available port.

The dashboard reads saved files directly. Viewing results requires no running agent, container engine or Harbor installation.

To include task instructions and selected `task.toml` fields under **Tasks → Definitions**, add `--tasks` for each dataset directory or individual task. These files reflect the current task definitions and can differ from historical runs.

```sh
./harbor-dash /path/to/jobs --tasks /path/to/datasets/records
```

### Supported results

The dashboard reads local Harbor job directories. The test suite checks the on-disk format produced by Harbor 0.28.0. It accepts a single job or a parent directory containing jobs.

```text
jobs/
  run-01/
    result.json
    convert__attempt/
      result.json
      agent/trajectory.json          (optional)
      verifier/reward-details.json   (optional)
      artifacts/                     (optional)
```

The dashboard reads each trial’s numeric scores from `verifier_result.rewards`. It can display systems, costs, durations and scores without a custom verifier, task files or metric guide. For multi-step trials, it uses the recorded trial-level scores and sums per-step usage when the aggregate is absent. It groups tasks with no dataset source under `adhoc`.

The dashboard needs the individual trial directories. It cannot reconstruct trials from a summary alone. Download remote jobs locally first. Custom verifier JSON and per-step checks remain available as file previews. The Metrics table recognizes pass/fail entries in the trial-level `verifier/reward-details.json` array named `assertions`. Other criterion formats may only show the numeric rewards.

## Try the demo

Generate two synthetic datasets with repeated attempts, regrades and an unfinished job. The included [metric guide](examples/records.metrics.toml) adds **Metrics → Definitions** to the records dataset.

```sh
demo="$(mktemp -d)"
python3 tests/sample_jobs.py "$demo/jobs"
mkdir "$demo/records"
cp examples/records.metrics.toml "$demo/"
./harbor-dash "$demo/jobs" --tasks "$demo/records"
```

## Compare a new system with previous jobs

1. Save its job under the same jobs directory. Select the dataset at the top. New saved results appear automatically while the page is visible. **View** controls the 15-second refresh and appearance.
2. **Systems** groups matching configurations across jobs. For an explicit subset, select the jobs in **Jobs** and choose **Compare systems**. The count above the table shows how many jobs contribute after filtering.
3. Check two systems and choose **Compare two**. **Compare** aligns the two sets of trials by task. Select **Inspect** to pick two attempts on the same task and read them side by side. The metric table below compares other rewards and available assertions on their respective shared tasks.
4. To keep a comparison, bookmark the URL. It contains the filters, sort and selected IDs. Live links reflect later results. For a fixed copy, use **Systems → Export → Save interactive HTML**.

A later job can introduce new task versions. **Latest versions** uses the newest recorded digest for each dataset and task among the selected jobs, based on job start time. If an earlier system disappears, check the selected versions. **All versions** pools revisions of the same named task and flags mixed versions. **Original runs** excludes regrades. Missing digests cannot establish equivalence.

Source trial IDs link regrades back to their original execution. After version selection the newest retained grade per linked execution counts once. **Jobs** preserves history, including original and regrade rows. Regrade costs can be carried over from original runs. Adding those rows together can count the same spending twice. The server only resolves sources found inside the supplied directory.

## Read the results

| View | What to look for |
| --- | --- |
| Systems | Sort by Added, score, time or mean cost per trial. Added is the first recorded execution of that configuration across all jobs in the dataset, shown in local time. Click the date to see its job history. Switch to Resources or Variation. The Pareto chart uses cost, time or tokens. Circles are on the frontier and diamonds are dominated. Click a name to inspect its configuration or set a local label. |
| Compare | The signed difference is A minus B. Each shared scored task has equal weight. Wins follow the optimization direction. The metric breakdown shows which value is higher. Assertion gaps use percentage points. |
| Tasks | Scores and Attempts link to underlying trials. Summary orders tasks by the range of system means. Each system has one vote in the mean, even when it ran more trials. |
| Metrics | Each reward sits above its contributing assertions. Gates and unassigned assertions follow. A dotted underline marks partial coverage. Hover for counts, select a metric name to rank systems by it, or select a pass rate below 100% to see failed trials. |
| Trials | Search task names, models, jobs, trial IDs, exceptions and failed assertions. Select an attempt to read verifier details, artifacts, settings, logs or the trajectory. Select two attempts to compare. Switching the evidence tab on either side updates both trials. Each side keeps its own file selection, search and scrolling. |
| Jobs | Inspect dates, completion, original or regraded status, cost per trial and recorded totals across datasets. Select a name to see system breakdowns and numeric metrics stored by Harbor. |

In Trials, use `/` to search, `j` and `k` to move through rows and Enter to open one. The left and right arrows move between trials in the single-trial viewer. The breadcrumb, Escape or browser Back returns to the originating list, matrix or comparison. Trial links can also open in a separate tab.

**Trials → Trajectory** shows the recorded ATIF steps in order, pairing each tool call with its results. Long arguments and outputs start with a short preview. Expand one inline or use **Expand all**. Search keeps matching steps and opens matching outputs. **Jump to…** scrolls within the transcript. Times are local. Bookmark the page to reopen the same trial and evidence tab. When a trial has several trajectory files, choose one from the file list.

The viewer reads trajectories up to 16 MiB and marks previews shortened by the 2,000-step, 100-calls-or-results-per-step or 3-million-character limits. It shows recorded messages, tool calls, observations and usage. Private metadata and internal reasoning fields stay out of the preview.

The header uses the dataset name from the trial records. When multiple datasets are present the name is a selector. The Metrics table reads explicit assertion links from verifier details or matches the group to an existing reward key. Checks with missing or inconsistent links appear below the rewards. Pass rates include only trials with a recorded pass or fail, so rewards that penalize missing submissions can be lower than the visible pass rates.

### Metric definitions

Open **Metrics → Definitions** to search the current dataset’s rubric. In the demo, select **Round trip** beside **round-trip** to read the criteria. Select the assertion key itself to rank systems by their pass rate.

When designing a metric, give it a plain-language definition, evidence requirements and scoring rule. Harbor’s optional `[task].description` in `task.toml` describes the individual task. For a shared metric, the dashboard reads an optional guide beside each dataset directory passed to `--tasks`. For `--tasks datasets/records`, put the guide at `datasets/records.metrics.toml`. The folder name must match the dataset in the results. This file is a dashboard convention. It stays outside Harbor tasks and applies across job versions. Record the rubric version in `source`.

Use the exact reward key or prefix an assertion name with `check:`. The required fields appear in this example.

```toml
source = "Example rubric v1"

[[metrics]]
key = "check:header"
title = "Column order"
section = "Submission format"
description = "The CSV must start with the ID column followed by the score column."
```

Add `short` to show a clickable name in Scores. Optional fields include `criteria` (a list of checks), `tiers` (a table of rating names and explanations), `scoring` and `note`. For assertions without guide entries, Definitions shows any distinct `about` or `description` text saved in the selected trials’ `verifier/reward-details.json`. Trial-specific evidence remains in Trials. The tab appears when at least one description is available.

If an assertion group has a different name from the reward it contributes to, add a mapping at the top of the guide, before the first `[[metrics]]` block. For example, `assertion_rewards = { checks = "accuracy" }` places assertions marked `group = "checks"` under `accuracy` when the trial records that score. Explicit verifier links such as `reward_key` and exact group matches take precedence. This only changes table grouping.

### Measurement rules

- A system combines the recorded agent, model, version, reasoning effort, skill names and digests, and a subset of settings such as sampling controls, agent timeouts and instruction digests. Matching configurations pool their trials. Unknown settings or differences outside those recorded fields can remain indistinguishable. Filter by job to isolate a run.
- The default score is the mean of per-task means for valid scores. **Trial mean** gives every valid trial equal weight. Missing and invalid values are excluded. Explicit Harbor reward validity takes precedence, so a recorded error can have a valid score. Dashboard means can differ from custom Harbor job metrics.
- By default each system uses its available tasks. **Shared scored tasks** restricts the selection to tasks with scores for every selected system. The paired comparison always uses tasks scored by both sides. More trials on a task do not create more paired tasks.
- Cost, time and token summaries average known observations, including failed attempts. Missing cost is unknown. Timing uses agent execution, where available. Tokens combine recorded input and output and avoid adding cached input again. Billing may differ from the amounts Harbor records.
- The frontier minimizes the horizontal resource and follows the selected direction for the score. It excludes systems missing either coordinate. Log scaling requires positive values. Distribution bars use a shared score range with row-specific heights.
- Variation includes trial percentiles, sample standard deviation, pooled within-task standard deviation and deterministic 95% percentile bootstrap intervals. The bootstrap resamples tasks 2,000 times and retains their repeats. Pair intervals resample paired task differences. With only five tasks, treat these intervals as exploratory.

## Data boundary

The server binds to loopback. Use it with trusted local result directories on a trusted machine. The browser requests trial files only when inspected. The server limits previews, avoids symlinks, filters common credential patterns and selects specific configuration fields. Arbitrary task text, logs and outputs can still contain sensitive information.

CSV and Markdown export the active table across pages. Print uses the browser's current view. An interactive HTML snapshot contains the currently filtered trial summaries, identifiers, labels, job names, scores, checks, usage, timestamps and system metadata. It embeds its UI, fonts and the selected dataset’s guide for offline use. It omits raw configurations, prompts, trajectories, logs, artifacts and trial-supplied descriptions. Review exports before sharing them.

## Build and test

From this directory, rebuild after UI changes. Build before packaging so the wheel includes the generated frontend. The installed wheel needs only Python on a supported platform.

```sh
npm ci --no-fund --no-audit
npm run build
npm test
python3 -m unittest discover -s tests
uv build --wheel --out-dir dist .
```

Install the wheel in a separate environment, then launch it against a local jobs folder.

```sh
python3 -m venv /tmp/harbor-dash-env
/tmp/harbor-dash-env/bin/python -m pip install dist/harbor_dash-*.whl
/tmp/harbor-dash-env/bin/harbor-dash /path/to/jobs
```

With Harbor 0.28.0 installed, the Python suite also generates and reads native single-step and multi-step results without calling an agent. Otherwise it skips that compatibility test.

The optional browser tests use Chrome and `puppeteer-core`. Set `CHROME_BIN` if needed. The runner creates temporary synthetic jobs, tests the live UI and an offline report, then stops the server and deletes its fixtures.

```sh
npm install --no-save --package-lock=false puppeteer-core
python3 tests/browser.py
```
