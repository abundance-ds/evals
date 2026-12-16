import test from 'node:test';
import assert from 'node:assert/strict';
import {
  ci,
  firstExecutions,
  frontier,
  group,
  mean,
  paired,
  quantile,
  sd,
  selectTrials,
  summarize,
  taskKey,
  taskSummary,
  value,
} from '../web/analysis.js';

test('Added uses each system’s earliest original execution in this dataset, regardless of record order', () => {
  const base = { system: 'a', dataset: 'one' };
  const trials = [
    { ...base, executed: '2026-03-08T10:00:00Z' },
    { ...base, executed: '2026-03-08T11:00:00+02:00', regrade: true, started: '2026-04-04T00:00:00Z' },
    { ...base, dataset: 'two', executed: '2025-01-01T10:00:00Z' },
    { ...base, system: 'b', executed: '2026-02-25T00:00:00Z' },
    { ...base, system: 'c', regrade: true, executed: null, started: '2026-01-01T00:00:00Z' },
    { ...base, system: 'c', executed: 'unknown' },
  ];
  const first = firstExecutions(trials, 'one');
  assert.equal(first.get('a'), Date.parse('2026-03-08T09:00:00Z'));
  assert.equal(first.get('b'), Date.parse('2026-02-25T00:00:00Z'));
  assert.equal(first.has('c'), false);
  assert.deepEqual(firstExecutions(trials.reverse(), 'one'), first);
});

const trial = (task, score, overrides) => ({
  task,
  dataset: 'set',
  valid: true,
  rewards: { reward: score },
  ...overrides,
});

test('task summary weights systems equally and separates unscored from zero', () => {
  const rows = [
    trial('a', 1, { system: 'x', cost: 2 }),
    trial('a', 0.5, { system: 'x' }),
    trial('a', 0, { system: 'y', cost: 0 }),
    trial('a', 1, { system: 'z', valid: false, error: 'Invalid' }),
  ];
  const d = taskSummary(rows, 'reward');
  assert.deepEqual(d.points, [
    { id: 'y', score: 0 },
    { id: 'x', score: 0.75 },
  ]);
  assert.equal(d.average, 0.375);
  assert.equal(d.span, 0.75);
  assert.equal(d.cost, 1);
  assert.equal(d.errors, 1);
  assert.equal(taskSummary(rows.slice(0, 2), 'reward').span, null);
  assert.equal(taskSummary(rows, 'absent').average, null);
});

test('statistics discard nonnumbers, interpolate quantiles and use sample SD', () => {
  const values = [3, null, NaN, 1, 2, Infinity, '0', false];
  assert.equal(mean(values), 2);
  assert.equal(sd(values), 1);
  assert.equal(sd([3]), null);
  assert.equal(quantile(values, 0.75), 2.5);
  assert.equal(quantile(values, 0), 1);
  assert.equal(quantile(values, 1), 3);
  assert.equal(quantile(values, 2), null);
  assert.equal(values[0], 3);
  assert.equal(quantile([], 0.5), null);
  assert.equal(mean([null]), null);
});

test('valid errors contribute, invalid numerics and missing rewards do not', () => {
  const rows = [
    trial('a', 0, { error: 'AgentTimeoutError', checks: { format: 0 } }),
    trial('a', 1, { checks: { format: 1 } }),
    trial('b', 1, { valid: false, error: 'ApiError', checks: { format: 1 } }),
    trial('b', null),
    trial('c', '1'),
    trial('d', 1),
  ];
  assert.equal(value(rows[0], 'check:format'), 0);
  assert.equal(value(rows[2], 'check:format'), null);
  assert.equal(value(rows[1], 'unrelated'), null);
  assert.equal(summarize(rows, 'check:format').score, 0.5);
  const s = summarize(rows, 'reward');
  assert.deepEqual([s.n, s.scored, s.invalid, s.missing, s.errors], [6, 3, 1, 2, 2]);
  assert.deepEqual([s.tasks, s.scoredTasks], [4, 2]);
  assert.equal(s.score, 0.75);
  assert.equal(s.sd, sd([0.5, 1]));
  const t = summarize(rows, 'reward', 'trial');
  assert.equal(t.score, 2 / 3);
  assert.equal(t.sd, sd([0, 1, 1]));
});

test('spend, elapsed time and token accounting retain separate coverage', () => {
  const rows = [
    trial('a', 0, { cost: 0, seconds: 0, input: 20, output: 5, cache: 15 }),
    trial('b', null, { cost: 2, seconds: 100, input: 10, output: null, valid: false }),
    trial('b', 1, { cost: null, seconds: null, input: null, output: 20 }),
  ];
  const s = summarize(rows, 'reward');
  assert.deepEqual([s.cost, s.total, s.priced, s.seconds, s.p95, s.timed], [1, 2, 2, 50, 95, 2]);
  assert.deepEqual([s.tokens, s.tokenized, s.input, s.output, s.cache], [25, 1, 15, 12.5, 15]);
  const empty = summarize([], 'reward');
  for (const field of ['score', 'sd', 'total', 'cost', 'tokens', 'p95', 'seconds']) {
    assert.equal(empty[field], null);
  }
});

test('task bootstrap is deterministic, resamples whole clusters and preserves trial weights', () => {
  const zeroes = Array.from({ length: 9 }, () => trial('a', 0));
  const rows = [...zeroes, trial('b', 1), trial('c', 1), trial('d', 1)];
  assert.equal(ci(zeroes, 'reward'), null);
  const interval = ci(rows, 'reward');
  assert.deepEqual(interval, [0.25, 1]);
  assert.deepEqual(ci(rows.toReversed(), 'reward'), interval);
  assert.deepEqual(ci(rows, 'reward', 'trial'), [1 / 28, 1]);
});

test('pairing uses common scored tasks and bootstraps their differences', () => {
  const a = [trial('x', 1), trial('x', 0), trial('y', 0), trial('z', 0.3), trial('extra', 1)];
  const b = [trial('x', 0), trial('y', 1), trial('z', 0.1 + 0.2), trial('extra', null)];
  const p = paired(a, b, 'reward');
  assert.deepEqual([p.wins, p.ties, p.losses, p.delta], [1, 1, 1, -0.5 / 3]);
  assert.deepEqual(
    p.tasks.map((t) => [t.task, t.delta]),
    [
      ['x', 0.5],
      ['y', -1],
      ['z', 0],
    ],
  );
  assert.deepEqual(p.ci, [-1, 0.5]);
  assert.deepEqual(paired(a, a, 'reward').ci, [0, 0]);
  const other = trial('x', 1, { dataset: 'different' });
  assert.equal(paired(a, [other], 'reward').delta, null);
  assert.equal(paired(a, [b[0]], 'reward').ci, null);
  assert.equal(group([...a, other], taskKey).size, 5);
});

test('frontier keeps tied optima and removes same-cost and same-score dominated points', () => {
  const points = [
    [3, 2],
    [1, 0],
    [1, 1],
    [1, 1],
    [2, 1],
    [null, 3],
    [0, null],
    [0, -1],
  ];
  assert.deepEqual(
    frontier(
      points,
      (p) => p[0],
      (p) => p[1],
    ),
    [
      [0, -1],
      [1, 1],
      [1, 1],
      [3, 2],
    ],
  );
});

const jobs = ['first', 'second', 'third'].map((id, i) => ({ id, started: '2026-01-0' + (i + 1) }));
const rows = [
  trial('a', 0, { id: '1', job: 'first', digest: 'old' }),
  trial('a', 1, { id: '2', job: 'second', digest: 'new' }),
  trial('a', 1, { id: '3', job: 'third', digest: 'new', origin: '1', source: '1' }),
  trial('b', 1, { id: '4', job: 'first', digest: 'same' }),
  trial('b', 0, { id: '5', job: 'second', digest: 'same', origin: '4', source: '4' }),
  trial('a', 1, { id: '6', job: 'first', dataset: 'other', digest: 'old' }),
];

test('latest digest is chosen per dataset/task after filtering selected jobs', () => {
  const result = selectTrials(rows, jobs);
  assert.deepEqual(result, { rows: [rows[1], rows[2], rows[4], rows[5]], excluded: 1, duplicates: 1 });
  const first = selectTrials(rows, jobs, { dataset: 'set', jobIds: ['first'] });
  assert.deepEqual(first, { rows: [rows[0], rows[3]], excluded: 0, duplicates: 0 });
});

test('all preserves independent executions and takes latest grade regardless of row order', () => {
  const result = selectTrials(rows.toReversed(), jobs, { versions: 'all', jobIds: [] });
  assert.deepEqual(result.rows.map((r) => r.id).sort(), ['2', '3', '5', '6']);
  assert.deepEqual([result.excluded, result.duplicates], [0, 2]);
  const original = selectTrials(rows, jobs, { versions: 'original' });
  assert.deepEqual(
    original.rows.map((r) => r.id),
    ['1', '2', '4', '6'],
  );
  assert.deepEqual([original.excluded, original.duplicates], [2, 0]);
});
