<script setup>
import { computed } from 'vue';
import { s, go, metric, keys, label, title } from './store.js';
import { group } from './analysis.js';
const props = defineProps({ entries: { type: Array, required: true } });
const sections = computed(() => [...group(props.entries, (m) => m.section)]);
const selected = computed(
  () => props.entries.find((m) => m.key === (s.criterion || metric.value)) || props.entries[0],
);
const choose = (criterion) => go({ criterion });
const scoreKey = computed(() => (keys.value.includes(selected.value?.key) ? selected.value.key : null));
const abbreviated = (item) => item.short && item.key.startsWith('check:');
const itemCode = computed(() => {
  const item = selected.value;
  if (item.title === label(item.key)) return '';
  if (abbreviated(item)) return label(item.key);
  return item.key.startsWith('check:') ? '' : title(item.key);
});
function rank() {
  go({
    page: 'Systems',
    metric: scoreKey.value,
    direction: scoreKey.value === metric.value ? s.direction : 'max',
  });
}
</script>

<template>
  <div v-if="!selected" class="blank">
    No matching definitions.
    <button class="link" @click="go({ q: '' })">Clear search</button>
  </div>
  <div v-else class="guide">
    <nav aria-label="Metric definitions">
      <section v-for="[section, items] in sections" :key="section">
        <h3>{{ section }}</h3>
        <button
          v-for="item in items"
          :key="item.key"
          :aria-current="selected.key === item.key ? 'page' : null"
          :title="item.title"
          @click="choose(item.key)"
        >
          <template v-if="abbreviated(item)">
            <span class="abbr">{{ label(item.key) }}</span>
            {{ item.short }}
          </template>
          <template v-else>{{ item.title }}</template>
        </button>
      </section>
    </nav>
    <select aria-label="Definition" class="field" :value="selected.key" @change="choose($event.target.value)">
      <optgroup v-for="[section, items] in sections" :key="section" :label="section">
        <option v-for="item in items" :key="item.key" :value="item.key">
          {{ abbreviated(item) ? label(item.key) + ' · ' + item.short : item.title }}
        </option>
      </optgroup>
    </select>
    <article :key="selected.key">
      <div class="titlebar">
        <h2>
          <span v-if="itemCode" class="code">{{ itemCode }}</span>
          {{ selected.title }}
        </h2>
        <button v-if="scoreKey" class="small link" @click="rank">Rank systems</button>
      </div>
      <p class="intro">{{ selected.description }}</p>
      <p v-for="text in selected.other" class="intro">{{ text }}</p>
      <div
        v-if="selected.criteria?.length || selected.tiers"
        class="rubric"
        :class="{ both: selected.criteria?.length && selected.tiers }"
      >
        <section v-if="selected.criteria?.length">
          <h3>What to check</h3>
          <ol>
            <li v-for="(text, i) in selected.criteria" :key="i">{{ text }}</li>
          </ol>
        </section>
        <section v-if="selected.tiers">
          <h3>Rating</h3>
          <dl>
            <div v-for="(text, tier) in selected.tiers" :key="tier">
              <dt>{{ tier }}</dt>
              <dd>{{ text }}</dd>
            </div>
          </dl>
        </section>
      </div>
      <p class="note-text" v-if="selected.note">{{ selected.note }}</p>
      <section class="scoring" v-if="selected.scoring">
        <h3>How the verifier scores it</h3>
        <p>{{ selected.scoring }}</p>
      </section>
      <footer v-if="selected.source" class="small muted">
        <template v-if="!itemCode && selected.title !== label(selected.key)">
          {{ label(selected.key) }} ·
        </template>
        {{ selected.source }}
      </footer>
    </article>
  </div>
</template>

<style scoped>
.guide {
  display: grid;
  grid-template-columns: clamp(225px, 20vw, 292px) minmax(0, 1fr);
  column-gap: clamp(26px, 4vw, 70px);
  border-top: 1px solid var(--rule);
}
nav {
  border-right: 1px solid var(--rule);
  padding: 16px 21px 0 0;
}
nav section + section {
  margin-top: 16px;
}
nav h3 {
  margin: 0 0 5px 10px;
  color: var(--muted);
  font-size: 12px;
  letter-spacing: 0;
  font-weight: 510;
}
nav button {
  display: flex;
  align-items: baseline;
  width: 100%;
  border-radius: 4px;
  padding: 6px 10px;
  text-align: left;
  font-size: 13.5px;
  line-height: 1.35;
  overflow-wrap: anywhere;
}
nav button:hover {
  background: var(--fill);
}
nav button[aria-current] {
  background: var(--tint);
  color: var(--accent);
  font-weight: 610;
}
.abbr {
  display: inline-block;
  min-width: 42px;
  font-weight: 600;
}
select {
  display: none;
}
article {
  min-width: 0;
  max-width: 950px;
  padding: 23px 0 20px;
  overflow-wrap: anywhere;
}
@media screen and (min-width: 761px) {
  article {
    align-self: start;
    position: sticky;
    top: 0;
  }
}
.titlebar {
  display: flex;
  align-items: baseline;
  gap: 12px 24px;
  flex-wrap: wrap;
  justify-content: space-between;
}
article h2 {
  font-size: 24px;
}
.code {
  display: inline-block;
  margin-right: 12px;
  color: var(--accent);
}
article p,
ol,
dl {
  font-size: 15px;
  line-height: 1.57;
  max-width: 78ch;
  margin: 0;
}
article p {
  margin-top: 9px;
}
article .intro {
  font-size: 16px;
  margin-top: 12px;
}
.rubric {
  margin-top: 27px;
}
.rubric.both {
  display: grid;
  grid-template-columns: 1.05fr 1fr;
  gap: clamp(26px, 3.8vw, 60px);
}
ol,
dl {
  margin-top: 11px;
}
ol {
  padding-left: 20px;
}
li {
  padding-left: 4px;
}
li + li {
  margin-top: 9px;
}
li::marker {
  font-size: 13px;
  color: var(--muted);
  font-variant-numeric: tabular-nums;
}
dl div {
  display: grid;
  grid-template-columns: 84px 1fr;
  gap: 7px;
  padding: 9px 0;
  border-bottom: 1px solid var(--rule);
}
dl div:first-child {
  padding-top: 0;
}
dt {
  font-weight: 590;
}
dd {
  margin: 0;
}
.note-text {
  margin-top: 18px;
  color: var(--muted);
  font-size: 14px;
}
.scoring {
  padding-top: 20px;
  margin-top: 24px;
  border-top: 1px solid var(--rule);
}
footer {
  margin-top: 27px;
}
@media (max-width: 1100px) {
  .rubric.both {
    grid-template-columns: 1fr;
  }
}
@media (max-width: 760px) {
  nav {
    display: none;
  }
  .guide {
    display: block;
  }
  select {
    display: block;
    width: 100%;
    margin-top: 14px;
  }
  article {
    padding-top: 18px;
  }
  article h2 {
    font-size: 20px;
  }
  article p,
  article .intro,
  ol,
  dl {
    font-size: 14px;
  }
}
@media print {
  nav,
  select,
  .titlebar button {
    display: none;
  }
  .guide {
    display: block;
  }
}
</style>
