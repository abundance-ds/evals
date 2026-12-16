<script setup>
import { computed } from 'vue';
import { metricGroups, metricDefinitions, findDefinitions } from './metrics.js';
import MetricGuide from './MetricGuide.vue';
import {
  s,
  go,
  rows,
  raw,
  systems,
  metric,
  taskNames,
  defs,
  dataset,
  sorted,
  title,
  label,
  bounds,
  direction,
  openTrials,
  num,
  fmt,
  usd,
  secs,
  scoreFmt,
  tint,
  range,
  hash,
  uniq,
  showTrial,
  shortLabel,
  sysMap,
} from './store.js';
import { summarize, value, group, taskSummary } from './analysis.js';

const isTask = computed(() => s.page === 'Tasks');
const definitions = computed(() =>
  defs.value.filter(
    (d) =>
      d.dataset === dataset.value ||
      (!defs.value.some((v) => v.dataset === dataset.value) &&
        uniq(defs.value.map((v) => v.dataset)).length === 1 &&
        taskNames.value.includes(d.task)),
  ),
);
const defMap = computed(() => new Map(definitions.value.map((d) => [d.task, d])));
const byTask = computed(() => group(rows.value, (t) => t.task));
const guide = computed(() => raw.value.metricGuides?.[dataset.value]);
const entries = computed(() => (isTask.value ? new Map() : metricDefinitions(guide.value, rows.value)));
const matches = computed(() => findDefinitions(entries.value, search));
const tabs = computed(() =>
  isTask.value
    ? {
        scores: 'Scores',
        summary: 'Summary',
        trials: 'Attempts',
        ...(definitions.value.length ? { definitions: 'Definitions' } : {}),
      }
    : entries.value.size
      ? { metrics: 'Scores', guide: 'Definitions' }
      : {},
);
const mode = computed(() =>
  isTask.value
    ? Object.hasOwn(tabs.value, s.taskView)
      ? s.taskView
      : 'scores'
    : entries.value.size && s.metricView === 'definitions'
      ? 'guide'
      : 'metrics',
);
const search = (q) => {
  const normalize = (text) => text.replaceAll('_', ' ').trim().toLowerCase();
  return !s.q || normalize(q).includes(normalize(s.q));
};
function displayCheck(name) {
  if (!name.includes('_')) return name;
  const text = name
    .replaceAll('_', ' ')
    .replace(/\b(csv|json|xml|[a-z]{2}\d+)\b/gi, (word) => word.toUpperCase());
  return text.charAt(0).toUpperCase() + text.slice(1);
}
function matchesMetric(key) {
  const entry = entries.value.get(key);
  return search(label(key)) || (entry && (search(entry.title) || search(entry.short || '')));
}
function x(score) {
  const [lo, hi] = bounds.value;
  return ((score - lo) / (hi - lo || 1)) * 100 + '%';
}
const summaries = computed(() => {
  const recs = taskNames.value.filter(search).map((name) => {
    const stats = taskSummary(byTask.value.get(name), metric.value);
    // Stack ties. A shared tooltip lists every configuration at that score.
    const marks = [...group(stats.points, (p) => p.score).entries()].map(([score, peers]) => {
      const models = peers.map((p) => sysMap.value.get(p.id));
      return { score, models, tip: scoreFmt(score) + ' · ' + models.map((m) => m.label).join(', ') };
    });
    return { name, ...stats, marks };
  });
  if (!s.order) recs.sort((a, b) => (b.span ?? -1) - (a.span ?? -1));
  return sorted(recs);
});
const measures = computed(() => ({
  score: title(metric.value),
  sd: 'Trial SD',
  n: 'Trials',
  errors: 'Errors',
  cost: 'Cost / trial',
  seconds: 'Time / trial',
  tokens: 'Tokens / trial',
}));
const stat = computed(() =>
  mode.value === 'scores' && Object.hasOwn(measures.value, s.measure) ? s.measure : 'score',
);
function cell(trials, key) {
  const summary = summarize(trials || [], key, isTask.value ? 'trial' : s.weight);
  return { ...summary, trials: trials || [], v: trials?.length ? summary[stat.value] : null };
}
const columns = computed(() =>
  systems.value.map((m) => {
    const txt = shortLabel(m);
    return { id: m.id, label: m.label, txt, color: m.color };
  }),
);
function measure(k) {
  const key = isTask.value ? metric.value : k;
  const vals = systems.value.map((m) => cell(isTask.value ? m.taskMap.get(k) : m.trials, key));
  const limits = isTask.value ? null : range(vals.map((r) => r.v));
  return { name: isTask.value ? k : label(k), key: k, vals, limits };
}
function ordered(list) {
  return sorted(list, (r, k) =>
    k === 'name' ? r.name : r.vals[columns.value.findIndex((c) => c.id === k)]?.v,
  );
}
const groups = computed(() => {
  if (isTask.value) return [{ id: 'tasks', items: ordered(taskNames.value.filter(search).map(measure)) }];
  const blocks = [];
  for (const block of metricGroups(rows.value, guide.value?.assertionRewards)) {
    const match = block.reward ? matchesMetric(block.reward) : search(block.name);
    const children = block.children.filter((k) => match || matchesMetric(k));
    if (!match && !children.length) continue;
    const items = ordered(children.map(measure));
    if (block.reward) items.unshift({ ...measure(block.reward), isReward: true });
    blocks.push({ ...block, id: block.reward ? 'reward:' + block.reward : block.name, items });
  }
  return blocks;
});
const data = computed(() => groups.value.flatMap((g) => g.items));
const limits = computed(() =>
  stat.value === 'score' ? bounds.value : range(data.value.flatMap((d) => d.vals.map((c) => c.v))),
);
const definitionRows = computed(() =>
  sorted(
    definitions.value
      .map((d) => ({
        name: d.task,
        steps: d.prompts.length,
        category: d.fields['metadata.category'],
        difficulty: d.fields['metadata.difficulty'],
        split: d.fields['metadata.split'],
        agent: d.fields['agent.timeout_sec'],
        verifier: d.fields['verifier.timeout_sec'],
        network: d.fields['environment.network_mode'],
        trials: byTask.value.get(d.task)?.length || 0,
        versions: uniq(byTask.value.get(d.task)?.map((t) => t.digest) || []).length,
        commit: hash(d.fields['metadata.repo_commit_sha']),
      }))
      .filter((d) => search(d.name)),
  ),
);
const defCols = computed(() =>
  Object.entries({
    steps: 'Prompts',
    category: 'Category',
    difficulty: 'Difficulty',
    split: 'Split',
    agent: 'Agent (s)',
    verifier: 'Verifier (s)',
    network: 'Network',
    commit: 'Commit',
    versions: 'Versions',
    trials: 'Trials',
  }).filter(([k]) => definitionRows.value.some((d) => d[k] != null && d[k] !== '—')),
);
const show = (n, k) =>
  (
    ({ seconds: secs, cost: usd, tokens: num, n: num, errors: num, sd: fmt })[stat.value] ||
    ((v) => scoreFmt(v, isTask.value ? metric.value : k))
  )(n);
const reverse = computed(() => (stat.value === 'score' ? direction.value < 0 : stat.value !== 'n'));
const hint = (r, v, m) =>
  [r.name, m.label, show(v.v, r.key), v.scored + ' scored / ' + v.n + ' trials', v.errors + ' errors'].join(
    ' · ',
  );
const table = computed(() => {
  if (mode.value === 'guide')
    return [
      ['Metric', 'Section', 'Title', 'Description', 'Criteria', 'Ratings', 'Scoring', 'Notes', 'Source'],
      ...matches.value.map((m) => [
        m.key,
        m.section,
        m.title,
        [m.description, ...(m.other || [])].join(' / '),
        m.criteria?.join(' · '),
        Object.entries(m.tiers || {})
          .map(([tier, text]) => tier + ' — ' + text)
          .join(' · '),
        m.scoring,
        m.note,
        m.source,
      ]),
    ];
  if (mode.value === 'summary')
    return [
      [
        'Task',
        'Metric',
        'Systems scored',
        'Trials',
        'Errors',
        'System mean',
        'Lowest',
        'Highest',
        'Range',
        'Mean USD',
        'Priced trials',
        'Mean seconds',
      ],
      ...summaries.value.map((d) => [
        d.name,
        metric.value,
        d.coverage,
        d.n,
        d.errors,
        d.average,
        d.low,
        d.high,
        d.span,
        d.cost,
        d.priced,
        d.seconds,
      ]),
    ];
  if (mode.value === 'trials')
    return [
      ['Task', 'System', 'Trial ID', 'Metric', 'Score', 'Error'],
      ...data.value.flatMap((r) =>
        r.vals.flatMap((v, i) =>
          v.trials.map((t) => [
            r.name,
            columns.value[i].label,
            t.id,
            metric.value,
            value(t, metric.value),
            t.error,
          ]),
        ),
      ),
    ];
  if (mode.value === 'definitions')
    return [
      ['Task', ...defCols.value.map((c) => c[1])],
      ...definitionRows.value.map((d) => [d.name, ...defCols.value.map(([k]) => d[k])]),
    ];
  if (!isTask.value)
    return [
      ['Type', 'Reward or group', 'Metric', ...columns.value.map((m) => m.label)],
      ...groups.value.flatMap((g) =>
        g.items.map((r) => [
          r.isReward ? 'Reward' : 'Assertion',
          g.reward || g.name,
          r.name,
          ...r.vals.map((v) => v.v),
        ]),
      ),
    ];
  return [
    ['Task', 'Measure', ...columns.value.map((m) => m.label)],
    ...data.value.map((r) => [r.key, measures.value[stat.value], ...r.vals.map((v) => v.v)]),
  ];
});
function jump(r, m, c) {
  const params = { system: m.id };
  if (isTask.value) {
    params.task = r.key;
    if (stat.value === 'errors' && c.errors) params.status = 'errors';
  } else {
    params.trialMetric = r.key;
    if (r.key.startsWith('check:') && c.v != null && c.v < 1) params.status = 'fail';
  }
  openTrials(params);
}
function change(v) {
  if (!isTask.value) return go({ metricView: v === 'guide' ? 'definitions' : 'scores', q: '' });
  go({ taskView: v, order: '', q: '' });
}
defineExpose({ table });
</script>
<template>
  <div class="sectionbar">
    <div class="tools">
      <h2 :class="{ metricTitle: !isTask }">{{ s.page }}</h2>
      <div v-if="Object.keys(tabs).length > 1" class="segments">
        <button v-for="(txt, k) in tabs" :aria-pressed="mode === k" @click="change(k)">{{ txt }}</button>
      </div>
    </div>
    <div class="tools">
      <input
        type="search"
        class="field"
        :placeholder="isTask ? 'Find tasks' : mode === 'guide' ? 'Find definitions' : 'Find metrics'"
        :aria-label="isTask ? 'Find tasks' : 'Find metrics'"
        :value="s.q"
        @input="go({ q: $event.target.value }, true)"
      />
      <select
        v-if="mode === 'scores'"
        class="field"
        aria-label="Task measure"
        :value="stat"
        @change="go({ measure: $event.target.value, order: '' })"
      >
        <option v-for="(txt, k) in measures" :value="k">{{ txt }}</option>
      </select>
    </div>
  </div>
  <MetricGuide v-if="mode === 'guide'" :entries="matches" />
  <div v-else-if="mode === 'summary'" class="scroll">
    <table class="grid summary">
      <thead>
        <tr>
          <Head class="left sticky" k="name" :desc="false">Task</Head>
          <Head k="average" tip="Mean of the system scores, weighted equally">Mean</Head>
          <Head k="span" default-sort tip="Highest minus lowest system score">Range</Head>
          <th class="plot">{{ title(metric) }} by system</th>
          <Head k="coverage" tip="Systems with valid scores">Systems</Head>
          <Head k="n">Trials</Head>
          <Head k="errors">Errors</Head>
          <Head k="cost" :desc="false">Cost / trial</Head>
          <Head k="seconds" :desc="false">Time / trial</Head>
        </tr>
      </thead>
      <tbody>
        <tr v-for="r in summaries" :key="r.name">
          <td class="left sticky">
            <button class="jump ellipsis" :title="r.name" @click="openTrials({ task: r.name })">
              {{ r.name }}
            </button>
          </td>
          <td class="numeric">{{ scoreFmt(r.average) }}</td>
          <td>{{ scoreFmt(r.span) }}</td>
          <td class="plot">
            <div v-if="r.coverage" class="strip">
              <div class="rule" :style="{ left: x(r.low), right: 'calc(100% - ' + x(r.high) + ')' }"></div>
              <button
                v-for="p in r.marks"
                :key="p.score"
                :style="{ left: x(p.score) }"
                :title="p.tip"
                :aria-label="p.tip"
                @click="openTrials({ task: r.name, systems: p.models.map((m) => m.id), matched: false })"
              >
                <i class="dot" v-for="m in p.models.slice(0, 5)" :style="{ '--color': m.color }"></i>
              </button>
            </div>
            <span v-else>—</span>
          </td>
          <td>{{ r.coverage }} / {{ systems.length }}</td>
          <td>
            <button class="jump" @click="openTrials({ task: r.name })">{{ num(r.n) }}</button>
          </td>
          <td>
            <button
              class="jump"
              :class="r.errors ? 'bad' : 'muted'"
              @click="openTrials({ task: r.name, status: 'errors' })"
            >
              {{ r.errors }}
            </button>
          </td>
          <td :title="r.priced + ' priced trials'">{{ usd(r.cost) }}</td>
          <td>{{ secs(r.seconds) }}</td>
        </tr>
      </tbody>
      <tfoot v-if="summaries.length">
        <tr>
          <td colspan="3"></td>
          <td class="plot">
            <div class="ends">
              <span>{{ scoreFmt(bounds[0]) }}</span>
              <span>{{ scoreFmt(bounds[1]) }}</span>
            </div>
          </td>
          <td colspan="5"></td>
        </tr>
      </tfoot>
    </table>
    <div v-if="!summaries.length" class="blank">No matching tasks.</div>
  </div>
  <div v-else-if="mode === 'definitions'" class="scroll">
    <table class="grid">
      <thead>
        <tr>
          <Head k="name" class="sticky left" :desc="false">Task</Head>
          <Head v-for="[k, txt] in defCols" :k="k">{{ txt }}</Head>
        </tr>
      </thead>
      <tbody>
        <tr v-for="r in definitionRows" :key="r.name">
          <td class="sticky left">
            <button class="link ellipsis" @click="go({ definition: r.name })">{{ r.name }}</button>
          </td>
          <td v-for="[k] in defCols">
            <button v-if="k === 'trials' && r.trials" class="jump" @click="openTrials({ task: r.name })">
              {{ r.trials }}
            </button>
            <span v-else>{{ r[k] ?? '—' }}</span>
          </td>
        </tr>
      </tbody>
    </table>
    <div v-if="!definitionRows.length" class="blank">No matching definitions.</div>
  </div>
  <div v-else-if="!data.length" class="blank">No matching {{ isTask ? 'tasks' : 'metrics' }}.</div>
  <div v-else class="scroll">
    <table class="grid matrix" :class="{ metrics: !isTask }">
      <thead>
        <tr>
          <Head class="left sticky" k="name" :desc="false">
            {{ isTask ? 'Task' : 'Metric' }}
          </Head>
          <Head v-for="m in columns" :key="m.id" :k="m.id" :tip="m.label" :desc="!reverse">
            <i v-if="isTask" class="dot" :style="{ '--color': m.color }"></i>
            {{ m.txt }}
          </Head>
        </tr>
      </thead>
      <tbody v-for="g in groups" :key="g.id">
        <tr v-if="g.name" class="section-label">
          <th class="sticky left" scope="rowgroup">{{ g.name }}</th>
          <td :colspan="columns.length"></td>
        </tr>
        <tr
          v-for="r in g.items"
          :key="r.key"
          :class="{ reward: r.isReward, assertion: !isTask && !r.isReward }"
        >
          <td class="left sticky">
            <button v-if="isTask" class="jump ellipsis" :title="r.name" @click="openTrials({ task: r.name })">
              {{ r.name }}
            </button>
            <button
              v-else
              class="jump ellipsis"
              :class="{ good: r.key === metric }"
              :title="'Use ' + r.name + ' as primary metric'"
              @click="go({ metric: r.key, page: 'Systems', direction: 'max' })"
            >
              {{ r.isReward ? title(r.key) : displayCheck(r.name) }}
            </button>
            <button
              v-if="!isTask && entries.get(r.key)?.short"
              class="meaning ellipsis"
              :title="entries.get(r.key).description"
              :aria-label="'Definition of ' + r.name + ' · ' + entries.get(r.key).title"
              @click="go({ metricView: 'definitions', criterion: r.key, q: '' })"
            >
              {{ entries.get(r.key).short }}
            </button>
          </td>
          <td v-for="(v, i) in r.vals" class="heat" :key="columns[i].id">
            <div v-if="mode === 'trials' && v.n" class="attempts">
              <button
                v-for="t in v.trials"
                class="cell"
                :class="{ error: !!t.error }"
                :style="tint(value(t, metric), bounds, reverse)"
                @click="showTrial(t.id)"
                :title="[t.dir, t.error, scoreFmt(value(t, metric))].filter(Boolean).join(' · ')"
              >
                {{ fmt(value(t, metric), 2) }}
              </button>
            </div>
            <button
              v-else-if="v.n"
              class="cell"
              :title="hint(r, v, columns[i])"
              :aria-label="hint(r, v, columns[i])"
              :class="{ partial: !isTask && v.scored > 0 && v.scored < v.n }"
              :style="
                !isTask && !r.isReward
                  ? { '--miss': v.v == null ? '0%' : Math.round(42 * (1 - v.v)) + '%' }
                  : tint(v.v, r.limits || limits, reverse)
              "
              @click="jump(r, columns[i], v)"
            >
              {{ show(v.v, r.key) }}
              <small v-if="isTask && stat === 'score' && v.scored && v.scored < v.n">
                {{ v.scored }}/{{ v.n }}
              </small>
            </button>
            <span v-else class="muted">—</span>
          </td>
        </tr>
      </tbody>
    </table>
  </div>
</template>
<style scoped>
h2 {
  margin-right: 12px;
}
.summary .plot {
  width: 26%;
  min-width: 215px;
  text-align: center;
  padding-inline: 21px;
}
.summary .sticky {
  max-width: min(29vw, 420px);
}
.strip {
  height: 27px;
  position: relative;
}
.strip .rule {
  position: absolute;
  height: 2px;
  top: 50%;
  background: var(--strong);
}
.strip button {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  position: absolute;
  top: 50%;
  transform: translate(-50%, -50%);
  min-height: 30px;
  min-width: 13px;
}
.strip button:hover,
.strip button:focus-visible {
  z-index: 2;
  scale: 1.13;
}
.strip .dot {
  outline: 1.2px solid var(--paper);
  height: 10px;
  width: 10px;
}
.strip .dot + .dot {
  margin-top: -5px;
}
.summary tfoot td {
  border: 0;
}
.ends {
  font-size: 12px;
  color: var(--muted);
  display: flex;
  justify-content: space-between;
}
.matrix .heat,
.matrix :deep(th:not(:first-child)) {
  text-align: center;
}
.matrix :deep(th) {
  border-bottom: 0;
}
.matrix :deep(.col) {
  max-width: 155px;
}
.matrix .cell small {
  margin-left: 7px;
  display: inline-block;
  font-size: 11px;
  font-weight: 450;
  opacity: 0.82;
}
.matrix :deep(th:not(:first-child)) {
  padding-inline: 6px;
}
.matrix .heat .cell {
  padding-inline: 5px;
}
@media (min-width: 900px) {
  .matrix :deep(.col) {
    max-width: clamp(97px, 10.5vw, 160px);
  }
}
.matrix .dot {
  margin-right: 7px;
}
.matrix .sticky {
  width: 21%;
  max-width: clamp(170px, 26vw, 450px);
  border: 0;
  font-weight: 510;
}
.matrix .cell {
  min-width: 76px;
  min-height: 39px;
}
.metrics tbody + tbody tr:first-child > * {
  border-top: 17px solid var(--paper);
}
.metrics .sticky {
  width: 18%;
  min-width: 185px;
  max-width: 225px;
}
.metrics :deep(th .col) {
  max-width: 115px;
  white-space: normal;
  overflow-wrap: anywhere;
  line-height: 1.26;
}
.metrics :deep(thead th) {
  padding-block: 3px 12px;
}
.metrics .cell {
  min-width: 65px;
  font-size: 13px;
  border-radius: 3px;
  min-height: 31px;
  padding-block: 5px;
}
.metrics td.heat {
  padding: 2px;
}
.metrics .assertion .sticky {
  padding: 5px 8px 5px 23px;
  font-size: 13px;
  font-weight: 450;
}
.metrics .assertion .cell {
  background: color-mix(in srgb, var(--bad) var(--miss), var(--paper));
  font-weight: 460;
}
.metrics .assertion:hover .cell {
  box-shadow: inset 0 0 0 1px var(--rule);
}
.metrics .reward .cell,
.metrics .reward .sticky,
.metrics .section-label th {
  font-size: 14px;
  font-weight: 640;
}
.metrics .reward .cell {
  min-height: 37px;
}
.metrics .reward .sticky {
  padding-block: 7px;
}
.metrics .section-label td {
  border-bottom: 0;
}
.metrics .section-label th {
  padding-block: 6px;
}
.metrics .partial {
  text-decoration: underline dotted color-mix(in srgb, var(--muted) 55%, transparent);
  text-underline-offset: 4px;
}
.metrics .sticky .jump {
  text-align: left;
  vertical-align: middle;
}
.meaning {
  margin-left: 12px;
  vertical-align: middle;
  max-width: 142px;
  color: var(--muted);
  font-size: 12px;
}
.meaning:hover,
.meaning:focus-visible {
  color: var(--accent);
  text-decoration: underline;
}
@media (max-width: 680px) {
  .meaning {
    display: block;
    max-width: 100%;
    margin: 1px 0 0;
    font-size: 11px;
    text-align: left;
  }
  .tools h2.metricTitle {
    display: block;
  }
  .metrics .sticky {
    min-width: clamp(115px, 32vw, 175px);
  }
  .metrics .cell {
    min-width: 82px;
  }
  .metrics .assertion .sticky {
    padding-left: 12px;
  }
  .metrics .sticky .jump {
    white-space: normal;
    overflow-wrap: anywhere;
    line-height: 1.28;
  }
}
.attempts {
  display: flex;
  gap: 3px;
}
.attempts .cell {
  font-size: 12px;
  min-width: 39px;
  padding: 2px 6px;
}
.attempts .error {
  box-shadow: inset 0 -3px var(--bad);
}
@media (max-width: 680px) {
  .matrix .sticky,
  .summary .sticky {
    max-width: 38vw;
  }
  .tools h2 {
    display: none;
  }
  .segments button {
    padding-inline: 7px;
  }
}
</style>
