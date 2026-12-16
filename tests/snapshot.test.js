import test from 'node:test';
import assert from 'node:assert/strict';
import { snapshot, embed } from '../web/snapshot.js';
import { selectTrials } from '../web/analysis.js';

test('interactive report keeps only selected results and grade links', () => {
  const results = [
    {
      id: 't',
      job: 'j',
      system: 's',
      dataset: 'sample',
      checkDescriptions: { ok: 'private' },
      source: 'outside',
      origin: 'outside',
      task: 'task',
      transcript: 'private',
      valid: true,
      rewards: { reward: 0.5 },
    },
  ];
  const systems = [
    {
      id: 's',
      label: '</script><script>1',
      skills: [{ name: 'a', source: 'private' }],
      settings: { config: 'private' },
    },
    { id: 'x', label: 'private' },
  ];
  const jobs = [
    { id: 'j', sources: ['outside'], metrics: { notes: 'private' } },
    { id: 'outside', name: 'private' },
  ];
  const report = snapshot(
    results,
    systems,
    jobs,
    { versions: 'all', q: 'private' },
    {
      sample: {
        source: 'Rubric',
        assertionRewards: { quality: 'reward' },
        metrics: [{ key: 'reward', description: 'Agreement', internal: 'private' }],
      },
      another: { source: 'private', metrics: [] },
    },
  );
  assert.deepEqual(Object.keys(report.results.metricGuides), ['sample']);
  assert.equal(report.results.metricGuides.sample.metrics[0].description, 'Agreement');
  assert.deepEqual(report.results.metricGuides.sample.assertionRewards, { quality: 'reward' });
  const json = embed(report);
  assert.ok(!json.includes('private'));
  assert.ok(!json.includes('<'));
  assert.equal(JSON.parse(json).labels.s, systems[0].label);
  assert.equal(report.results.trials[0].source, null);
  assert.deepEqual(report.results.jobs[0].sources, []);
  assert.equal(report.results.systems.length, 1);
  assert.equal(report.results.jobs.length, 1);
  assert.equal(selectTrials(report.results.trials, report.results.jobs, report.view).rows.length, 1);
});
