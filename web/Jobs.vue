<script setup>
import { computed, ref } from 'vue';
import {
  s,
  go,
  plain,
  jobs,
  jobLabel,
  jobMap,
  byJob,
  sysMap,
  datasets,
  dataset,
  uniq,
  alpha,
  cmp,
  num,
  date,
  time,
  usd,
} from './store.js';
import { mean } from './analysis.js';

const selected = ref([]),
  expanded = ref(new Set());
const history = computed(() =>
  jobs.value.map((j) => {
    const rows = byJob.value.get(j.id) || [];
    const models = uniq(rows.map((t) => t.system))
      .map((id) => sysMap.value.get(id))
      .sort((a, b) => alpha(a.label, b.label));
    const sets = uniq(rows.map((t) => t.dataset)).sort(alpha);
    const sources = j.sources.map((id) => ({ id, label: jobLabel(jobMap.value.get(id)) }));
    const costs = rows.map((t) => t.cost).filter(Number.isFinite);
    const started = Date.parse(j.started),
      duration = (Date.parse(j.finished) - started) / 1000;
    const incomplete = j.expected != null && rows.length < j.expected;
    const status = incomplete ? 'Incomplete' : j.finished ? 'Finished' : j.started ? 'Open' : 'Undated';
    const mode = j.regrade ? 'Regrade' : 'Original';
    const label = jobLabel(j);
    const search = [
      label,
      j.name,
      j.id,
      status,
      mode,
      ...sets,
      ...sources.map((x) => x.label),
      ...models.flatMap((m) => [m.agent, m.model, m.label]),
    ]
      .join(' ')
      .toLowerCase();
    return {
      ...j,
      label,
      sets,
      models,
      sources,
      status,
      mode,
      search,
      start: Number.isFinite(started) ? started : null,
      duration: duration >= 0 ? duration : null,
      systems: models.length,
      trials: rows.length,
      errors: rows.filter((t) => t.error).length,
      priced: costs.length,
      avg: mean(costs),
      total: j.recordedCost ?? (costs.length ? costs.reduce((a, b) => a + b, 0) : null),
    };
  }),
);
const visible = computed(() => {
  const words = s.q.toLowerCase().trim().split(/\s+/);
  const key = s.order || 'start';
  return history.value
    .filter((j) => words.every((w) => j.search.includes(w)))
    .sort((a, b) => cmp(a[key], b[key], s.order ? s.desc : true) || alpha(a.label, b.label));
});
const picked = computed(() => history.value.filter((j) => selected.value.includes(j.id)));
const common = computed(
  () => picked.value[0]?.sets.filter((d) => picked.value.every((j) => j.sets.includes(d))) || [],
);
const selectable = computed(() => visible.value.filter((j) => j.trials).map((j) => j.id));
const checked = computed(() => selectable.value.filter((id) => selected.value.includes(id)).length);
function toggleAll(on) {
  const shown = selectable.value;
  selected.value = on
    ? uniq([...selected.value, ...shown])
    : selected.value.filter((id) => !shown.includes(id));
}
function explore(list, page, scope) {
  go({
    ...plain,
    page,
    jobs: list.map((j) => j.id),
    dataset: scope,
    versions: 'latest',
    systems: [],
    matched: false,
    left: '',
    right: '',
  });
}
const table = computed(() => [
  [
    'Job',
    'Job ID',
    'Dataset',
    'Started',
    'Finished',
    'Duration (s)',
    'Status',
    'Mode',
    'Source jobs',
    'Systems',
    'Trials',
    'Expected',
    'Errors',
    'Priced trials',
    'Mean cost (USD)',
    'Recorded total (USD)',
    'Cost basis',
  ],
  ...visible.value.map((j) => [
    j.label,
    j.id,
    j.sets.join(', '),
    j.started,
    j.finished,
    j.duration,
    j.status,
    j.mode,
    j.sources.map((x) => x.label).join(', '),
    j.models.map((m) => m.label).join(', '),
    j.trials,
    j.expected,
    j.errors,
    j.priced,
    j.avg,
    j.total,
    j.regrade ? 'Original execution' : 'This run',
  ]),
]);
defineExpose({ table });
</script>

<template>
  <div class="sectionbar history-bar">
    <div class="history-title">
      <h2>Jobs</h2>
      <span class="muted small">
        {{ s.q ? num(visible.length) + ' of ' : '' }}{{ num(history.length)
        }}{{ datasets.length > 1 ? ' · All datasets' : '' }}
      </span>
    </div>
    <div class="tools">
      <input
        class="field"
        type="search"
        aria-label="Search jobs, systems or datasets"
        placeholder="Find jobs or systems"
        :value="s.q"
        @input="go({ q: $event.target.value }, true)"
      />
      <button v-if="picked.length" class="link small" @click="selected = []">
        Clear {{ num(picked.length) }}
      </button>
      <Menu v-if="common.length > 1" text="Compare systems" v-slot="{ close }">
        <div class="legend">Shared datasets</div>
        <button
          class="option"
          v-for="d in common"
          :key="d"
          @click="
            close();
            explore(picked, 'Systems', d);
          "
        >
          {{ d }}
        </button>
      </Menu>
      <button v-else class="action" :disabled="!common.length" @click="explore(picked, 'Systems', common[0])">
        Compare systems
      </button>
    </div>
  </div>
  <p v-if="picked.length && !common.length" role="status" class="small bad">
    Select jobs with trials in the same dataset to compare systems.
  </p>
  <div v-if="!visible.length" class="blank">
    No jobs match your search.
    <button class="link" @click="go({ q: '' })">Clear search</button>
  </div>
  <div v-else class="scroll">
    <table class="grid history">
      <thead>
        <tr>
          <th class="pick">
            <input
              type="checkbox"
              aria-label="Select all visible jobs"
              :disabled="!selectable.length"
              :checked="!!checked && checked === selectable.length"
              :indeterminate="checked > 0 && checked < selectable.length"
              @change="toggleAll($event.target.checked)"
            />
          </th>
          <Head class="left sticky" k="label" :desc="false">Job</Head>
          <Head class="left" k="start" default-sort>Started</Head>
          <Head k="duration" tip="Wall time from job start to finish">Duration</Head>
          <Head class="left" k="mode" :desc="false">Mode</Head>
          <Head class="left" k="systems" tip="Number of distinct systems">Systems</Head>
          <Head k="trials">Trials</Head>
          <Head k="errors">Errors</Head>
          <Head k="avg" tip="Mean over trials with recorded costs">Cost / trial</Head>
          <Head k="total" tip="Harbor job total when available, otherwise the sum of known trial costs">
            Recorded total
          </Head>
        </tr>
      </thead>
      <tbody>
        <tr v-for="j in visible" :key="j.id" :class="{ chosen: selected.includes(j.id) }">
          <td class="pick">
            <input
              type="checkbox"
              v-model="selected"
              :value="j.id"
              :disabled="!j.trials"
              :aria-label="'Select ' + j.label"
            />
          </td>
          <td class="left sticky">
            <button class="job" :title="j.name" @click="go({ job: j.id })">{{ j.label }}</button>
            <span class="sub sets">{{ j.sets.join(' · ') || '—' }}</span>
          </td>
          <td class="left" :title="j.started">
            {{ date(j.started) }}
            <span class="sub">{{ j.status }}</span>
          </td>
          <td :title="j.finished ? 'Finished ' + date(j.finished) : ''">{{ time(j.duration) }}</td>
          <td class="left">
            {{ j.mode }}
            <template v-if="j.regrade">
              <button
                class="sub origin"
                v-for="source in j.sources"
                :key="source.id"
                :title="source.label"
                @click="go({ job: source.id })"
              >
                ↳ {{ source.label }}
              </button>
              <span v-if="!j.sources.length" class="sub">Source unavailable</span>
            </template>
          </td>
          <td class="left">
            <button
              v-for="m in j.models.slice(0, expanded.has(j.id) ? undefined : 2)"
              :key="m.id"
              class="system"
              :title="m.model + ' · ' + m.agent"
              @click="go({ profile: m.id })"
            >
              <i :style="{ background: m.color }"></i>
              {{ m.label }}
            </button>
            <button
              v-if="j.systems > 2"
              class="link small"
              :aria-expanded="expanded.has(j.id)"
              @click="expanded.has(j.id) ? expanded.delete(j.id) : expanded.add(j.id)"
            >
              {{ expanded.has(j.id) ? 'Show fewer' : '+' + num(j.systems - 2) + ' more' }}
            </button>
            <span v-if="!j.systems" class="muted">—</span>
          </td>
          <td>
            <Menu
              v-if="j.sets.length > 1"
              :text="num(j.trials)"
              plain
              label="View trials by dataset"
              v-slot="{ close }"
            >
              <div class="legend">View trials</div>
              <button
                class="option"
                v-for="d in j.sets"
                :key="d"
                @click="
                  close();
                  explore([j], 'Trials', d);
                "
              >
                {{ d }}
              </button>
            </Menu>
            <button v-else-if="j.trials" class="link" @click="explore([j], 'Trials', j.sets[0] || dataset)">
              {{ num(j.trials) }}
            </button>
            <span v-else>0</span>
            <span class="sub" v-if="j.expected != null && j.expected !== j.trials">
              of {{ num(j.expected) }}
            </span>
          </td>
          <td :class="j.errors ? 'bad' : 'muted'">{{ num(j.errors) }}</td>
          <td>
            {{ usd(j.avg) }}
            <span class="sub" v-if="j.priced < j.trials">{{ num(j.priced) }} priced</span>
          </td>
          <td>
            {{ usd(j.total, 2) }}
            <span v-if="j.regrade && j.total != null" class="sub">Carried over</span>
          </td>
        </tr>
      </tbody>
    </table>
  </div>
</template>

<style scoped>
.history-title {
  display: flex;
  align-items: center;
  gap: 9px;
}
.history-bar ~ p {
  margin-top: 12px;
}
.history-bar input {
  width: clamp(150px, 18vw, 250px);
}
.history td {
  vertical-align: top;
  padding-block: 14px;
}
.history .pick {
  width: 30px;
  padding-right: 2px;
}
.history .chosen td {
  background: color-mix(in srgb, var(--accent) 6%, var(--paper));
}
.job,
.system,
.origin {
  text-align: left;
  display: block;
  white-space: normal;
  overflow-wrap: anywhere;
  line-height: 1.45;
}
.job,
.sets {
  width: min(38vw, clamp(155px, 17vw, 310px));
  white-space: normal;
  overflow-wrap: anywhere;
}
.job {
  font-weight: 600;
}
.system,
.origin {
  max-width: clamp(145px, 15vw, 260px);
}
.system {
  font-size: 13px;
}
.system i {
  display: inline-block;
  width: 7px;
  height: 7px;
  border-radius: 50%;
  margin-right: 7px;
  vertical-align: 1px;
}
.sub {
  display: block;
  color: var(--muted);
  font-size: 12px;
  margin-top: 3px;
}
.origin {
  max-width: 135px;
}
.job:hover,
.origin:hover,
.system:hover {
  color: var(--accent);
  text-decoration: underline;
}
@media print {
  .history-bar .tools:last-child,
  .pick {
    display: none;
  }
}
</style>
