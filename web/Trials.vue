<script setup>
import { computed, ref, watch, nextTick, onMounted, onUnmounted } from 'vue';
import { value } from './analysis.js';
import {
  s,
  go,
  rows,
  trialRows,
  sysMap,
  systems,
  jobMap,
  jobLabel,
  taskNames,
  metricsForTrials,
  title,
  alpha,
  uniq,
  usd,
  num,
  date,
  hash,
  secs,
  totalTokens,
  scoreFmt,
  statusLabel,
  showTrial,
  routeHash,
  blankTrials,
  loadLocal,
  saveLocal,
} from './store.js';

const statuses = {
  ok: 'No errors',
  errors: 'Errors',
  scored: 'Scored',
  missing: 'Missing score',
  invalid: 'Invalid reward',
  pass: 'Score = 1',
  fail: 'Score = 0',
  unpriced: 'Missing cost',
};
const errors = computed(() => uniq(rows.value.map((t) => t.error).filter(Boolean)).sort(alpha));
const filtered = computed(() => s.task || s.system || s.q || s.status || s.trialMetric);
const metric = metricsForTrials;
const model = (t) => sysMap.value.get(t.system)?.label;
const score = (t) => value(t, metric.value);
const job = (t) => jobLabel(jobMap.value.get(t.job));
const columns = computed(() => [
  { k: 'task', name: 'Task', left: true },
  { k: 'system', name: 'System', left: true, get: model },
  { k: 'status', name: 'Status', left: true, get: statusLabel },
  {
    k: 'score',
    name: title(metric.value),
    get: score,
    fmt: (x) => scoreFmt(x, metric.value),
    tip: 'Valid scores only',
  },
  { k: 'cost', name: 'Cost', fmt: usd, tip: 'Recorded cost in USD' },
  { k: 'seconds', name: 'Time', fmt: secs, tip: 'Agent execution in seconds' },
  { k: 'tokens', name: 'Tokens', get: totalTokens, fmt: num, tip: 'Input + output' },
  { k: 'input', name: 'Input', fmt: num },
  { k: 'output', name: 'Output', fmt: num },
  { k: 'cache', name: 'Cached', fmt: num },
  { k: 'started', name: 'Started', fmt: date, tip: 'Trial start, local time' },
  { k: 'finished', name: 'Finished', fmt: date },
  { k: 'executed', name: 'Executed', fmt: date, tip: 'Original agent run, local time' },
  { k: 'job', name: 'Job', left: true, get: job },
  { k: 'digest', name: 'Version', left: true, fmt: hash },
  { k: 'dir', name: 'Trial', left: true },
]);
const standard = ['system', 'status', 'score', 'cost', 'seconds', 'tokens', 'started'];
const shown = ref(loadLocal('trialColumns', standard));
if (!Array.isArray(shown.value)) shown.value = standard;
const visible = computed(() => columns.value.filter((c) => c.k === 'task' || shown.value.includes(c.k)));
watch(shown, (keys) => {
  saveLocal('trialColumns', keys);
  if (s.order && s.order !== 'task' && !keys.includes(s.order)) go({ order: '' });
});
const cell = (t, c) => (c.get ? c.get(t) : t[c.k]);
function display(t, c) {
  const x = cell(t, c);
  return x == null ? '—' : c.fmt ? c.fmt(x) : x;
}
const table = computed(() => [
  [
    ...visible.value.map((c) => (c.k === 'seconds' ? 'Time (s)' : c.k === 'cost' ? 'Cost (USD)' : c.name)),
    'Trial ID',
  ],
  ...trialRows.value.map((t) => [...visible.value.map((c) => cell(t, c)), t.id]),
]);
defineExpose({ table });

const size = 50;
const count = computed(() => trialRows.value.length);
const start = computed(() =>
  Math.max(0, Math.min(Math.floor(s.offset / size), Math.ceil(count.value / size) - 1) * size),
);
const page = computed(() => trialRows.value.slice(start.value, start.value + size));
const selected = ref([]);
watch(rows, (list) => {
  selected.value = selected.value.filter((id) => list.some((t) => t.id === id));
});
const grid = ref();
function visit(event, id) {
  if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
  event.preventDefault();
  showTrial(id);
}
function jump(offset) {
  go({ offset });
  grid.value?.scrollIntoView({ block: 'start' });
}
function keydown(e) {
  if (
    e.defaultPrevented ||
    e.ctrlKey ||
    e.metaKey ||
    e.altKey ||
    s.detail ||
    s.job ||
    s.profile ||
    s.definition ||
    document.querySelector('.pop') ||
    e.target.matches('input,textarea,select')
  )
    return;
  const i = Array.from(grid.value?.querySelectorAll('.trial') || []).indexOf(e.target);
  if (!count.value || !['j', 'k'].includes(e.key)) return;
  e.preventDefault();
  const index =
    i === -1
      ? start.value
      : Math.max(0, Math.min(count.value - 1, start.value + i + (e.key === 'j' ? 1 : -1)));
  const offset = Math.floor(index / size) * size;
  if (offset !== start.value) go({ offset }, true);
  nextTick(() => grid.value?.querySelectorAll('.trial')[index - offset]?.focus());
}
onMounted(() => window.addEventListener('keydown', keydown));
onUnmounted(() => window.removeEventListener('keydown', keydown));
</script>

<template>
  <div class="sectionbar">
    <div class="tools">
      <h2>Trials</h2>
      <span class="muted small">
        {{ num(count) }}
        <template v-if="count !== rows.length">of {{ num(rows.length) }}</template>
      </span>
    </div>
    <div class="tools">
      <template v-if="selected.length">
        <button class="link small" @click="selected = []">Clear selection</button>
        <button class="action" :disabled="selected.length !== 2" @click="showTrial(...selected)">
          Compare {{ selected.length }}/2
        </button>
      </template>
      <Menu text="Columns" v-slot>
        <label v-for="c in columns.slice(1)" :key="c.k" class="option">
          <input type="checkbox" v-model="shown" :value="c.k" />
          {{ c.name }}
        </label>
        <button class="option stow" @click="shown = standard">Restore defaults</button>
      </Menu>
    </div>
  </div>
  <div class="tools query">
    <input
      class="field"
      id="find-trial"
      type="search"
      aria-label="Find trials"
      placeholder="Find trials, jobs or failed checks"
      :value="s.q"
      @input="go({ q: $event.target.value }, true)"
    />
    <select class="field" aria-label="Task" :value="s.task" @change="go({ task: $event.target.value })">
      <option value="">All tasks</option>
      <option v-for="name in taskNames" :key="name" :value="name">{{ name }}</option>
    </select>
    <select class="field" aria-label="System" :value="s.system" @change="go({ system: $event.target.value })">
      <option value="">All systems</option>
      <option v-for="m in systems" :key="m.id" :value="m.id">{{ m.label }}</option>
    </select>
    <select class="field" aria-label="Status" :value="s.status" @change="go({ status: $event.target.value })">
      <option value="">All statuses</option>
      <option v-for="(label, id) in statuses" :key="id" :value="id">{{ label }}</option>
      <optgroup v-if="errors.length" label="Error type">
        <option v-for="error in errors" :key="error" :value="error">{{ error }}</option>
      </optgroup>
    </select>
    <button v-if="filtered" class="link small" @click="go(blankTrials)">Reset filters</button>
  </div>
  <div v-if="!count" class="blank">No trials match these filters.</div>
  <template v-else>
    <div class="scroll" ref="grid">
      <table class="grid">
        <thead>
          <tr>
            <Head
              v-for="c in visible"
              :key="c.k"
              :k="c.k"
              :class="{ left: c.left, sticky: c.k === 'task' }"
              :default-sort="c.k === 'score'"
              :desc="!c.left && c.k !== 'score'"
              :tip="c.tip || c.name"
            >
              {{ c.name }}
            </Head>
          </tr>
        </thead>
        <tbody>
          <tr
            v-for="t in page"
            :key="t.id"
            :class="{ picked: selected.includes(t.id) }"
            @click="showTrial(t.id)"
          >
            <td class="left sticky">
              <span class="pick" @click.stop>
                <input
                  type="checkbox"
                  v-model="selected"
                  :value="t.id"
                  :disabled="selected.length === 2 && !selected.includes(t.id)"
                  :aria-label="'Compare ' + t.dir"
                  title="Select two trials to compare"
                />
              </span>
              <a
                class="trial"
                :href="routeHash({ ...s, detail: t.id, second: '' })"
                :title="t.dir"
                @click.stop="visit($event, t.id)"
              >
                <span>{{ t.task }}</span>
                <small>{{ (t.dir.includes('__') ? t.dir.split('__').at(-1) : t.id).slice(-8) }}</small>
              </a>
            </td>
            <td
              v-for="c in visible.slice(1)"
              :key="c.k"
              :class="{ left: c.left, bad: c.k === 'status' && t.error, score: c.k === 'score' }"
            >
              <span :title="String(cell(t, c) ?? '')">{{ display(t, c) }}</span>
            </td>
          </tr>
        </tbody>
      </table>
    </div>
    <div class="foot muted small">
      <span class="keys">
        <span>/ Search</span>
        <span>J K Move</span>
        <span>Enter Inspect</span>
      </span>
      <div class="tools" v-if="count > size">
        <span>{{ num(start + 1) }}–{{ num(start + page.length) }} of {{ num(count) }}</span>
        <button class="action" :disabled="!start" @click="jump(start - size)">Previous</button>
        <button class="action" :disabled="start + size >= count" @click="jump(start + size)">Next</button>
      </div>
    </div>
  </template>
</template>

<style scoped>
.keys {
  display: flex;
  gap: 18px;
}
.query {
  margin: 0 0 15px;
  flex-wrap: wrap;
}
.query select {
  max-width: min(24vw, 240px);
}
#find-trial {
  width: clamp(240px, 27vw, 360px);
  max-width: 100%;
}
.scroll {
  scroll-margin-top: 70px;
}
.grid tbody tr {
  cursor: pointer;
}
.grid .sticky {
  max-width: 34vw;
}
.grid td:not(.sticky) > span,
.trial span {
  display: inline-block;
  max-width: 26ch;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  vertical-align: middle;
}
.grid tr:focus-within > td,
.grid tr.picked > td {
  background: var(--tint);
}
.pick {
  display: inline-flex;
  vertical-align: middle;
  padding-right: 11px;
}
.pick input {
  margin: 0;
}
.trial {
  display: inline-flex;
  gap: 9px;
  align-items: baseline;
  vertical-align: middle;
  max-width: calc(100% - 28px);
  font-weight: 550;
  scroll-margin-block: 80px;
}
.trial:hover {
  color: var(--accent);
}
.trial small {
  color: var(--muted);
  font: 11px var(--mono);
}
.score {
  font-weight: 600;
}
.foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin: 15px 0;
}
.foot .tools {
  margin-left: auto;
}
@media (max-width: 700px) {
  #find-trial {
    width: 100%;
  }
  .query select {
    flex: 1;
    min-width: 0;
    max-width: 100%;
  }
  .grid .sticky {
    max-width: 43vw;
  }
  .trial small,
  .keys {
    display: none;
  }
}
@media print {
  .query,
  .foot,
  .pick {
    display: none;
  }
}
</style>
