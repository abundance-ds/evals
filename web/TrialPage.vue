<script setup>
import { computed, ref, onMounted, onUnmounted, watch } from 'vue';
import {
  s,
  go,
  leaveTrial,
  routeHash,
  blankDetail,
  trialMap,
  jobMap,
  sysMap,
  trialRows,
  jobLabel,
  reportDate,
  date,
  secs,
  usd,
  num,
  fmt,
  title,
  pct,
} from './store.js';
import Inspector from './Inspector.vue';

const trail = ref();
const trial = computed(() => trialMap.value.get(s.detail));
const pair = computed(() => [trial.value, trialMap.value.get(s.second)].filter(Boolean));
// Both panes offer the same tabs, even when only one trial has a file.
// Each trial keeps its own file selection, search and scroll position.
const kindsByTrial = ref(new Map());
const kinds = computed(() => new Set(pair.value.flatMap((t) => kindsByTrial.value.get(t.id) || [])));
const evidence = ref();
// Breadcrumbs and trial names can wrap. Keep the pinned transcript controls
// directly below them, even when two system names differ in height.
const measureBar = new ResizeObserver((entries) => {
  for (const { target } of entries) {
    const key = target.classList.contains('trailbar') ? '--bar-height' : '--identity-height';
    target.parentElement?.style.setProperty(key, target.offsetHeight + 'px');
  }
});
const vMeasure = {
  mounted: (el) => measureBar.observe(el),
  unmounted: (el) => measureBar.unobserve(el),
};
function selectTab(name) {
  const wasTrajectory = s.evidence === 'trajectory';
  go({ evidence: name }, true);
  if (s.second) {
    for (const pane of evidence.value.children) pane.scrollTop = 0;
  } else if (wasTrajectory) top();
}
const position = computed(() => trialRows.value.findIndex((t) => t.id === s.detail));
const parent = computed(() => routeHash({ ...s, ...blankDetail }));
const sharedName = computed(() => pair.value.every((t) => t.task === trial.value?.task));
const idOf = (t) => (t.dir?.includes('__') ? t.dir.split('__').at(-1) : t.dir || t.id);
function back(e) {
  if (e.ctrlKey || e.metaKey || e.altKey || e.shiftKey) return;
  e.preventDefault();
  leaveTrial();
}
function step(n) {
  if (position.value === -1 || s.second) return;
  const next = trialRows.value[position.value + n];
  if (next) go({ detail: next.id }, true);
}
function keydown(e) {
  if (
    e.defaultPrevented ||
    e.metaKey ||
    e.ctrlKey ||
    e.altKey ||
    s.job ||
    s.profile ||
    s.definition ||
    document.querySelector('.pop') ||
    e.target.matches('input,textarea,select')
  )
    return;
  if (e.key === 'Escape') {
    e.preventDefault();
    leaveTrial();
  } else if (!s.second && (e.key === 'ArrowLeft' || e.key === 'ArrowRight') && !e.target.closest('.sheet')) {
    e.preventDefault();
    step(e.key === 'ArrowLeft' ? -1 : 1);
  }
}
function top() {
  window.scrollTo(0, 0);
}
watch(() => [s.detail, s.second], top);
onMounted(() => {
  top();
  trail.value.focus({ preventScroll: true });
  window.addEventListener('keydown', keydown);
});
onUnmounted(() => {
  measureBar.disconnect();
  window.removeEventListener('keydown', keydown);
});
</script>
<template>
  <section
    class="trial-page"
    :class="{ double: !!s.second }"
    :aria-label="s.second ? 'Compare trials' : 'Trial'"
  >
    <div v-measure class="trailbar">
      <nav ref="trail" aria-label="Breadcrumb" tabindex="-1">
        <a class="link parent" :href="parent" :title="'Back to ' + s.page" @click="back">{{ s.page }}</a>
        <span class="slash" aria-hidden="true">/</span>
        <span class="taskname ellipsis" aria-current="page" :title="s.second ? undefined : trial?.dir">
          {{ trial && sharedName ? trial.task : s.second ? 'Trial comparison' : 'Trial' }}
        </span>
      </nav>
      <div v-if="trial && !s.second && position >= 0" class="tools">
        <button class="action" :disabled="position === 0" @click="step(-1)">Previous</button>
        <span class="muted small">{{ num(position + 1) }} of {{ num(trialRows.length) }}</span>
        <button class="action" :disabled="position === trialRows.length - 1" @click="step(1)">Next</button>
      </div>
      <button v-else-if="s.second && trial" class="action" @click="go({ second: '' }, true)">
        Single trial
      </button>
    </div>
    <div v-if="!trial" class="blank">This trial is unavailable.</div>
    <template v-else>
      <div v-if="s.second && pair.length === 1" class="banner">The second trial is unavailable.</div>
      <div ref="evidence" class="evidence">
        <article v-for="(t, i) in pair" :key="i" class="pane">
          <div v-measure class="idline">
            <h2>{{ sysMap.get(t.system)?.label }}</h2>
            <span v-if="!sharedName">{{ t.task }}</span>
            <button
              v-if="s.second"
              class="jump"
              :title="'Open ' + t.dir"
              @click="go({ detail: t.id, second: '' }, true)"
            >
              <code>{{ idOf(t) }}</code>
            </button>
          </div>
          <div class="ids">
            <button class="jump" :title="t.dir" @click="go({ job: t.job }, true)">
              {{ jobLabel(jobMap.get(t.job)) }}
            </button>
            <span v-if="t.regrade || t.source">Regrade</span>
            <button
              v-if="t.source && trialMap.has(t.source) && !s.second"
              class="link"
              @click="go({ second: t.source }, true)"
            >
              Compare original
            </button>
            <span v-if="t.error || !t.valid" class="bad">
              {{ t.error }} {{ t.valid ? '· Reward valid' : '· No valid reward' }}
            </span>
          </div>
          <dl class="facts">
            <div v-for="(n, k) in t.rewards" :key="k">
              <dt>{{ title(k) }}</dt>
              <dd>
                <b>{{ fmt(n) }}</b>
              </dd>
            </div>
            <div>
              <dt>Cost</dt>
              <dd>{{ usd(t.cost) }}</dd>
            </div>
            <div>
              <dt>Agent time</dt>
              <dd>{{ secs(t.seconds) }}</dd>
            </div>
            <div>
              <dt>Input</dt>
              <dd>{{ num(t.input) }}</dd>
            </div>
            <div>
              <dt>Output</dt>
              <dd>{{ num(t.output) }}</dd>
            </div>
            <div>
              <dt>Cached</dt>
              <dd>{{ num(t.cache) }}</dd>
            </div>
            <div>
              <dt>Executed</dt>
              <dd>{{ date(t.executed) }}</dd>
            </div>
          </dl>
          <Inspector
            v-if="!reportDate"
            :trial="t"
            :kinds="kinds"
            :selected-tab="s.evidence"
            @available="kindsByTrial.set(t.id, $event)"
            @select="selectTab"
          />
          <dl v-else class="facts checks">
            <div v-for="(n, k) in t.checks" :key="k">
              <dt>{{ k }}</dt>
              <dd>{{ pct(n) }}</dd>
            </div>
          </dl>
        </article>
      </div>
    </template>
  </section>
</template>

<style scoped>
.trial-page {
  --evidence-top: var(--bar-height, 57px);
}
.trailbar,
nav,
.idline,
.ids,
.facts {
  display: flex;
  align-items: center;
  gap: 12px;
}
.trailbar {
  position: sticky;
  top: 0;
  background: var(--paper);
  z-index: 3;
  justify-content: space-between;
  padding: 12px 0;
  border-bottom: 1px solid var(--rule);
  min-height: 57px;
  flex-wrap: wrap;
}
.trailbar nav {
  min-width: 0;
  outline: none;
}
.ids,
.facts dt,
.idline code {
  color: var(--muted);
}
.taskname {
  font-weight: 550;
}
.parent {
  flex-shrink: 0;
}
.evidence {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
}
.pane {
  min-width: 0;
  overflow-wrap: anywhere;
  padding-top: 24px;
}
.double .evidence {
  grid-template-columns: repeat(2, minmax(0, 1fr));
}
.double .pane:first-child {
  padding-right: clamp(16px, 2vw, 36px);
}
.pane + .pane {
  border-left: 1px solid var(--rule);
  padding-left: clamp(16px, 2vw, 36px);
}
.idline,
.ids {
  flex-wrap: wrap;
  gap: 5px 15px;
  align-items: baseline;
}
.ids {
  margin-top: 5px;
  font-size: 13px;
}
.ids button {
  text-align: left;
}
.facts {
  flex-wrap: wrap;
  align-items: baseline;
  margin: 20px 0 15px;
  gap: 12px clamp(18px, 3vw, 54px);
}
.facts dt {
  font-size: 12px;
}
.facts dd {
  margin: 2px 0 0;
  font-weight: 510;
  font-size: 15px;
}
.facts dd b {
  font-weight: 640;
}
.double .facts {
  gap: 12px 20px;
}
.checks {
  border-top: 1px solid var(--rule);
  padding-top: 18px;
}
@media (min-width: 861px) {
  .double .pane {
    --evidence-top: var(--identity-height, 0px);
    padding-top: 0;
    max-height: calc(100dvh - var(--bar-height, 57px));
    overflow: auto;
    scrollbar-width: thin;
  }
  .double .idline {
    padding-top: 16px;
  }
  .double .pane:has(.trajectory) .idline {
    position: sticky;
    top: 0;
    z-index: 2;
    padding-bottom: 6px;
    background: var(--paper);
  }
}
@media (max-width: 860px) {
  .double .evidence {
    grid-template-columns: minmax(0, 1fr);
  }
  .double .pane:first-child {
    padding-right: 0;
  }
  .pane + .pane {
    border-left: none;
    border-top: 2px solid var(--strong);
    padding-left: 0;
    margin-top: 12px;
  }
  .pane {
    padding-top: 16px;
  }
  .trailbar {
    gap: 8px;
  }
  .trailbar nav {
    gap: 8px;
  }
  .facts {
    margin: 15px 0;
    gap: 10px 21px;
  }
}
@media (max-width: 600px) {
  .trailbar nav {
    width: 100%;
    font-size: 13px;
  }
  .trailbar .tools {
    justify-content: space-between;
    width: 100%;
  }
  .facts dd {
    font-size: 14px;
  }
}
@media print {
  .trailbar {
    position: static;
  }
  .trailbar .tools,
  .trailbar button {
    display: none;
  }
  .double .pane {
    max-height: none;
    overflow: visible;
  }
}
</style>
