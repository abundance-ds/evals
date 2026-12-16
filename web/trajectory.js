// ATIF records tool arguments separately from observations. Match by ID so
// parallel calls still read in order when their results arrive out of order.
function toolArguments(raw) {
  let args;
  try {
    args = JSON.parse(raw);
  } catch {
    return { subject: '', body: raw };
  }
  if (args && typeof args === 'object' && !Array.isArray(args)) {
    const field = ['command', 'path', 'file_path', 'url'].find((k) => typeof args[k] === 'string' && args[k]);
    if (field) {
      const { [field]: subject, ...rest } = args;
      const options = [];
      for (const [k, v] of Object.entries(rest)) {
        if (v === null && ['timeout', 'offset', 'limit'].includes(k)) {
          delete rest[k];
          continue;
        }
        if (typeof v === 'number' || typeof v === 'boolean') {
          options.push(k + ' ' + v);
          delete rest[k];
        }
      }
      const keys = Object.keys(rest);
      const body =
        keys.length === 1 && typeof rest.content === 'string'
          ? rest.content
          : keys.length
            ? JSON.stringify(rest, null, 2)
            : '';
      return { subject, options: options.join(' · '), body };
    }
  }
  return { subject: '', body: JSON.stringify(args, null, 2) };
}

function block(text, kind) {
  const lines = text.split('\n').length;
  const long = lines > 6 || text.length > 520;
  return {
    kind,
    text,
    long,
    size:
      lines > 1
        ? lines.toLocaleString('en-US') + ' lines'
        : text.length.toLocaleString('en-US') + ' characters',
  };
}

export function prepareStep(step, index) {
  const calls = step.calls.map((call) => {
    const { subject, options, body } = toolArguments(call.args);
    const blocks = [];
    // Long shell commands should be expandable in the same way as file writes.
    const multiline = subject.includes('\n') || subject.length > 280;
    if (multiline) blocks.push(block(subject, 'arguments'));
    if (body) blocks.push(block(body, 'arguments'));
    return { id: call.id, name: call.name || 'Tool', subject: multiline ? '' : subject, options, blocks };
  });
  const targets = new Map(calls.filter((c) => c.id).map((c) => [c.id, c]));
  for (const result of step.results) {
    let target = targets.get(result.id);
    if (!target) {
      target = { id: result.id, name: 'Result', blocks: [] };
      calls.push(target);
    }
    target.blocks.push(block(result.text || 'Empty output', 'result'));
  }
  const timestamp = new Date(step.time);
  const clock = Number.isFinite(timestamp.getTime()) ? timestamp.toLocaleTimeString('en-GB') : step.time;
  const summary = calls.length ? [calls[0].name, calls[0].subject].filter(Boolean).join(' ') : step.message;
  const jumpLabel = [step.id, step.source, summary?.slice(0, 75)].filter(Boolean).join(' · ');
  return { ...step, index, clock, calls, jumpLabel };
}

export function matchesStep(step, query) {
  const contains = (value) => value?.toLowerCase().includes(query);
  return (
    !query ||
    [step.id, step.source, step.time, step.clock, step.message].some(contains) ||
    step.calls.some(
      (call) =>
        [call.name, call.subject, call.options, call.id].some(contains) ||
        call.blocks.some((b) => contains(b.text)),
    )
  );
}
