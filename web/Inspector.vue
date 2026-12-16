<script setup>
import { computed, ref, shallowRef, watch } from 'vue';
import Trajectory from './Trajectory.vue';

const props = defineProps({
  trial: { type: Object, required: true },
  kinds: { type: Set, required: true },
  selectedTab: String,
});
const emit = defineEmits(['available', 'select']);
const catalog = shallowRef(null);
const preview = shallowRef(null);
const key = ref('');
const query = ref('');
const failed = ref(false);
const raw = ref(false);
const labels = {
  verifier: 'Verifier',
  trajectory: 'Trajectory',
  artifacts: 'Artifacts',
  logs: 'Logs',
  settings: 'Settings',
};
const files = computed(() => catalog.value?.files || []);
const tabs = computed(() =>
  Object.keys(labels).filter((name) => name === 'settings' || props.kinds.has(name)),
);
const tab = computed(() => (tabs.value.includes(props.selectedTab) ? props.selectedTab : tabs.value[0]));
const choices = computed(() => files.value.filter((f) => f.kind === tab.value));
const selected = computed(() => choices.value.find((f) => f.key === key.value));
const preferred = [
  'reward-details.json',
  'test-stdout.txt',
  'reward.json',
  'reward.txt',
  'exception.txt',
  'trial.log',
  'trajectory.json',
];

function rank(f) {
  const name = f.name.split('/').at(-1);
  if (name === 'manifest.json') return 100;
  if (name.endsWith('.csv')) return 0;
  const i = preferred.indexOf(name);
  return i < 0 ? 50 : i;
}

watch([catalog, tab], () => {
  key.value = [...choices.value].sort((a, b) => rank(a) - rank(b))[0]?.key || '';
});

async function load(path, params, signal) {
  const response = await fetch('/api/' + path + '?' + new URLSearchParams(params), { signal });
  if (!response.ok) throw new Error();
  return response.json();
}

watch(
  () => props.trial.id,
  async (id, _, cleanup) => {
    const controller = new AbortController();
    cleanup(() => controller.abort());
    key.value = '';
    catalog.value = null;
    try {
      const data = await load('trial', { id }, controller.signal);
      if (controller.signal.aborted) return;
      catalog.value = data;
      emit('available', [...new Set(files.value.map((f) => f.kind))]);
    } catch {
      if (!controller.signal.aborted) catalog.value = { notice: 'Trial unavailable.' };
    }
  },
  { immediate: true },
);

watch(key, async (file, _, cleanup) => {
  preview.value = null;
  failed.value = raw.value = false;
  query.value = '';
  if (!file) return;
  const controller = new AbortController();
  cleanup(() => controller.abort());
  try {
    const data = await load('file', { id: props.trial.id, key: file }, controller.signal);
    if (!controller.signal.aborted) preview.value = data;
  } catch {
    if (!controller.signal.aborted) preview.value = { notice: 'File unavailable.' };
  }
});

const checks = computed(() => preview.value?.assertions || []);
const failures = computed(() => checks.value.filter((a) => a.verdict === 'fail').length);
const match = (value) => String(value).toLowerCase().includes(query.value.trim().toLowerCase());
const filtered = computed(() =>
  checks.value.filter((a) => (!failed.value || a.verdict === 'fail') && Object.values(a).some(match)),
);
const rows = computed(() => preview.value?.rows?.filter((row, i) => !i || row.some(match)));
const text = computed(() => {
  const body = preview.value?.text;
  return body && query.value.trim() ? body.split('\n').filter(match).join('\n') : body;
});

function size(bytes) {
  if (bytes < 1024) return bytes + ' B';
  return bytes < 1048576 ? (bytes / 1024).toFixed(1) + ' KiB' : (bytes / 1048576).toFixed(1) + ' MiB';
}
</script>

<template>
  <section class="inspector">
    <p v-if="!catalog" role="status">Loading trial…</p>
    <p v-else-if="catalog.notice" role="status">{{ catalog.notice }}</p>
    <template v-else>
      <nav aria-label="Trial evidence" :class="{ pinned: preview?.steps }">
        <button v-for="name in tabs" :key="name" :aria-pressed="name === tab" @click="emit('select', name)">
          {{ labels[name] }}
        </button>
      </nav>
      <p v-if="catalog.limited">File list truncated.</p>
      <template v-if="tab === 'settings'">
        <table v-if="Object.keys(catalog.settings).length" class="settings">
          <tbody>
            <tr v-for="(v, k) in catalog.settings" :key="k">
              <th scope="row">{{ k }}</th>
              <td>{{ v }}</td>
            </tr>
          </tbody>
        </table>
        <p v-else>No recorded settings.</p>
      </template>
      <p v-else-if="!selected" class="unavailable" role="status">
        No {{ labels[tab].toLowerCase() }} recorded for this trial.
      </p>
      <template v-else>
        <div v-if="!preview?.steps || choices.length > 1" class="bar">
          <select v-if="choices.length > 1" v-model="key" aria-label="Evidence file" :title="selected.name">
            <option v-for="f in choices" :key="f.key" :value="f.key">{{ f.name }}</option>
          </select>
          <code v-else>{{ selected.name }}</code>
          <small>{{ size(selected.bytes) }}</small>
        </div>
        <p v-if="!preview" role="status">Loading preview…</p>
        <p v-else-if="preview.notice" role="status">{{ preview.notice }}</p>
        <Trajectory v-else-if="preview.steps" :preview="preview" :file="selected.name" />
        <template v-else>
          <div class="bar filters">
            <input
              type="search"
              v-model="query"
              aria-label="Search preview"
              :placeholder="checks.length && !raw ? 'Search checks' : rows ? 'Filter rows' : 'Filter lines'"
            />
            <template v-if="checks.length">
              <template v-if="!raw">
                <small>{{ filtered.length }} / {{ checks.length }} checks</small>
                <button v-if="failures" :aria-pressed="failed" @click="failed = !failed">
                  {{ failures }} failed
                </button>
              </template>
              <button @click="raw = !raw">{{ raw ? 'Checks' : 'JSON' }}</button>
            </template>
            <small v-if="rows">{{ Math.max(0, rows.length - 1) }} rows</small>
          </div>
          <p v-if="preview.truncated">Preview truncated.</p>
          <template v-if="checks.length && !raw">
            <table v-if="filtered.length" class="checks">
              <thead>
                <tr>
                  <th>Check</th>
                  <th>Verdict</th>
                  <th>Detail</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="(a, i) in filtered" :key="i">
                  <td>
                    <b>{{ a.name.replaceAll('_', '_\u200b') }}</b>
                    <small>{{ a.group }}</small>
                  </td>
                  <td :class="{ bad: a.verdict === 'fail', good: a.verdict === 'pass' }">
                    {{ a.verdict || '—' }}
                  </td>
                  <td>
                    {{ a.detail || a.about }}
                    <small v-if="a.detail">{{ a.about }}</small>
                  </td>
                </tr>
              </tbody>
            </table>
            <p v-else>No matching checks.</p>
          </template>
          <div v-else-if="rows?.length" class="sheet" tabindex="0">
            <table>
              <thead>
                <tr>
                  <th v-for="(cell, j) in rows[0]" :key="j">{{ cell }}</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="(row, i) in rows.slice(1)" :key="i">
                  <td v-for="(cell, j) in row" :key="j">{{ cell }}</td>
                </tr>
              </tbody>
            </table>
          </div>
          <pre v-else-if="text">{{ text }}</pre>
          <p v-else>{{ query ? 'No matching lines.' : 'Empty file.' }}</p>
        </template>
      </template>
    </template>
  </section>
</template>

<style scoped>
.inspector {
  --tabs-height: 43px;
  container-type: inline-size;
  min-width: 0;
  font-variant-numeric: tabular-nums;
  overflow-wrap: anywhere;
  padding-bottom: 16px;
}
nav {
  display: flex;
  gap: 20px;
  overflow-x: auto;
  border-bottom: 1px solid var(--rule);
}
nav.pinned {
  position: sticky;
  top: var(--evidence-top);
  height: var(--tabs-height);
  background: var(--paper);
  z-index: 2;
}
nav button {
  padding: 10px 0;
  color: var(--muted);
  border-bottom: 2px solid transparent;
  font-weight: 550;
  font-size: 14px;
}
nav button[aria-pressed='true'] {
  border-color: var(--accent);
  color: var(--accent);
}
.bar {
  display: flex;
  align-items: center;
  gap: 10px;
  margin: 14px 0;
  min-width: 0;
}
.bar code,
.bar select,
.bar input {
  flex: 1;
  min-width: 0;
  text-overflow: ellipsis;
}
.bar code {
  font: 13px var(--mono);
}
.bar select,
.bar input,
.bar button {
  padding: 5px 9px;
  background: var(--paper);
  border: 1px solid var(--strong);
  border-radius: 4px;
  font-size: 13px;
  height: 32px;
}
.bar button[aria-pressed='true'] {
  color: var(--bad);
  border-color: currentColor;
}
.bar button:hover:not(:disabled),
nav button:hover {
  color: var(--accent);
}
.bar button:hover:not(:disabled) {
  background: var(--tint);
}
button:disabled {
  opacity: 0.35;
  cursor: default;
}
.filters {
  flex-wrap: wrap;
}
.filters input {
  max-width: 330px;
  flex-basis: 135px;
}
small,
p {
  color: var(--muted);
  font-size: 12px;
  font-weight: 400;
}
.bar small {
  white-space: nowrap;
}
p {
  margin: 16px 0;
  font-size: 14px;
}
table {
  border-collapse: collapse;
  text-align: left;
  font-size: 13px;
  width: 100%;
}
th,
td {
  padding: 8px 10px;
  border-bottom: 1px solid var(--rule);
  vertical-align: top;
}
th {
  color: var(--muted);
  font-weight: 550;
  font-size: 12px;
}
th:first-child,
td:first-child {
  padding-left: 0;
}
td small {
  display: block;
  margin-top: 1px;
}
tbody tr:hover {
  background: var(--fill);
}
.checks {
  table-layout: fixed;
}
.checks th:first-child {
  width: 32%;
}
.checks th:nth-child(2) {
  width: 80px;
}
.checks b,
.settings th {
  font: 12px var(--mono);
}
.bad,
.good {
  font-weight: 550;
  text-transform: capitalize;
}
.bad {
  color: var(--bad);
}
.good {
  color: var(--good);
}
.sheet {
  overflow: auto;
  max-height: 48vh;
}
.sheet table {
  width: max-content;
  min-width: 100%;
}
.sheet th {
  position: sticky;
  top: 0;
  background: var(--paper);
}
.sheet td,
.sheet th {
  min-width: 80px;
  max-width: 32ch;
  white-space: pre-wrap;
}
pre {
  white-space: pre-wrap;
  margin: 0;
  padding: 12px;
  background: var(--fill);
  font: 12px/1.55 var(--mono);
  overflow: auto;
  tab-size: 4;
}
@container (width >= 1020px) {
  .bar:has(+ .filters),
  .bar.filters {
    display: inline-flex;
    vertical-align: middle;
  }
  .bar:has(+ .filters) {
    width: calc(44% - 24px);
    margin-right: 24px;
  }
  .bar.filters {
    width: 56%;
  }
  .checks th:first-child {
    width: 25%;
  }
}
@container (width < 560px) {
  nav {
    gap: 13px;
  }
  nav button {
    font-size: 13px;
  }
  .checks th:nth-child(2) {
    width: 62px;
  }
  th,
  td {
    padding: 6px 5px;
  }
}
</style>
