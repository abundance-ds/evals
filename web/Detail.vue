<script setup>
import { computed, ref, onMounted, onUnmounted, watch } from 'vue';
import {
  s,
  go,
  sysMap,
  jobMap,
  defs,
  dataset,
  plain,
  jobLabel,
  blankOverlay,
  openTrials,
  date,
  secs,
  usd,
  fmt,
  scoreFmt,
  title,
  metric,
  raw,
  rename,
  aliases,
  notify,
  reportDate,
} from './store.js';
import { group, summarize } from './analysis.js';

const emit = defineEmits(['close']);
const dialog = ref();
const profile = computed(() => sysMap.value.get(s.profile));
const job = computed(() => jobMap.value.get(s.job));
const definition = computed(
  () =>
    defs.value.find((d) => d.task === s.definition && d.dataset === dataset.value) ||
    defs.value.find((d) => d.task === s.definition),
);
const caption = computed(() => (s.profile ? 'System' : s.job ? 'Job' : 'Task definition'));
const matching = computed(() =>
  raw.value.trials.filter((t) => (s.profile ? t.system === s.profile : t.job === s.job)),
);
const breakdown = computed(() =>
  [...group(matching.value, (t) => JSON.stringify([t.job, t.system, t.dataset]))].map(([, ts]) => {
    const t = ts[0];
    return { ...summarize(ts, metric.value, s.weight), job: t.job, dataset: t.dataset, system: t.system };
  }),
);
const alias = ref('');
watch(
  () => profile.value?.id,
  (id) => {
    if (id) alias.value = aliases.value[id] || '';
  },
  { immediate: true },
);
function save() {
  if (
    alias.value.trim() &&
    [...sysMap.value.values()].some((m) => m.id !== s.profile && m.label === alias.value.trim())
  ) {
    notify('That name is already in use');
    return;
  }
  rename(s.profile, alias.value);
  emit('close');
}
function browse(row) {
  go({
    ...plain,
    page: 'Trials',
    jobs: [row.job],
    dataset: row.dataset,
    versions: 'all',
    system: row.system,
    systems: [],
    matched: false,
  });
}
onMounted(() => {
  dialog.value.showModal();
  document.body.style.overflow = 'hidden';
});
onUnmounted(() => {
  document.body.style.overflow = '';
});
</script>
<template>
  <dialog
    ref="dialog"
    :aria-label="caption"
    @cancel.prevent="emit('close')"
    @click="
      (e) => {
        if (e.target === dialog) emit('close');
      }
    "
  >
    <div class="surface">
      <div class="top">
        <h2>{{ caption }}</h2>
        <button class="action" @click="emit('close')">Close</button>
      </div>
      <div v-if="profile || job" class="pane">
        <template v-if="profile">
          <h3>{{ profile.model }}</h3>
          <div class="facts">
            <div>
              <span>Agent</span>
              {{ profile.agent }}
            </div>
            <div v-if="profile.version">
              <span>Version</span>
              {{ profile.version }}
            </div>
            <div v-if="profile.effort">
              <span>Reasoning</span>
              {{ profile.effort }}
            </div>
            <div v-for="(v, k) in profile.settings">
              <span>{{ k.replaceAll('_', ' ') }}</span>
              {{ v }}
            </div>
          </div>
          <div v-for="skill in profile.skills" class="skill">
            <b>{{ skill.name }}</b>
            <code>{{ skill.digest }}</code>
          </div>
          <form v-if="!reportDate" class="tools rename" @submit.prevent="save">
            <input
              v-model="alias"
              maxlength="72"
              class="field"
              placeholder="Local display name"
              aria-label="Local display name"
            />
            <button class="action" type="submit">Save name</button>
            <button
              v-if="aliases[profile.id]"
              class="link"
              type="button"
              @click="
                alias = '';
                save();
              "
            >
              Reset name
            </button>
          </form>
        </template>
        <template v-else>
          <h3>{{ jobLabel(job) }}</h3>
          <div class="facts">
            <div v-if="job.name !== job.dir">
              <span>Job name</span>
              {{ job.name }}
            </div>
            <div>
              <span>Started</span>
              {{ date(job.started) }}
            </div>
            <div>
              <span>Finished</span>
              {{ date(job.finished) }}
            </div>
            <div v-if="job.harbor">
              <span>Harbor</span>
              {{ job.harbor }}
            </div>
            <div>
              <span>Mode</span>
              {{ job.regrade ? 'Regrade' : 'Original' }}
            </div>
          </div>
          <div v-for="id in job.sources">
            Source
            <button class="link" @click="go({ job: id })">{{ jobLabel(jobMap.get(id)) }}</button>
          </div>
        </template>
        <div class="sectionbar">
          <h3>{{ profile ? 'Job history' : 'Systems' }}</h3>
          <span class="muted small">{{ reportDate ? 'Snapshot' : 'All recorded grades' }}</span>
        </div>
        <div class="scroll">
          <table class="grid">
            <thead>
              <tr>
                <th class="left">{{ profile ? 'Job' : 'System' }}</th>
                <th>Dataset</th>
                <th>Trials</th>
                <th>Errors</th>
                <th>{{ title(metric) }}</th>
                <th>Cost / trial</th>
                <th>Time / trial</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="r in breakdown">
                <td class="left">
                  <button
                    class="jump"
                    @click="go({ ...blankOverlay, ...(profile ? { job: r.job } : { profile: r.system }) })"
                  >
                    {{ profile ? jobLabel(jobMap.get(r.job)) : sysMap.get(r.system)?.label }}
                  </button>
                </td>
                <td>{{ r.dataset }}</td>
                <td>
                  <button class="link" @click="browse(r)">{{ r.n }}</button>
                </td>
                <td>{{ r.errors }}</td>
                <td>{{ scoreFmt(r.score) }}</td>
                <td>{{ usd(r.cost) }}</td>
                <td>{{ secs(r.seconds) }}</td>
              </tr>
            </tbody>
          </table>
        </div>
        <template v-if="job && Object.keys(job.metrics).length">
          <div class="sectionbar"><h3>Recorded Harbor metrics</h3></div>
          <details v-for="(list, k) in job.metrics">
            <summary>{{ k }}</summary>
            <div class="facts" v-for="item in list">
              <div v-for="(v, n) in item">
                <span>{{ n }}</span>
                {{ v }}
              </div>
            </div>
          </details>
        </template>
      </div>
      <div class="pane" v-else-if="definition">
        <h3>{{ definition.task }}</h3>
        <div class="facts">
          <div v-for="(v, k) in definition.fields">
            <span>{{ k }}</span>
            {{ v }}
          </div>
        </div>
        <div v-for="prompt in definition.prompts">
          <div class="sectionbar">
            <h3>{{ prompt.step || 'Instruction' }}</h3>
            <span class="muted small">Current task files</span>
          </div>
          <pre>{{ prompt.text }}{{ prompt.truncated ? ' …' : '' }}</pre>
        </div>
        <button class="action" @click="openTrials({ task: definition.task })">View trials</button>
      </div>
      <div class="pane" v-else>Record unavailable.</div>
    </div>
  </dialog>
</template>
<style scoped>
dialog {
  border: 1px solid var(--strong);
  border-radius: 11px;
  width: min(890px, 96vw);
  max-width: 96vw;
  max-height: 94dvh;
  padding: 0;
  box-shadow: 0 12px 60px #0e222f26;
  background: var(--paper);
  color: var(--ink);
  overflow: hidden;
}
dialog::backdrop {
  background: rgba(15, 24, 36, 0.28);
}
.surface {
  max-height: 93dvh;
  display: flex;
  flex-direction: column;
  overflow: auto;
  overscroll-behavior: contain;
}
.top {
  display: flex;
  align-items: center;
  gap: 14px;
  flex-wrap: wrap;
  border-bottom: 1px solid var(--rule);
  padding: 13px 22px;
}
.top h2 {
  margin-right: auto;
}
.pane {
  padding: 21px 23px;
  min-width: 0;
  overflow: auto;
  overflow-wrap: anywhere;
  overscroll-behavior: contain;
}
.facts {
  display: flex;
  align-items: flex-start;
  gap: 13px 28px;
  flex-wrap: wrap;
  margin: 18px 0;
}
.facts span {
  display: block;
  color: var(--muted);
  font-size: 12px;
  margin-bottom: 3px;
}
.facts div {
  font-weight: 500;
  max-width: 100%;
}
.facts b {
  font-weight: 620;
}
summary {
  cursor: pointer;
  font-weight: 520;
  padding: 10px 0;
  border-top: 1px solid var(--rule);
}
pre {
  white-space: pre-wrap;
  background: var(--fill);
  padding: 16px;
  border-radius: 4px;
}
.skill {
  display: grid;
  gap: 4px;
}
.skill code {
  color: var(--muted);
}
.rename {
  margin: 20px 0;
}
.rename input {
  width: min(300px, 100%);
}
@media (max-width: 800px) {
  .top,
  .pane {
    padding: 14px;
  }
}
</style>
