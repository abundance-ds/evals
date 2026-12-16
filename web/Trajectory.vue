<script setup>
import { computed, h, ref, watch } from 'vue';
import { num, usd } from './store.js';
import { prepareStep, matchesStep } from './trajectory.js';

const props = defineProps({ preview: { type: Object, required: true }, file: String });
const query = ref('');
const term = computed(() => query.value.trim().toLowerCase());
const steps = computed(() => props.preview.steps.map(prepareStep));
const shown = computed(() => steps.value.filter((s) => matchesStep(s, term.value)));
const longBlocks = computed(() =>
  shown.value.flatMap((s) => s.calls.flatMap((c) => c.blocks.filter((b) => b.long))),
);
const open = ref(new Set());
const allOpen = computed(() => longBlocks.value.every((b) => open.value.has(b)));
const toolbar = ref();
const transcript = ref();

function toggle(b) {
  if (open.value.has(b)) open.value.delete(b);
  else open.value.add(b);
}
function toggleAll() {
  const close = allOpen.value;
  for (const b of longBlocks.value) close ? open.value.delete(b) : open.value.add(b);
}
function jump(index) {
  const target = transcript.value.children[index];
  if (!target) return;
  const pane = target.closest('.pane');
  // Compared trials scroll independently. Keep the opposite pane in place.
  const independent = getComputedStyle(pane).overflowY === 'auto';
  const container = independent ? pane : window;
  const top = independent ? pane.getBoundingClientRect().top : 0;
  const bar = toolbar.value;
  const inset = parseFloat(getComputedStyle(bar).top) + bar.offsetHeight;
  container.scrollBy(0, target.getBoundingClientRect().top - top - inset);
}
function select(e) {
  if (e.target.value !== '') jump(Number(e.target.value));
  e.target.value = '';
}

watch(term, () => {
  // Start at the first match when filtering from deep in a long transcript.
  if (transcript.value.getBoundingClientRect().top < toolbar.value.getBoundingClientRect().bottom - 1)
    jump(0);
  open.value = new Set(
    longBlocks.value.filter((b) => term.value && b.text.toLowerCase().includes(term.value)),
  );
});

// Highlight the first hit in a field. Tool output is untrusted plain text.
function Hit({ text }) {
  const i = term.value ? text.toLowerCase().indexOf(term.value) : -1;
  if (i < 0) return text;
  const end = i + term.value.length;
  return [text.slice(0, i), h('mark', text.slice(i, end)), text.slice(end)];
}
</script>

<template>
  <div class="trajectory">
    <div class="controls" ref="toolbar">
      <input
        v-model="query"
        type="search"
        class="field"
        placeholder="Find a message, tool or result"
        aria-label="Search trajectory"
      />
      <span class="muted small" role="status" :title="file">
        {{ term ? shown.length + ' of ' : '' }}{{ steps.length }} {{ steps.length === 1 ? 'step' : 'steps' }}
      </span>
      <button class="link small" v-if="longBlocks.length" @click="toggleAll">
        {{ allOpen ? 'Collapse all' : 'Expand all' }}
      </button>
      <select v-if="shown.length > 1" class="field" aria-label="Jump to step" @change="select">
        <option value="">Jump to…</option>
        <option v-for="(step, i) in shown" :key="step.index" :value="i">{{ step.jumpLabel }}</option>
      </select>
    </div>
    <p v-if="preview.truncated" class="muted">Trajectory preview truncated.</p>
    <div ref="transcript">
      <article v-for="step in shown" :key="step.index" :aria-label="'Step ' + step.id">
        <header>
          <span class="index">{{ step.id }}</span>
          <h3><Hit :text="step.source || 'Step'" /></h3>
          <time v-if="step.time" :datetime="step.time" :title="step.time">{{ step.clock }}</time>
          <div class="usage">
            <span v-if="step.metrics.prompt_tokens">{{ num(+step.metrics.prompt_tokens) }} in</span>
            <span v-if="step.metrics.completion_tokens">{{ num(+step.metrics.completion_tokens) }} out</span>
            <span v-if="step.metrics.cost_usd" :title="'$' + step.metrics.cost_usd">
              {{ usd(+step.metrics.cost_usd, 4) }}
            </span>
          </div>
        </header>
        <p v-if="step.message" class="message"><Hit :text="step.message" /></p>
        <section v-for="(call, i) in step.calls" :key="i" class="tool">
          <div class="invocation">
            <strong :title="call.id"><Hit :text="call.name" /></strong>
            <code v-if="call.subject"><Hit :text="call.subject" /></code>
            <span v-if="call.options" class="muted small"><Hit :text="call.options" /></span>
          </div>
          <div
            v-for="(b, j) in call.blocks"
            :key="j"
            class="block"
            :class="[b.kind, { folded: b.long && !open.has(b) }]"
          >
            <pre><Hit :text="b.text"/></pre>
            <button v-if="b.long" class="link small" :aria-expanded="open.has(b)" @click="toggle(b)">
              {{ open.has(b) ? 'Show less' : 'Show all ' + b.size }}
            </button>
          </div>
        </section>
        <p v-if="step.limited" class="muted">Step truncated.</p>
      </article>
    </div>
    <p v-if="!shown.length" class="blank">
      No matching steps.
      <button class="link" @click="query = ''">Clear search</button>
    </p>
  </div>
</template>

<style scoped>
.controls {
  display: flex;
  align-items: center;
  gap: 10px 16px;
  flex-wrap: wrap;
  padding: 12px 0;
  position: sticky;
  top: calc(var(--evidence-top) + var(--tabs-height));
  z-index: 1;
  background: var(--paper);
  border-bottom: 1px solid var(--rule);
}
.controls input {
  flex: 1 1 144px;
  max-width: 330px;
  min-width: 0;
}
.controls select {
  width: 102px;
  text-overflow: ellipsis;
}
.controls button {
  margin-left: auto;
}
.controls span {
  white-space: nowrap;
}
article {
  padding: 17px 0 20px;
}
article + article {
  border-top: 1px solid var(--rule);
}
header,
.usage,
.invocation {
  display: flex;
  align-items: baseline;
  flex-wrap: wrap;
  column-gap: 12px;
  row-gap: 4px;
}
header,
.usage {
  color: var(--muted);
  font-size: 12px;
}
h3 {
  font-size: 15px;
  text-transform: capitalize;
  color: var(--ink);
  letter-spacing: 0;
}
.usage {
  margin-left: auto;
}
.index {
  font: 12px var(--mono);
  min-width: 2ch;
  text-align: right;
}
.message {
  margin-top: 9px;
  white-space: pre-wrap;
  max-width: 98ch;
  line-height: 1.55;
}
.tool {
  margin-top: 12px;
}
.tool + .tool {
  margin-top: 16px;
}
strong {
  color: var(--accent);
  font-weight: 610;
  font-size: 13px;
}
.invocation code {
  white-space: pre-wrap;
  font-size: 13px;
  flex: 0 1 auto;
  min-width: 0;
}
.block {
  padding: 8px 12px;
  margin-top: 6px;
  border-left: 2px solid var(--strong);
}
.block.result {
  background: var(--fill);
  border-left: none;
}
pre {
  white-space: pre-wrap;
  overflow-wrap: anywhere;
  tab-size: 4;
  margin: 0;
}
.folded pre {
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
}
.block button {
  display: block;
  margin-top: 6px;
}
.block:has(button):not(.folded) {
  display: flex;
  flex-direction: column-reverse;
}
.block:not(.folded) button {
  margin: 0 0 6px;
  align-self: start;
}
.trajectory :deep(mark) {
  color: inherit;
  background: color-mix(in srgb, var(--warn) 32%, var(--paper));
}
@container (width<540px) {
  .controls {
    gap: 8px 12px;
  }
  .controls input {
    flex-basis: 68%;
  }
  .controls button {
    margin-left: 0;
  }
  .controls select {
    margin-left: auto;
  }
  .usage,
  header {
    column-gap: 8px;
  }
  .usage {
    font-size: 11px;
  }
  .block {
    padding: 8px;
  }
}
@media print {
  .controls,
  .block button {
    display: none;
  }
  .folded pre {
    display: block;
    overflow: visible;
  }
}
</style>
