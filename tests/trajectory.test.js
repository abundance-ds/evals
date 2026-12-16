import test from 'node:test';
import assert from 'node:assert/strict';
import { prepareStep, matchesStep } from '../web/trajectory.js';

const step = {
  source: 'agent',
  time: '2026-03-01T14:41:12Z',
  id: '4',
  message: 'Checking files',
  calls: [
    { name: 'read', id: 'file', args: '{"path":"README.md","limit":25,"offset":null}' },
    { name: 'bash', id: 'cmd', args: '{"command":"echo 1\\necho 2","timeout":null}' },
  ],
  results: [
    { id: 'cmd', text: '1\n2' },
    { id: 'file', text: 'Title' },
    { id: 'file', text: 'Body' },
    { id: '', text: 'No linked call' },
  ],
};

test('parallel tools keep call order, multiple matches and standalone observations', () => {
  const prepared = prepareStep(step, 3);
  assert.equal(prepared.index, 3);
  const [file, cmd, orphan] = prepared.calls;
  assert.equal(file.subject, 'README.md');
  assert.equal(file.options, 'limit 25');
  assert.deepEqual(
    file.blocks.map((b) => b.text),
    ['Title', 'Body'],
  );
  assert.deepEqual(
    cmd.blocks.map((b) => b.text),
    ['echo 1\necho 2', '1\n2'],
  );
  assert.equal(orphan.blocks[0].text, 'No linked call');
  assert.equal(orphan.name, 'Result');
  for (const term of ['agent', '4', 'checking', 'readme', 'echo 2', 'title', 'no linked call'])
    assert(matchesStep(prepared, term));
  assert(!matchesStep(prepared, 'missing'));
});
test('folding retains searchable text, generic arguments and unparseable input', () => {
  const large = 'line\n'.repeat(10000) + 'end marker';
  const prepared = prepareStep(
    {
      ...step,
      calls: [
        { name: 'write', id: 'w', args: JSON.stringify({ path: 'out.md', content: large }) },
        { name: 'tool', id: 'x', args: '{"foo":"<tag>"}' },
        { name: 'tool', id: 'y', args: 'raw' },
      ],
      results: [],
    },
    0,
  );
  assert(prepared.calls[0].blocks[0].long);
  assert.equal(prepared.calls[0].blocks[0].text, large);
  assert(matchesStep(prepared, 'end marker'));
  assert.equal(JSON.parse(prepared.calls[1].blocks[0].text).foo, '<tag>');
  assert.equal(prepared.calls[2].blocks[0].text, 'raw');
});
