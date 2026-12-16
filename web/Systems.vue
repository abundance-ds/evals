<script setup>
import { computed, ref, watch, onUnmounted } from 'vue';
import {
  s,
  go,
  systems,
  metric,
  sorted,
  num,
  date,
  fmt,
  usd,
  secs,
  pct,
  openTrials,
  taskNames,
  taskScore,
  loadLocal,
  saveLocal,
  hover,
  rewards,
  bounds,
  direction,
  title,
  scoreFmt,
  tint,
  sharedTasks,
  shortLabel,
  uniq,
  changeScope,
} from './store.js';
import { value, summarize, ci, quantile } from './analysis.js';
import Frontier from './Frontier.vue';
const picked = ref([]);
const phone = matchMedia('(max-width:680px)');
const narrow = ref(phone.matches);
const resize = () => {
  narrow.value = phone.matches;
};
phone.addEventListener('change', resize);
onUnmounted(() => phone.removeEventListener('change', resize));
watch(systems, (list) => (picked.value = picked.value.filter((id) => list.some((m) => m.id === id))));
const defaults = ['added', 'n', 'errors', 'distribution', 'other', 'cost', 'seconds', 'tokens'];
const presets = {
  score: defaults,
  resources: ['added', 'n', 'errors', 'cost', 'total', 'seconds', 'p95', 'input', 'output', 'cache'],
  spread: ['added', 'n', 'errors', 'p10', 'median', 'p90', 'trialSd', 'repeat', 'interval'],
};
const previous = loadLocal('systemCols', null);
const chosen = ref(
  loadLocal('systemCols.v2', Array.isArray(previous) ? uniq(['added', ...previous]) : defaults),
);
const layout = computed(() => (Object.hasOwn(presets, s.layout) ? s.layout : 'score'));
const visible = computed(() => (layout.value === 'score' ? chosen.value : presets[layout.value]));
function preset(k) {
  go({ layout: k, order: '' });
}
if (!Array.isArray(chosen.value)) chosen.value = defaults;
watch(chosen, (v) => saveLocal('systemCols.v2', v));
const secondary = computed(() => rewards.value.find((k) => k !== metric.value));
const unequal = computed(() => systems.value.some((m) => m.scoredTasks !== taskNames.value.length));
const optional = computed(() =>
  [
    ['added', 'Added', 'First recorded execution in this dataset across all jobs, in local time'],
    ['agent', 'Agent'],
    ['effort', 'Reasoning'],
    ['version', 'Agent version'],
    ['tasks', 'Tasks', 'Scored tasks / tasks in this view'],
    ['n', 'Trials', 'Valid scores / recorded trials when they differ'],
    ['errors', 'Errors', 'Includes errors with a valid reward'],
    [
      'distribution',
      'Distribution',
      'Histogram of valid trial scores. Shared horizontal range, heights scaled to each row.',
    ],
    ['p10', 'P10', '10th percentile across scored trials'],
    ['median', 'Median', 'Median trial score'],
    ['p90', 'P90', '90th percentile across scored trials'],
    ['trialSd', 'Trial SD', 'Sample standard deviation over all scored trials'],
    [
      'repeat',
      'Within SD',
      'Pooled within-task sample deviation. Tasks with only one scored trial do not contribute.',
    ],
    ['interval', '95% CI', 'Percentile bootstrap of tasks, 2,000 draws. Exploratory with few tasks.'],
    [
      'sd',
      'SD',
      s.weight === 'trial'
        ? 'Sample standard deviation across trial scores'
        : 'Sample standard deviation across task means',
    ],
    ...(secondary.value ? [['other', title(secondary.value), 'Secondary reward']] : []),
    ['cost', 'Cost / trial', 'Mean USD per priced attempt'],
    ['total', 'Total', 'Sum of recorded costs'],
    ['seconds', 'Time / trial', 'Mean original agent duration, including timeouts'],
    ['p95', 'P95 time', '95th percentile of agent duration'],
    ['tokens', 'Tokens / trial', 'Average input and output tokens including cached input'],
    ['input', 'Input'],
    ['output', 'Output'],
    ['cache', 'Cached'],
  ].filter(
    ([k]) =>
      [
        'added',
        'n',
        'errors',
        'distribution',
        'other',
        'tasks',
        'interval',
        'sd',
        'p10',
        'median',
        'p90',
        'repeat',
      ].includes(k) || systems.value.some((m) => m[k] != null),
  ),
);
const columns = computed(() => {
  const list = optional.value.filter(([k]) => visible.value.includes(k) || (k === 'tasks' && unequal.value));
  const split = list.findIndex(([k]) => !['added', 'agent', 'effort', 'version'].includes(k));
  list.splice(split < 0 ? list.length : split, 0, ['score', title(metric.value), 'Mean of valid scores']);
  if (narrow.value) {
    const priority = { score: 0, cost: 1, n: 2 };
    list.sort(([a], [b]) => (priority[a] ?? 3) - (priority[b] ?? 3));
  }
  return list;
});
function dotData(m) {
  const [lo, hi] = bounds.value;
  const bins = Array(23).fill(0);
  for (const t of m.trials) {
    const v = value(t, metric.value);
    if (v != null) bins[Math.round(((v - lo) / (hi - lo || 1)) * 22)]++;
  }
  const max = Math.max(5, ...bins);
  const edge = (i) => scoreFmt(lo + (hi - lo) * Math.min(1, Math.max(0, i / 22)));
  return bins
    .map((n, i) => ({
      n,
      i,
      h: (n / max) * 28,
      tip: edge(i - 0.5) + ' – ' + edge(i + 0.5) + ' · ' + n + (n === 1 ? ' trial' : ' trials'),
    }))
    .filter((bin) => bin.n);
}
function spread(m) {
  const scores = m.trials.map((t) => value(t, metric.value));
  let residual = 0,
    df = 0;
  for (const ts of m.taskMap.values()) {
    const center = taskScore(ts);
    if (center == null) continue;
    for (const trial of ts) {
      const v = value(trial, metric.value);
      if (v != null) {
        residual += (v - center) ** 2;
        df++;
      }
    }
    df--;
  }
  return {
    p10: quantile(scores, 0.1),
    median: quantile(scores, 0.5),
    p90: quantile(scores, 0.9),
    repeat: df ? Math.sqrt(residual / df) : null,
  };
}
const list = computed(() =>
  sorted(
    systems.value.map((m) => ({
      ...m,
      other: secondary.value ? summarize(m.trials, secondary.value, s.weight).score : null,
      interval: visible.value.includes('interval') ? ci(m.trials, metric.value, s.weight) : null,
      dots: dotData(m),
      ...spread(m),
    })),
    (m, k) => (k === 'tasks' ? m.scoredTasks : m[k]),
  ),
);
const table = computed(() => [
  [
    'System',
    'Added (UTC)',
    'ID',
    'Agent',
    'Version',
    'Model',
    'Reasoning',
    'Skills',
    'Metric',
    'Weight',
    'Tasks scored',
    'Trials',
    'Valid',
    'Errors',
    'Mean',
    'SD',
    'P10',
    'Median',
    'P90',
    'Trial SD',
    'Pooled within-task SD',
    'CI low',
    'CI high',
    ...(secondary.value ? [secondary.value] : []),
    'Mean USD',
    'Priced trials',
    'Total recorded USD',
    'Mean seconds',
    'Timed trials',
    'P95 seconds',
    'Mean input',
    'Mean cached',
    'Mean output',
  ],
  ...list.value.map((m) => [
    m.label,
    m.added == null ? null : new Date(m.added).toISOString(),
    m.id,
    m.agent,
    m.version,
    m.model,
    m.effort,
    m.skills.map((sk) => [sk.name, sk.digest].join('@')).join(', '),
    metric.value,
    s.weight,
    m.scoredTasks,
    m.n,
    m.scored,
    m.errors,
    m.score,
    m.sd,
    m.p10,
    m.median,
    m.p90,
    m.trialSd,
    m.repeat,
    ...(m.interval || ci(m.trials, metric.value, s.weight) || [null, null]),
    ...(secondary.value ? [m.other] : []),
    m.cost,
    m.priced,
    m.total,
    m.seconds,
    m.timed,
    m.p95,
    m.input,
    m.cache,
    m.output,
  ]),
]);
defineExpose({ table });
function format(m, k) {
  if (k === 'tasks') return m.scoredTasks + ' / ' + taskNames.value.length;
  if (k === 'n' && m.scored !== m.n) return m.scored + ' / ' + m.n;
  const v = m[k];
  if (v == null) return '—';
  if (k === 'score') return scoreFmt(v);
  if (k === 'interval') return v.map((n) => fmt(n)).join(' – ');
  if (k === 'cost' || k === 'total') return usd(v, k === 'total' ? 2 : 3);
  if (k === 'seconds' || k === 'p95') return secs(v);
  if (['sd', 'other', 'p10', 'median', 'p90', 'repeat', 'trialSd'].includes(k)) return fmt(v);
  if (typeof v === 'number') return num(v);
  return v;
}
function drill(m, k) {
  if (['added', 'version', 'agent', 'effort'].includes(k)) return go({ profile: m.id });
  openTrials({
    system: m.id,
    status: k === 'errors' ? 'errors' : k === 'score' ? 'scored' : '',
    trialMetric: k === 'other' ? secondary.value : '',
  });
}
function tip(m, k) {
  if (k === 'added')
    return m.added == null ? 'Original execution time unavailable' : 'First execution · ' + date(m.added);
  const n = {
    cost: m.priced,
    total: m.priced,
    seconds: m.timed,
    p95: m.timed,
    tokens: m.tokenized,
    score: m.scored,
  }[k];
  return n != null
    ? n + ' of ' + m.n + ' trials'
    : k === 'errors'
      ? uniq(m.trials.filter((t) => t.error).map((t) => t.error)).join(', ')
      : null;
}
const shownTasks = computed(() => taskNames.value.slice(0, 7));
const taskSummary = computed(() =>
  list.value.map((m) => ({ m, scores: shownTasks.value.map((task) => taskScore(m.taskMap.get(task))) })),
);
function toggle(id) {
  picked.value = picked.value.includes(id) ? picked.value.filter((i) => i !== id) : [...picked.value, id];
}
const more = computed(() => list.value.length > 9 || taskNames.value.length > 7);
function pair() {
  go({ page: 'Compare', left: picked.value[0], right: picked.value[1] });
}
</script>
<template>
  <div class="sectionbar">
    <div class="tools">
      <h2>Systems</h2>
      <div class="segments">
        <button
          v-for="(txt, k) in { score: 'Performance', resources: 'Resources', spread: 'Variation' }"
          :aria-pressed="layout === k"
          @click="preset(k)"
        >
          {{ txt }}
        </button>
      </div>
    </div>
    <div class="tools">
      <template v-if="picked.length">
        <button class="link small" @click="picked = []">Clear {{ picked.length }}</button>
        <button
          v-if="picked.length > 1"
          class="action"
          @click="
            changeScope({ systems: picked });
            picked = [];
          "
        >
          Isolate
        </button>
        <button v-if="picked.length === 2" class="action primary" @click="pair">Compare two</button>
        <button v-if="picked.length === 1" class="action" @click="openTrials({ system: picked[0] })">
          View trials
        </button>
      </template>
      <button
        v-if="unequal && !s.matched && sharedTasks.size"
        class="link small"
        @click="changeScope({ matched: true })"
      >
        Use {{ sharedTasks.size }} shared {{ sharedTasks.size === 1 ? 'task' : 'tasks' }}
      </button>
      <Menu v-if="layout === 'score'" text="Columns" plain v-slot>
        <label class="option" v-for="[k, name, tip] in optional" :title="tip" :key="k">
          <input
            type="checkbox"
            :checked="chosen.includes(k) || (k === 'tasks' && unequal)"
            :disabled="k === 'tasks' && unequal"
            @change="chosen = $event.target.checked ? [...chosen, k] : chosen.filter((c) => c !== k)"
          />
          {{ name }}
        </label>
        <button
          class="option stow"
          @click="
            chosen = [...defaults];
            go({ order: '' });
          "
        >
          Reset columns
        </button>
      </Menu>
    </div>
  </div>
  <div class="scroll">
    <table class="grid leader">
      <thead>
        <tr>
          <th class="sticky left">
            <button class="col" @click="go({ order: 'label', desc: s.order === 'label' ? !s.desc : false })">
              System
              <span v-if="s.order === 'label'" class="arrow">{{ s.desc ? '↓' : '↑' }}</span>
            </button>
          </th>
          <template v-for="[k, name, tip] in columns" :key="k">
            <th v-if="k === 'distribution' || k === 'interval'" :title="tip" class="nosort">{{ name }}</th>
            <Head
              v-else
              :k="k"
              :desc="
                k === 'score' ? direction === 1 : !['cost', 'total', 'seconds', 'p95', 'tokens'].includes(k)
              "
              :default-sort="k === 'score'"
              :tip="tip"
            >
              {{ narrow && k === 'cost' ? 'Avg cost' : name }}
            </Head>
          </template>
        </tr>
      </thead>
      <tbody>
        <tr
          v-for="m in list"
          :key="m.id"
          :class="{ lit: hover === m.id, chosen: picked.includes(m.id) }"
          @mouseenter="hover = m.id"
          @mouseleave="hover = ''"
        >
          <td class="sticky left">
            <div class="idCell">
              <input
                type="checkbox"
                :aria-label="'Select ' + m.label"
                :checked="picked.includes(m.id)"
                @change="toggle(m.id)"
              />
              <button
                class="system-name"
                :aria-label="m.label"
                :title="m.model + ' · ' + m.agent + ' ' + (m.version || '')"
                @click="go({ profile: m.id })"
              >
                <i class="dot" :style="{ '--color': m.color }"></i>
                <span class="ellipsis">{{ m.label }}</span>
                <span class="short-name">{{ shortLabel(m) }}</span>
              </button>
            </div>
          </td>
          <td
            v-for="[k, name] in columns"
            :key="k"
            :class="{
              score: k === 'score',
              added: k === 'added',
              dim: k === 'errors' && !m.errors,
              bad: k === 'errors' && m.errors,
              nosort: k === 'distribution',
              partial: (k === 'cost' && m.priced < m.n) || (k === 'seconds' && m.timed < m.n),
            }"
          >
            <button
              v-if="k === 'distribution'"
              class="dist"
              :aria-label="'Trial distribution for ' + m.label"
              @click="drill(m, 'score')"
              :title="bounds.join(' – ') + ' · ' + m.scored + ' scored trials'"
            >
              <svg width="123" height="32" aria-hidden="true">
                <line x1="1" x2="122" y1="31" y2="31" stroke="var(--rule)" />
                <g v-for="bin in m.dots" :transform="'translate(' + (5 + bin.i * 5.1) + ',0)'">
                  <rect :y="30 - bin.h" width="4.3" :height="bin.h" :fill="m.color" rx="1">
                    <title>{{ bin.tip }}</title>
                  </rect>
                </g>
              </svg>
            </button>
            <button v-else class="jump" :title="tip(m, k)" @click="drill(m, k)">
              <time v-if="k === 'added' && m.added != null" :datetime="new Date(m.added).toISOString()">
                {{ date(m.added, true) }}
              </time>
              <template v-else>{{ format(m, k) }}</template>
            </button>
          </td>
        </tr>
      </tbody>
    </table>
  </div>
  <div class="panels">
    <Frontier />
    <section class="task-pane">
      <div class="sectionbar">
        <h2>Task scores</h2>
        <button class="link small" @click="go({ page: 'Tasks', taskView: 'scores' })">
          {{ more ? 'All tasks' : 'Task details' }}
        </button>
      </div>
      <div class="scroll">
        <table class="grid mini">
          <thead>
            <tr>
              <th class="sticky left">System</th>
              <th v-for="(task, i) in shownTasks" :key="task">
                <button class="miniTask" :title="task" @click="openTrials({ task })">
                  {{ task.match(/^\d+(?=[-_])/g)?.[0] || task }}
                </button>
              </th>
            </tr>
          </thead>
          <tbody>
            <tr
              v-for="{ m, scores } in taskSummary.slice(0, 9)"
              :key="m.id"
              @mouseenter="hover = m.id"
              @mouseleave="hover = ''"
              :class="{ lit: hover === m.id }"
            >
              <td class="left sticky">
                <button class="system-name" @click="go({ profile: m.id })">
                  <span class="dot" :style="{ '--color': m.color }"></span>
                  <span class="ellipsis" :title="m.label">{{ shortLabel(m) }}</span>
                </button>
              </td>
              <td v-for="(score, i) in scores" class="heat">
                <button
                  class="cell"
                  :style="tint(score, bounds, s.direction === 'min')"
                  :title="m.label + ' · ' + shownTasks[i] + ' · ' + scoreFmt(score)"
                  @click="openTrials({ system: m.id, task: shownTasks[i] })"
                >
                  {{ metric.startsWith('check:') ? pct(score) : fmt(score, 2) }}
                </button>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
      <div class="miniFoot" v-if="more">
        First {{ Math.min(list.length, 9) }} systems and {{ shownTasks.length }} tasks
      </div>
    </section>
  </div>
</template>
<style scoped>
.sectionbar h2 {
  margin-right: 8px;
}
.idCell {
  display: flex;
  align-items: center;
  gap: 14px;
  max-width: min(310px, 36vw);
}
.leader tbody td {
  height: 46px;
  padding-block: 6px;
}
.leader tr.chosen {
  --row: var(--tint);
}
.leader .score {
  font-weight: 620;
  font-size: 16px;
  letter-spacing: -0.02em;
}
.leader .added {
  color: var(--muted);
  font-size: 13px;
}
.leader .sticky .col {
  margin-left: 29px;
}
.leader .partial .jump {
  border-bottom: 1px dotted var(--warn);
}
.nosort {
  text-align: center;
}
.idCell .system-name {
  min-width: 0;
}
.dist,
.dist svg {
  display: block;
  margin: auto;
}
.panels {
  display: grid;
  grid-template-columns: minmax(0, 1.04fr) minmax(0, 1fr);
  gap: clamp(26px, 4vw, 70px);
  margin-top: 7px;
}
.task-pane {
  min-width: 0;
}
.mini thead th {
  text-align: center;
  border-bottom: 0;
  padding: 4px 3px 8px;
}
.mini th:first-child {
  text-align: left;
  padding-left: 9px;
}
.mini .sticky {
  border: 0;
  width: 35%;
  padding-block: 7px;
}
.mini .system-name {
  font-size: 13px;
  max-width: clamp(115px, 13vw, 205px);
}
.miniTask {
  display: block;
  margin: auto;
  max-width: 65px;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.miniTask:hover {
  color: var(--accent);
}
.mini .cell {
  min-width: 47px;
  font-size: 13px;
  padding: 8px 7px;
  min-height: 36px;
}
.miniFoot {
  font-size: 12px;
  color: var(--muted);
  margin: 8px 0;
}
@media (max-width: 1090px) {
  .panels {
    grid-template-columns: 1fr;
    gap: 0;
  }
  .mini .system-name {
    max-width: 28vw;
  }
}
.leader {
  font-variant-numeric: tabular-nums;
}
.short-name {
  display: none;
}
@media (max-width: 680px) {
  .idCell {
    gap: 7px;
    width: 39vw;
    min-width: 39vw;
    max-width: 39vw;
  }
  .idCell .system-name {
    white-space: normal;
    overflow-wrap: anywhere;
    line-height: 1.2;
  }
  .idCell .ellipsis,
  .leader .dot,
  .sectionbar h2 {
    display: none;
  }
  .short-name {
    display: block;
  }
  .leader .score {
    font-size: 14px;
  }
  .leader .sticky .col {
    margin-left: 22px;
  }
  .mini .system-name {
    max-width: 35vw;
  }
}
</style>
