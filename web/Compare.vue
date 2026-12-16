<script setup>
import { computed, ref, watch } from 'vue';
import { paired, summarize, value, mean } from './analysis.js';
import {
  s,
  go,
  systems,
  metric,
  title,
  direction,
  sorted,
  openTrials,
  showTrial,
  fmt,
  signed,
  usd,
  secs,
  num,
  uniq,
  alpha,
  keys,
  scoreFmt,
  changeScope,
} from './store.js';

const left = computed(
  () =>
    systems.value.find((m) => m.id === s.left) ||
    systems.value.find((m) => m.id !== s.right) ||
    systems.value[0],
);
const right = computed(
  () =>
    systems.value.find((m) => m.id !== left.value?.id && m.id === s.right) ||
    systems.value.find((m) => m.id !== left.value?.id),
);
const sides = computed(() => [left.value, right.value]);
function choose(a, b) {
  go({ left: a, right: b });
}
// Keep the same pair when ranks change after switching metrics or direction.
watch(
  sides,
  ([a, b]) => {
    if (a && b && (s.left !== a.id || s.right !== b.id)) go({ left: a.id, right: b.id }, true);
  },
  { immediate: true },
);

const result = computed(() => paired(left.value?.trials || [], right.value?.trials || [], metric.value));
const count = computed(() => result.value.tasks.length);
const wins = computed(() => (direction.value === 1 ? result.value.wins : result.value.losses));
const losses = computed(() => (direction.value === 1 ? result.value.losses : result.value.wins));
const union = computed(() => {
  if (!right.value) return [];
  const common = new Map(result.value.tasks.map((t) => [t.task, t]));
  return uniq(sides.value.flatMap((m) => [...m.taskMap.keys()]))
    .sort(alpha)
    .map((task) => {
      const [a, b] = sides.value.map((m) => {
        const trials = m.taskMap.get(task) || [];
        return { ...summarize(trials, metric.value), trials };
      });
      const delta = common.get(task)?.delta ?? null;
      return { task, a, b, delta, margin: delta == null ? null : Math.abs(delta) };
    });
});
const ordered = computed(() =>
  s.order
    ? sorted(union.value, (r, k) => (k === 'a' || k === 'b' ? r[k].score : r[k]))
    : union.value.slice().sort((a, b) => (b.margin ?? -1) - (a.margin ?? -1)),
);
const extent = computed(() => union.value.reduce((max, t) => Math.max(max, t.margin || 0), 0));
const resources = computed(() => {
  const common = new Set(result.value.tasks.map((t) => t.task));
  return sides.value.map((m) =>
    summarize(
      m.trials.filter((t) => common.has(t.task)),
      metric.value,
    ),
  );
});
const metricRows = computed(() => {
  if (!right.value) return [];
  return keys.value
    .map((key) => {
      const pair = paired(left.value.trials, right.value.trials, key, false);
      const a = mean(pair.tasks.map((t) => t.a)),
        b = mean(pair.tasks.map((t) => t.b));
      return { key, a, b, delta: pair.delta, values: new Map(pair.tasks.map((t) => [t.task, t])) };
    })
    .filter((row) => row.values.size)
    .sort(
      (a, b) =>
        Number(a.key.startsWith('check:')) - Number(b.key.startsWith('check:')) ||
        Math.abs(b.delta) - Math.abs(a.delta),
    );
});
const metricTasks = computed(() =>
  union.value.map((t) => t.task).filter((task) => metricRows.value.some((m) => m.values.has(task))),
);
function focusMetric(key) {
  if (metric.value !== key) changeScope({ metric: key });
  window.scrollTo(0, 0);
}
function compareStyle(d) {
  if (d == null || !d) return {};
  const c = d > 0 ? left.value.color : right.value.color;
  return {
    background:
      'color-mix(in srgb, ' + c + ' ' + Math.round(9 + Math.min(1, Math.abs(d)) * 36) + '%, var(--paper))',
  };
}
const deltaText = (x, k) => (k.startsWith('check:') && x != null ? signed(100 * x, 1) + ' pp' : signed(x));
const table = computed(() =>
  !right.value
    ? []
    : [
        [
          'Task',
          'Metric',
          'Better',
          'A',
          'A scored',
          'A trials',
          'A mean',
          'B',
          'B scored',
          'B trials',
          'B mean',
          'A minus B',
          'Winner',
        ],
        ...ordered.value.map(({ task, a, b, delta }) => [
          task,
          metric.value,
          s.direction,
          left.value.label,
          a.scored,
          a.n,
          a.score,
          right.value.label,
          b.scored,
          b.n,
          b.score,
          delta,
          delta == null ? null : delta === 0 ? 'Tie' : delta * direction.value > 0 ? 'A' : 'B',
        ]),
      ],
);
defineExpose({ table });

const expanded = ref(''),
  chosen = ref(['', '']);
function expand(task) {
  expanded.value = expanded.value === task ? '' : task;
  chosen.value = ['', ''];
}
watch(
  [() => left.value?.id, () => right.value?.id, metric, () => JSON.stringify(s.jobs), () => s.versions],
  () => expand(''),
);
const tone = (n) => (n == null || !n ? '' : n * direction.value > 0 ? 'good' : 'bad');
function coverage(r) {
  return r.n ? num(r.scored) + ' / ' + num(r.n) : '—';
}
function openPair(task) {
  openTrials({ task, systems: [left.value.id, right.value.id] });
}
</script>

<template>
  <div class="blank" v-if="!right">
    Select at least two systems with recorded trials to compare them.
    <button class="link" v-if="s.systems.length" @click="go({ systems: [] })">Show all systems</button>
  </div>
  <template v-else>
    <div class="sectionbar pairbar">
      <h2>Paired comparison</h2>
      <div class="pair">
        <template v-for="(side, i) in sides" :key="i">
          <button
            v-if="i"
            class="swap"
            title="Swap systems"
            aria-label="Swap systems"
            @click="choose(right.id, left.id)"
          >
            ⇄
          </button>
          <label>
            {{ i ? 'B' : 'A' }}
            <select
              class="field"
              :aria-label="i ? 'System B' : 'System A'"
              :value="side.id"
              @change="i ? choose(left.id, $event.target.value) : choose($event.target.value, right.id)"
            >
              <option v-for="m in systems" :key="m.id" :value="m.id" :disabled="m.id === sides[1 - i].id">
                {{ m.label }}
              </option>
            </select>
          </label>
        </template>
      </div>
    </div>
    <div v-if="count" class="summary">
      <div>
        <span>{{ title(metric) }} · A − B</span>
        <strong :class="tone(result.delta)">{{ signed(result.delta) }}</strong>
      </div>
      <div title="95% percentile interval from 2,000 bootstrap samples of paired task differences">
        <span>95% bootstrap interval</span>
        <strong v-if="result.ci">
          {{ signed(result.ci[0]) }}
          <small>to</small>
          {{ signed(result.ci[1]) }}
        </strong>
        <strong v-else><small>Needs two tasks</small></strong>
      </div>
      <div>
        <span>A wins / ties / B wins</span>
        <strong>
          <b class="good">{{ wins }}</b>
          <small>/</small>
          {{ result.ties }}
          <small>/</small>
          <b class="bad">{{ losses }}</b>
        </strong>
      </div>
      <div>
        <span>Shared scored tasks</span>
        <strong>
          {{ num(count) }}
          <small>of</small>
          {{ num(union.length) }}
        </strong>
      </div>
    </div>
    <p v-else class="blank">No task has a valid {{ title(metric) }} score for both systems.</p>
    <div class="sectionbar small muted">
      <span>Scored trials / total · {{ direction === 1 ? 'Higher' : 'Lower' }} is better</span>
      <span v-if="count">Equal weight per shared task</span>
    </div>
    <div class="scroll">
      <table class="grid comparison">
        <thead>
          <tr>
            <Head class="left sticky" k="task" :desc="false">Task</Head>
            <th>A trials</th>
            <Head k="a">A mean</Head>
            <th>B trials</th>
            <Head k="b">B mean</Head>
            <Head k="delta">A − B</Head>
            <Head k="margin" class="axis" default-sort tip="Sort by absolute difference">Gap size</Head>
            <th></th>
          </tr>
        </thead>
        <tbody>
          <template v-for="r in ordered" :key="r.task">
            <tr class="row" @click="openPair(r.task)">
              <td class="left sticky">
                <button class="task ellipsis" :title="r.task" @click.stop="openPair(r.task)">
                  {{ r.task }}
                </button>
              </td>
              <template v-for="(stat, i) in [r.a, r.b]" :key="i">
                <td class="muted" :title="stat.invalid + ' invalid scores, ' + stat.missing + ' missing'">
                  {{ coverage(stat) }}
                </td>
                <td>
                  <button
                    v-if="stat.n"
                    class="score"
                    :aria-label="'View ' + sides[i].label + ' trials for ' + r.task"
                    @click.stop="openTrials({ task: r.task, system: sides[i].id })"
                  >
                    {{ fmt(stat.score) }}
                  </button>
                  <span v-else>—</span>
                </td>
              </template>
              <td :class="tone(r.delta)">{{ signed(r.delta) }}</td>
              <td class="axis">
                <div v-if="r.delta != null" class="track" :class="tone(r.delta)" aria-hidden="true">
                  <i
                    v-if="r.delta"
                    :style="{
                      width: (50 * r.margin) / extent + '%',
                      [r.delta < 0 ? 'right' : 'left']: '50%',
                    }"
                  ></i>
                </div>
                <span v-else class="small muted">Unpaired</span>
              </td>
              <td>
                <button
                  v-if="r.a.n && r.b.n"
                  class="link small"
                  :aria-expanded="expanded === r.task"
                  @click.stop="expand(r.task)"
                >
                  {{ expanded === r.task ? 'Close' : 'Inspect' }}
                </button>
              </td>
            </tr>
            <tr v-if="expanded === r.task" class="inspect">
              <td colspan="8">
                <div class="pick">
                  <label v-for="(stat, i) in [r.a, r.b]" :key="i">
                    {{ i ? 'B' : 'A' }}
                    <select class="field" v-model="chosen[i]" :aria-label="i ? 'Trial B' : 'Trial A'">
                      <option value="">Choose a trial</option>
                      <option v-for="t in stat.trials" :key="t.id" :value="t.id">
                        {{ fmt(value(t, metric)) }} · {{ t.dir }} {{ t.error || '' }}
                      </option>
                    </select>
                  </label>
                  <button class="action" :disabled="!chosen[0] || !chosen[1]" @click="showTrial(...chosen)">
                    View side by side
                  </button>
                </div>
              </td>
            </tr>
          </template>
        </tbody>
        <tfoot v-if="count">
          <tr>
            <td class="left sticky">Shared tasks</td>
            <template v-for="(r, i) in resources" :key="i">
              <td class="muted">{{ coverage(r) }}</td>
              <td>{{ fmt(r.score) }}</td>
            </template>
            <td :class="tone(result.delta)">{{ signed(result.delta) }}</td>
            <td class="axis">
              <div class="ticks" v-if="extent">
                <span>−{{ fmt(extent) }}</span>
                <span>0</span>
                <span>+{{ fmt(extent) }}</span>
              </div>
            </td>
            <td></td>
          </tr>
        </tfoot>
      </table>
    </div>

    <template v-if="count">
      <div class="sectionbar resources">
        <h2>Resources on shared tasks</h2>
        <span class="small muted">Per trial · recorded values only</span>
      </div>
      <div class="scroll">
        <table class="grid">
          <thead>
            <tr>
              <th class="left sticky">System</th>
              <th>Trials</th>
              <th>Errors</th>
              <th>Mean cost</th>
              <th>Mean time</th>
              <th>p95 time</th>
              <th>Mean tokens</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="(r, i) in resources" :key="i">
              <td class="left sticky">{{ i ? 'B' : 'A' }} · {{ sides[i].label }}</td>
              <td>{{ num(r.n) }}</td>
              <td :class="{ bad: r.errors }">{{ num(r.errors) }}</td>
              <td>
                {{ usd(r.cost) }}
                <small v-if="r.priced !== r.n">({{ r.priced }}/{{ r.n }})</small>
              </td>
              <td>
                {{ secs(r.seconds) }}
                <small v-if="r.timed !== r.n">({{ r.timed }}/{{ r.n }})</small>
              </td>
              <td>{{ secs(r.p95) }}</td>
              <td>
                {{ num(r.tokens) }}
                <small v-if="r.tokenized !== r.n">({{ r.tokenized }}/{{ r.n }})</small>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </template>
    <template v-if="metricRows.length > 1">
      <div class="sectionbar">
        <h2>Differences by metric</h2>
        <div class="tools small muted">
          <i class="dot" :style="{ '--color': left.color }"></i>
          A higher
          <i class="dot" :style="{ '--color': right.color }"></i>
          B higher
        </div>
      </div>
      <div class="scroll">
        <table class="grid metric-breakdown">
          <thead>
            <tr>
              <th class="sticky left">Metric</th>
              <th title="Task means are paired separately for each metric">Shared tasks</th>
              <th>A mean</th>
              <th>B mean</th>
              <th>A − B</th>
              <template v-if="metricTasks.length <= 12">
                <th v-for="name in metricTasks" :key="name" class="by-task">
                  <button class="jump ellipsis" :title="name" @click="openPair(name)">
                    {{ name.match(/^\d+(?=[-_])/g)?.[0] || name }}
                  </button>
                </th>
              </template>
            </tr>
          </thead>
          <tbody>
            <tr v-for="r in metricRows" :key="r.key">
              <td class="sticky left">
                <button
                  class="jump ellipsis"
                  :title="'Compare ' + title(r.key)"
                  :class="{ good: r.key === metric }"
                  @click="focusMetric(r.key)"
                >
                  {{ title(r.key) }}
                </button>
              </td>
              <td>{{ r.values.size }} / {{ union.length }}</td>
              <td>{{ scoreFmt(r.a, r.key) }}</td>
              <td>{{ scoreFmt(r.b, r.key) }}</td>
              <td class="numeric">{{ deltaText(r.delta, r.key) }}</td>
              <template v-if="metricTasks.length <= 12">
                <td v-for="name in metricTasks" :key="name" class="heat by-task">
                  <button
                    v-if="r.values.has(name)"
                    class="cell"
                    :class="{ muted: !r.values.get(name).delta }"
                    :style="compareStyle(r.values.get(name).delta)"
                    :title="
                      [
                        name,
                        title(r.key),
                        'A ' + scoreFmt(r.values.get(name).a, r.key),
                        'B ' + scoreFmt(r.values.get(name).b, r.key),
                      ].join(' · ')
                    "
                    @click="openTrials({ task: name, systems: [left.id, right.id], trialMetric: r.key })"
                  >
                    {{ deltaText(r.values.get(name).delta, r.key) }}
                  </button>
                  <span class="muted" v-else>—</span>
                </td>
              </template>
            </tr>
          </tbody>
        </table>
      </div>
    </template>
  </template>
</template>

<style scoped>
.pairbar {
  flex-wrap: wrap;
  gap: 12px;
}
.pair,
.pick,
label {
  display: flex;
  align-items: center;
  gap: 10px;
  min-width: 0;
}
label {
  font-weight: 600;
}
.pair select {
  max-width: min(32vw, 360px);
  font-weight: 400;
}
.swap {
  font-size: 20px;
  padding: 0 6px;
  color: var(--muted);
}
.swap:hover {
  color: var(--accent);
}
.summary {
  display: grid;
  grid-template-columns: repeat(4, auto);
  gap: 18px 30px;
  padding: 22px 0;
  margin: 20px 0;
  border-block: 1px solid var(--rule);
}
.summary span {
  overflow-wrap: anywhere;
}
.summary span,
small,
.ticks {
  font-size: 12px;
  font-weight: 400;
  color: var(--muted);
}
.summary strong {
  display: block;
  font: 500 clamp(18px, 1.8vw, 26px) var(--mono);
  letter-spacing: -0.04em;
  margin-top: 6px;
}
.summary b {
  font-weight: inherit;
}
.summary small {
  font-size: 15px;
  letter-spacing: 0;
}
.row,
.score,
.task {
  cursor: pointer;
}
.task {
  vertical-align: middle;
  max-width: min(35vw, 395px);
}
.comparison .sticky {
  overflow: hidden;
  text-overflow: ellipsis;
}
.score,
.task {
  font: inherit;
  text-align: inherit;
}
.score:hover,
.task:hover {
  color: var(--accent);
  text-decoration: underline;
}
.comparison .axis {
  width: 24%;
  min-width: 200px;
  text-align: center;
}
.track {
  height: 12px;
  position: relative;
}
.track:before {
  content: '';
  position: absolute;
  left: 50%;
  top: -6px;
  bottom: -6px;
  border-left: 1px solid var(--rule);
}
.track i {
  position: absolute;
  height: 100%;
  top: 0;
  background: currentColor;
}
.ticks {
  position: relative;
  display: flex;
  justify-content: space-between;
}
.ticks span:nth-child(2) {
  position: absolute;
  left: 50%;
  transform: translateX(-50%);
}
tfoot td {
  font-weight: 600;
  border-top: 1px solid var(--strong);
}
.inspect td {
  background: var(--fill);
}
.pick {
  justify-content: flex-end;
  gap: 20px;
}
.pick select {
  width: clamp(210px, 30vw, 420px);
}
.resources {
  margin-top: 32px;
}
.metric-breakdown .sticky {
  max-width: min(36vw, 330px);
}
.metric-breakdown .by-task {
  text-align: center;
  min-width: 76px;
}
.metric-breakdown .by-task .ellipsis {
  max-width: 96px;
}
.metric-breakdown .cell {
  min-height: 33px;
  font-size: 13px;
  font-weight: 500;
}
@media (max-width: 850px) {
  .summary {
    grid-template-columns: repeat(2, 1fr);
    column-gap: 12px;
  }
  .summary strong {
    font-size: 16px;
  }
}
@media (max-width: 500px) {
  .pair {
    width: 100%;
    gap: 5px;
  }
  .pair label {
    flex: 1;
    gap: 5px;
  }
  .pair select {
    max-width: 100%;
    width: 100%;
    min-width: 0;
  }
  .summary strong {
    font-size: 14px;
  }
}
</style>
