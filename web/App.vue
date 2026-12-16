<script setup>
import { computed, ref, onMounted, onUnmounted, watchEffect, watch, nextTick } from 'vue';
import {
  tabs,
  go,
  s,
  plain,
  dataset,
  datasets,
  jobs,
  availableJobs,
  jobLabel,
  options,
  keys,
  rewards,
  checks,
  metric,
  raw,
  ready,
  refresh,
  busy,
  failure,
  flash,
  selection,
  mixed,
  rows,
  systems,
  taskNames,
  sharedTasks,
  label,
  title,
  changeScope,
  loadLocal,
  saveLocal,
  blankOverlay,
  leaveTrial,
  trialMap,
  num,
  reportDate,
  date,
  metricsForTrials,
} from './store.js';
import { exportRows, exportReport } from './export.js';
import Systems from './Systems.vue';
import Compare from './Compare.vue';
import Matrix from './Matrix.vue';
import Trials from './Trials.vue';
import Jobs from './Jobs.vue';
import Detail from './Detail.vue';
import TrialPage from './TrialPage.vue';

const views = { Systems, Compare, Tasks: Matrix, Metrics: Matrix, Trials, Jobs };
const view = ref(),
  theme = ref(loadLocal('theme', 'light')),
  auto = ref(loadLocal('auto', true));
const scopes = { latest: 'Latest versions', original: 'Original runs', all: 'All versions' };
const custom = computed(
  () => s.systems.length || s.jobs.length || (!reportDate && s.versions !== 'latest') || s.matched,
);
const showMetric = computed(() => (s.page === 'Trials' ? metricsForTrials.value : metric.value));
const activeOverlay = computed(() => s.definition || s.profile || s.job);
const notices = computed(() => raw.value.warnings.filter((w) => !w.endsWith(' · no trial result yet')));
const pending = computed(() => jobs.value.filter((j) => !j.finished && j.expected > 0));
const counted = computed(() => new Set(rows.value.map((t) => t.job)).size);
const jobCount = computed(() => s.jobs.length || availableJobs.value.length);
const noVersion = computed(() => rows.value.some((t) => !t.digest));
const themeModes = ['light', 'dark', 'system'];
let origin;
watch(
  () => !!s.detail,
  (inspecting) => {
    if (inspecting) {
      origin = { page: s.page, y: history.state?.y ?? window.scrollY, trigger: document.activeElement };
    } else {
      const saved = origin;
      origin = undefined;
      nextTick(() => {
        if (s.detail) return;
        if (saved?.page === s.page && saved.trigger?.isConnected) {
          saved.trigger.focus({ preventScroll: true });
        }
        window.scrollTo(0, saved?.page === s.page ? saved.y : 0);
      });
    }
  },
  { immediate: true },
);
watchEffect(() => {
  document.documentElement.dataset.theme = theme.value;
  const heading = s.detail
    ? s.second
      ? 'Compare trials'
      : trialMap.value.get(s.detail)?.dir || 'Trial'
    : s.page;
  document.title = (dataset.value ? dataset.value + ' / ' : '') + heading + ' · Evals';
});
watch(theme, (v) => saveLocal('theme', v));
watch(auto, (v) => saveLocal('auto', v));
const jobSearch = ref(''),
  sysSearch = ref(''),
  keySearch = ref('');
function select(k, id) {
  const next = s[k].includes(id) ? s[k].filter((i) => i !== id) : [...s[k], id];
  changeScope({ [k]: next });
}
function reset() {
  changeScope({ jobs: [], systems: [], versions: reportDate ? s.versions : 'latest', matched: false });
}
function navigate(page) {
  if (s.detail && s.page === page) return leaveTrial();
  go({ page, ...plain });
}
function handleKey(e) {
  if (
    e.defaultPrevented ||
    e.metaKey ||
    e.ctrlKey ||
    e.altKey ||
    s.detail ||
    activeOverlay.value ||
    document.querySelector('.pop') ||
    e.target.matches('input,textarea,select')
  )
    return;
  if (e.key === '/' && s.page === 'Trials') {
    e.preventDefault();
    document.querySelector('#find-trial')?.focus();
  }
  if (e.key === 'Escape' && s.page === 'Trials') go({ ...plain });
}
let interval;
onMounted(() => {
  refresh(true);
  if (!reportDate)
    interval = setInterval(() => {
      if (auto.value && !document.hidden) refresh(true);
    }, 15000);
  window.addEventListener('keydown', handleKey);
});
onUnmounted(() => {
  clearInterval(interval);
  window.removeEventListener('keydown', handleKey);
});
const match = (v, q) => v.toLowerCase().includes(q.trim().toLowerCase());
</script>

<template>
  <header class="mast">
    <div class="wrap bar">
      <div class="identity">
        <button class="brand" @click="navigate('Systems')">
          <span
            class="brand-mark"
            role="img"
            aria-label="Abundance Decision Systems"
            title="Abundance Decision Systems"
          ></span>
          Evals
        </button>
        <span class="slash">/</span>
        <Menu v-if="datasets.length > 1" :text="dataset" label="Dataset" plain v-slot="{ close }">
          <button
            v-for="name in datasets"
            :key="name"
            class="option"
            :class="{ selected: dataset === name }"
            @click="
              changeScope({ dataset: name, jobs: [], versions: 'latest', metric: '' });
              close();
            "
          >
            {{ name }}
          </button>
        </Menu>
        <span v-else class="dataset">{{ dataset || 'Results' }}</span>
      </div>
      <nav aria-label="Results">
        <a
          v-for="tab in tabs"
          :key="tab"
          :aria-current="s.page === tab ? 'page' : null"
          :href="'#page=' + tab"
          @click.prevent="navigate(tab)"
        >
          {{ tab }}
        </a>
      </nav>
      <div class="tools">
        <span v-if="reportDate" class="muted small" :title="date(reportDate)">Snapshot</span>
        <button
          v-if="pending.length"
          class="progressLink small"
          @click="navigate('Jobs')"
          :title="pending.map((j) => jobLabel(j)).join(', ')"
        >
          {{ pending.length }} unfinished
        </button>
        <Menu
          v-if="notices.length"
          :text="notices.length + (notices.length === 1 ? ' notice' : ' notices')"
          plain
          class="warn"
          v-slot
        >
          <p class="notice" v-for="msg in notices.slice(0, 100)">{{ msg }}</p>
        </Menu>
        <Menu text="View" plain v-slot="{ close }">
          <button
            v-if="!reportDate"
            class="option"
            @click="
              refresh();
              close();
            "
          >
            {{ busy ? 'Refreshing…' : 'Refresh results' }}
          </button>
          <label v-if="!reportDate" class="option">
            <input type="checkbox" v-model="auto" />
            Refresh every 15 s
          </label>
          <div v-if="reportDate" class="note">Snapshot · {{ date(reportDate) }}</div>
          <div class="legend">Appearance</div>
          <button
            v-for="m in themeModes"
            class="option"
            :class="{ selected: theme === m }"
            @click="
              theme = m;
              close();
            "
          >
            {{ m[0].toUpperCase() + m.slice(1) }}
          </button>
        </Menu>
        <Menu v-if="!s.detail" text="Export" v-slot="{ close }">
          <template v-if="!reportDate && s.page === 'Systems' && rows.length">
            <button
              class="option report"
              @click="
                exportReport();
                close();
              "
            >
              Save interactive HTML
            </button>
            <div class="note">{{ num(rows.length) }} trial summaries · no traces or files</div>
          </template>
          <button
            class="option"
            @click="
              exportRows(view?.table, false);
              close();
            "
          >
            Download CSV
          </button>
          <button
            class="option"
            @click="
              exportRows(view?.table, true);
              close();
            "
          >
            Copy Markdown
          </button>
          <button
            class="option"
            @click="
              close();
              $nextTick(() => window.print());
            "
          >
            Print or save PDF
          </button>
        </Menu>
      </div>
    </div>
  </header>

  <main class="wrap">
    <div class="blank" v-if="failure">
      {{ failure }}
      <button class="link" @click="refresh()">Retry</button>
    </div>
    <div v-if="!ready && !failure" class="blank">Reading results…</div>
    <div v-else-if="ready && !raw.jobs.length" class="blank">
      No Harbor jobs found in this directory.
      <button class="link" @click="refresh()">Refresh</button>
    </div>
    <template v-else-if="ready">
      <TrialPage v-if="s.detail" />
      <!-- Keep the originating view mounted so selections, scroll and expanded comparisons survive. -->
      <div v-show="!s.detail" class="results-view">
        <div class="scope" v-if="s.page !== 'Jobs'">
          <div class="filters">
            <Menu
              :text="
                s.jobs.length === 1
                  ? availableJobs.find((j) => j.id === s.jobs[0])?.dir || '1 job'
                  : s.jobs.length
                    ? s.jobs.length + ' jobs'
                    : 'All jobs'
              "
              label="Filter jobs"
              :active="!!s.jobs.length"
              v-slot="{ close }"
            >
              <input
                v-if="availableJobs.length > 8"
                type="search"
                class="field"
                placeholder="Find jobs"
                v-model="jobSearch"
              />
              <button
                class="option"
                :class="{ selected: !s.jobs.length }"
                @click="
                  changeScope({ jobs: [] });
                  close();
                "
              >
                All jobs
              </button>
              <label
                v-for="j in availableJobs.filter((j) => match(jobLabel(j), jobSearch))"
                class="option"
                :key="j.id"
              >
                <input type="checkbox" :checked="s.jobs.includes(j.id)" @change="select('jobs', j.id)" />
                {{ jobLabel(j) }}
              </label>
              <button
                v-if="!reportDate"
                class="option stow"
                @click="
                  go({ page: 'Jobs' });
                  close();
                "
              >
                Job history
              </button>
            </Menu>
            <Menu
              v-if="!reportDate"
              :text="scopes[s.versions]"
              label="Task versions"
              :active="s.versions !== 'latest'"
              v-slot="{ close }"
            >
              <button
                v-for="(txt, k) in scopes"
                class="option"
                :class="{ selected: s.versions === k }"
                @click="
                  changeScope({ versions: k });
                  close();
                "
              >
                {{ txt }}
              </button>
              <div class="note">
                {{
                  s.versions === 'latest'
                    ? 'Newest recorded digest per task across selected jobs.'
                    : s.versions === 'original'
                      ? 'Only original trials with no regrade source.'
                      : 'Newest grade per attempt across all task versions.'
                }}
              </div>
              <div class="note">
                {{ num(selection.excluded) }} excluded by version
                <br />
                {{ num(selection.duplicates) }} duplicate grades excluded
              </div>
              <div v-if="noVersion" class="note warn">Some trials have no recorded task version.</div>
            </Menu>
            <Menu
              v-if="options.length > 1 || s.systems.length"
              :text="s.systems.length ? s.systems.length + ' selected' : 'All systems'"
              label="Filter systems"
              :active="!!s.systems.length"
              v-slot="{ close }"
            >
              <input
                v-if="options.length > 8"
                class="field"
                v-model="sysSearch"
                type="search"
                placeholder="Find systems"
              />
              <button
                class="option"
                :class="{ selected: !s.systems.length }"
                @click="
                  changeScope({ systems: [] });
                  close();
                "
              >
                All systems
              </button>
              <label v-for="m in options.filter((m) => match(m.label, sysSearch))" class="option" :key="m.id">
                <input
                  type="checkbox"
                  :checked="s.systems.includes(m.id)"
                  @change="select('systems', m.id)"
                />
                {{ m.label }}
              </label>
            </Menu>
            <span class="divide"></span>
            <Menu :text="title(showMetric)" label="Primary metric" v-slot="{ close }">
              <input
                v-if="keys.length > 10"
                class="field"
                v-model="keySearch"
                type="search"
                placeholder="Find metrics"
              />
              <template v-for="(list, group) in { Rewards: rewards, Assertions: checks }">
                <div v-if="list.length" class="legend">{{ group }}</div>
                <button
                  v-for="k in list.filter((k) => match(k, keySearch))"
                  class="option"
                  :class="{ selected: k === showMetric }"
                  @click="
                    changeScope({ metric: k });
                    keySearch = '';
                    close();
                  "
                >
                  {{ label(k) }}
                </button>
              </template>
              <div v-if="!keys.length" class="note">No numeric rewards.</div>
            </Menu>
            <Menu
              :text="
                (s.matched ? 'Shared · ' : '') +
                (s.page === 'Compare' ? 'Paired tasks' : s.weight === 'task' ? 'Task mean' : 'Trial mean') +
                (s.direction === 'min' ? ' ↓' : '')
              "
              plain
              label="Aggregation"
              v-slot
            >
              <div class="legend" v-if="s.page === 'Compare'">Equal weight per shared task</div>
              <template v-else>
                <div class="legend">Weighting</div>
                <button
                  v-for="(txt, k) in { task: 'Equal weight per task', trial: 'Equal weight per trial' }"
                  class="option"
                  :class="{ selected: s.weight === k }"
                  @click="go({ weight: k })"
                >
                  {{ txt }}
                </button>
              </template>
              <div class="legend">Optimization</div>
              <button
                v-for="(txt, k) in { max: 'Higher is better', min: 'Lower is better' }"
                class="option"
                :class="{ selected: s.direction === k }"
                @click="go({ direction: k, order: '' })"
              >
                {{ txt }}
              </button>
              <label class="option stow">
                <input type="checkbox" :checked="s.matched" @change="changeScope({ matched: !s.matched })" />
                Shared scored tasks ({{ sharedTasks.size }})
              </label>
              <div class="note">
                Valid scores only. Errors count when Harbor accepts the reward. Costs and timing use recorded
                trials.
              </div>
            </Menu>
            <button v-if="custom" class="link small" @click="reset">Reset</button>
          </div>
          <div class="tally">
            <span title="Jobs contributing trials after filtering versions and systems">
              {{ counted }} {{ counted !== jobCount ? 'of ' + jobCount : '' }}
              {{ jobCount === 1 ? 'job' : 'jobs' }}
            </span>
            <span>{{ num(systems.length) }} {{ systems.length === 1 ? 'system' : 'systems' }}</span>
            <span>{{ num(taskNames.length) }} {{ taskNames.length === 1 ? 'task' : 'tasks' }}</span>
            <span>{{ num(rows.length) }} {{ rows.length === 1 ? 'trial' : 'trials' }}</span>
          </div>
        </div>
        <div v-if="mixed && s.page !== 'Jobs'" class="banner">
          Multiple task versions are pooled.
          <button class="link" @click="changeScope({ versions: 'latest' })">Use latest versions</button>
        </div>
        <div
          v-if="!rows.length && s.page !== 'Jobs' && !(s.page === 'Tasks' && s.taskView === 'definitions')"
          class="blank"
        >
          No trials match this selection.
          <button class="link" @click="reset">Reset filters</button>
        </div>
        <component v-else ref="view" :is="views[s.page]" :key="s.page" />
      </div>
      <Detail v-if="activeOverlay" @close="go(blankOverlay, true)" />
    </template>
  </main>
  <div class="toast" v-if="flash" role="status">{{ flash }}</div>
</template>
