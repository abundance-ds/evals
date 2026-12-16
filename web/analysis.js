// Inputs are normalized Harbor trial records. Unknown quantities stay null,
// including spend when none of the selected trials has a recorded price.
const finite = Number.isFinite;
const sum = (values) => values.reduce((total, x) => total + x, 0);
const average = (values) => (values.length ? sum(values) / values.length : null);

export function mean(values) {
  return average(values.filter(finite));
}

function percentile(sorted, p) {
  if (!sorted.length || !finite(p) || p < 0 || p > 1) return null;
  const i = (sorted.length - 1) * p;
  const lo = Math.floor(i);
  return sorted[lo] + (sorted[Math.ceil(i)] - sorted[lo]) * (i - lo);
}

export function quantile(values, p) {
  return percentile(
    values.filter(finite).sort((a, b) => a - b),
    p,
  );
}

// Sample standard deviation, undefined for a single observation.
export function sd(values) {
  const xs = values.filter(finite);
  if (xs.length < 2) return null;
  const center = average(xs);
  return Math.sqrt(sum(xs.map((x) => (x - center) ** 2)) / (xs.length - 1));
}

export function group(rows, keyFn) {
  const groups = new Map();
  for (const row of rows) {
    const key = keyFn(row);
    if (!groups.has(key)) groups.set(key, []);
    groups.get(key).push(row);
  }
  return groups;
}

// Version selection happens before analysis. In "all" mode this deliberately
// pools different digests, but never names from different datasets.
export const taskKey = (row) => JSON.stringify([row.dataset, row.task]);

// Use the full dataset history before filtering jobs, versions or tasks.
// Linked regrades inherit the original execution time from the index.
export function firstExecutions(trials, dataset) {
  const first = new Map();
  for (const t of trials) {
    if (t.dataset !== dataset || !t.executed) continue;
    const time = Date.parse(t.executed);
    if (time < (first.get(t.system) ?? Infinity)) first.set(t.system, time);
  }
  return first;
}

export function selectTrials(trials, jobs, { dataset, jobIds = [], versions = 'latest' } = {}) {
  const selected = new Set(jobIds);
  const candidates = trials.filter(
    (row) => (dataset == null || row.dataset === dataset) && (!selected.size || selected.has(row.job)),
  );
  const dates = new Map(jobs.map((job) => [job.id, Date.parse(job.started)]));
  function date(row) {
    const started = dates.get(row.job);
    return finite(started) ? started : Date.parse(row.started) || 0;
  }
  function newer(a, b) {
    if (!b) return true;
    if (date(a) !== date(b)) return date(a) > date(b);
    if (!!a.source !== !!b.source) return !!a.source;
    return a.job > b.job || (a.job === b.job && a.id > b.id);
  }

  const latest = new Map();
  if (versions === 'latest') {
    for (const row of candidates) {
      const key = taskKey(row);
      if (newer(row, latest.get(key))) latest.set(key, row);
    }
  }

  const attempts = new Map();
  let excluded = 0;
  for (const row of candidates) {
    if (
      (versions === 'original' && (row.regrade || row.source)) ||
      (versions === 'latest' && latest.get(taskKey(row)).digest !== row.digest)
    ) {
      excluded++;
      continue;
    }
    const origin = row.origin ?? row.id;
    if (newer(row, attempts.get(origin))) attempts.set(origin, row);
  }
  const rows = [...attempts.values()];
  return { rows, excluded, duplicates: candidates.length - excluded - rows.length };
}

function raw(row, key) {
  return key?.startsWith('check:') ? row.checks?.[key.slice(6)] : row.rewards?.[key];
}

export function value(row, key) {
  const x = raw(row, key);
  return row.valid && finite(x) ? x : null;
}

// Collapse repeats into one cluster per scored task. Keep the sum and size
// for trial-weighted estimates, where repeats have unequal counts.
function clusters(rows, key) {
  const result = new Map();
  for (const [id, trials] of group(rows, taskKey)) {
    const xs = trials.map((row) => value(row, key)).filter(finite);
    if (!xs.length) continue;
    const { task, dataset } = trials[0];
    result.set(id, { task, dataset, sum: sum(xs), n: xs.length, score: average(xs) });
  }
  return result;
}

export function summarize(rows, key, weight = 'task') {
  const scores = rows.map((row) => value(row, key)).filter(finite);
  const tasks = [...clusters(rows, key).values()].map((t) => t.score);
  const invalid = rows.filter((row) => !row.valid && finite(raw(row, key))).length;
  const costs = rows.map((row) => row.cost).filter(finite);
  const times = rows.map((row) => row.seconds).filter(finite);
  // Harbor input already includes cache. Require both components per trial.
  const tokens = rows
    .filter((row) => finite(row.input) && finite(row.output))
    .map((row) => row.input + row.output);
  const taskScore = average(tasks),
    trialScore = average(scores);
  const taskSd = sd(tasks),
    trialSd = sd(scores);
  return {
    n: rows.length,
    scored: scores.length,
    invalid,
    missing: rows.length - scores.length - invalid,
    tasks: new Set(rows.map(taskKey)).size,
    scoredTasks: tasks.length,
    errors: rows.filter((row) => row.error).length,
    taskScore,
    trialScore,
    taskSd,
    trialSd,
    score: weight === 'trial' ? trialScore : taskScore,
    sd: weight === 'trial' ? trialSd : taskSd,
    cost: average(costs),
    priced: costs.length,
    total: costs.length ? sum(costs) : null,
    seconds: average(times),
    timed: times.length,
    p95: quantile(times, 0.95),
    tokens: average(tokens),
    tokenized: tokens.length,
    input: mean(rows.map((row) => row.input)),
    output: mean(rows.map((row) => row.output)),
    cache: mean(rows.map((row) => row.cache)),
  };
}

// Deterministic 95% percentile bootstrap over independent tasks. In trial
// mode each sampled cluster contributes all its repeats to the ratio.
function bootstrap(groups, weight) {
  if (groups.size < 2) return null;
  const items = [...groups.keys()].sort().map((id) => groups.get(id));
  const trial = weight === 'trial';
  let seed = 0x5eed;
  const estimates = [];
  for (let b = 0; b < 2000; b++) {
    let numerator = 0,
      denominator = 0;
    for (let i = 0; i < items.length; i++) {
      seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0;
      const draw = items[Math.floor((seed / 2 ** 32) * items.length)];
      numerator += trial ? draw.sum : draw.score;
      denominator += trial ? draw.n : 1;
    }
    estimates.push(numerator / denominator);
  }
  estimates.sort((a, b) => a - b);
  return [percentile(estimates, 0.025), percentile(estimates, 0.975)];
}

export function ci(rows, key, weight = 'task') {
  return bootstrap(clusters(rows, key), weight);
}

// Pair task means, since the ordering of repeated attempts has no meaning.
export function paired(aRows, bRows, key, withInterval = true) {
  const left = clusters(aRows, key),
    right = clusters(bRows, key);
  const tasks = [],
    differences = new Map();
  let wins = 0,
    losses = 0;
  for (const [id, { task, dataset, score: a }] of left) {
    if (!right.has(id)) continue;
    const b = right.get(id).score;
    const tolerance = 8 * Number.EPSILON * Math.max(1, Math.abs(a), Math.abs(b));
    const delta = Math.abs(a - b) <= tolerance ? 0 : a - b;
    if (delta > 0) wins++;
    if (delta < 0) losses++;
    tasks.push({ task, dataset, a, b, delta });
    differences.set(id, { score: delta });
  }
  return {
    wins,
    losses,
    ties: tasks.length - wins - losses,
    tasks,
    delta: average(tasks.map((t) => t.delta)),
    ci: withInterval ? bootstrap(differences, 'task') : null,
  };
}

// Each system contributes one estimate, independent of how often it was run.
export function taskSummary(rows, key) {
  const points = [];
  for (const [id, trials] of group(rows, (t) => t.system)) {
    const score = mean(trials.map((t) => value(t, key)));
    if (score != null) points.push({ id, score });
  }
  points.sort((a, b) => a.score - b.score);
  const low = points[0]?.score ?? null,
    high = points.at(-1)?.score ?? null;
  const priced = rows.map((t) => t.cost).filter(finite);
  return {
    points,
    low,
    high,
    span: points.length > 1 ? high - low : null,
    average: mean(points.map((p) => p.score)),
    coverage: points.length,
    n: rows.length,
    errors: rows.filter((t) => t.error).length,
    cost: mean(priced),
    priced: priced.length,
    seconds: mean(rows.map((t) => t.seconds)),
  };
}

// Minimize x and maximize y. Keep all systems tied at a frontier point.
export function frontier(items, xGetter, yGetter) {
  const points = items
    .map((item) => ({ item, x: xGetter(item), y: yGetter(item) }))
    .filter((p) => finite(p.x) && finite(p.y))
    .sort((a, b) => a.x - b.x || b.y - a.y);
  const result = [];
  let best;
  for (const p of points) {
    if (!best || p.y > best.y || (p.x === best.x && p.y === best.y)) {
      result.push(p.item);
      best = p;
    }
  }
  return result;
}
