import test from 'node:test';
import assert from 'node:assert/strict';
import { metricGroups, metricDefinitions, findDefinitions } from '../web/metrics.js';

test('named definitions take precedence over mentions and verifier shorthand', () => {
  const guide = {
    source: 'Review rubric',
    metrics: [
      { key: 'reward', title: 'Accuracy', description: 'Includes CHK1' },
      {
        key: 'check:CHK1',
        title: 'Checksums',
        short: 'Digest',
        description: 'File integrity',
        tiers: { Fail: 'Different hashes', Pass: 'Matching hashes' },
      },
    ],
  };
  const entries = metricDefinitions(guide, [
    { checks: { CHK1: 1 }, checkDescriptions: { CHK1: 'Matches reference' } },
  ]);
  const find = (term) => findDefinitions(entries, (text) => text.toLowerCase().includes(term));
  assert.equal(entries.size, 2);
  assert.deepEqual(
    find('chk1').map((m) => m.title),
    ['Checksums'],
  );
  assert.equal(find('digest')[0].description, 'File integrity');
  assert.equal(find('matching hashes')[0].source, 'Review rubric');
  assert.deepEqual(find('unknown'), []);
});

test('recorded descriptions cover only evaluated checks and retain distinct versions', () => {
  const row = { checks: { valid: 0 }, checkDescriptions: { valid: 'Matches header', absent: 'Ignored' } };
  const entries = metricDefinitions(undefined, [
    row,
    row,
    { ...row, checkDescriptions: { valid: 'Matches all columns' } },
  ]);
  assert.deepEqual([...entries.keys()], ['check:valid']);
  assert.equal(entries.get('check:valid').description, 'Matches header');
  assert.deepEqual(entries.get('check:valid').other, ['Matches all columns']);
  assert.equal(metricDefinitions(undefined, [{ checks: { ok: 1 } }]).size, 0);
});

test('reward rows precede linked checks in verifier order, gates and unmapped checks follow', () => {
  const row = {
    rewards: { format: 0.5, reward: 0.4, bonus: 1 },
    checks: { readable: 1, z: 0, a: 1, b: 0, c: 1, d: 1 },
    checkGroups: { readable: 'gate' },
    checkRewards: { z: ['reward'], a: ['reward'], b: ['format'], c: ['reward', 'format'] },
  };
  assert.deepEqual(metricGroups([row, row]), [
    { reward: 'reward', children: ['check:z', 'check:a', 'check:c'] },
    { reward: 'format', children: ['check:b', 'check:c'] },
    { reward: 'bonus', children: [] },
    { name: 'Gates', children: ['check:readable'] },
    { name: 'Other assertions', children: ['check:d'] },
  ]);
});
test('conflicting mappings, missing parents and older reports never imply membership', () => {
  const row = {
    rewards: { score: 1 },
    checks: { a: 1, b: 0 },
    checkRewards: { a: ['score'], b: ['absent'] },
  };
  assert.deepEqual(metricGroups([row, { rewards: { score: 0 }, checks: { a: 0 } }]), [
    { reward: 'score', children: [] },
    { name: 'Other assertions', children: ['check:a', 'check:b'] },
  ]);
  assert.deepEqual(metricGroups([{ rewards: {}, checks: { test: 0 } }]), [
    { name: 'Assertions', children: ['check:test'] },
  ]);
});

test('dataset mappings fill only absent links with a reward present in the same trial', () => {
  const row = {
    rewards: { overall: 0.5, format: 1 },
    checks: { one: 1, two: 0, three: 1, four: 0 },
    checkGroups: { one: 'quality', two: 'quality', three: 'quality', four: 'validation' },
    checkRewards: { two: [], three: ['format'] },
  };
  assert.deepEqual(metricGroups([row], { quality: 'overall', validation: 'missing' }), [
    { reward: 'overall', children: ['check:one'] },
    { reward: 'format', children: ['check:three'] },
    { name: 'Other assertions', children: ['check:two', 'check:four'] },
  ]);
  assert.deepEqual(metricGroups([row, { ...row, rewards: {} }], { quality: 'overall' })[0].children, []);
});
