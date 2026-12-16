<script setup>
import { computed, ref, onMounted, onUnmounted } from 'vue';
import { scaleLinear, scaleLog } from 'd3-scale';
import {
  systems,
  metric,
  s,
  go,
  title,
  direction,
  usd,
  secs,
  num,
  hover,
  scoreFmt,
  shortLabel,
  taskNames,
  sharedTasks,
  changeScope,
} from './store.js';
import { frontier } from './analysis.js';
const host = ref(),
  width = ref(560);
let observer;
onMounted(() => {
  observer = new ResizeObserver(([e]) => (width.value = Math.round(e.contentRect.width)));
  observer.observe(host.value);
});
onUnmounted(() => observer?.disconnect());
const axes = { cost: 'Cost / trial', seconds: 'Time / trial', tokens: 'Tokens / trial' };
const xKey = computed(() => {
  if (Object.hasOwn(axes, s.x)) return s.x;
  return Object.keys(axes).find((k) => systems.value.some((m) => m.score != null && m[k] != null)) || 'cost';
});
const ruler = document.createElement('canvas').getContext('2d');
const fontsReady = ref(false);
document.fonts.ready.then(() => {
  fontsReady.value = true;
});
const x = (m) => m[xKey.value],
  y = (m) => m.score;
const points = computed(() => systems.value.filter((m) => Number.isFinite(x(m)) && Number.isFinite(y(m))));
const efficient = computed(() => frontier(points.value, x, (m) => direction.value * y(m)));
const compact = (n) =>
  Math.abs(n) >= 1000000
    ? +(n / 1e6).toPrecision(3) + 'M'
    : Math.abs(n) >= 1000
      ? +(n / 1e3).toPrecision(3) + 'k'
      : Number(n.toPrecision(4));
function tick(v) {
  return xKey.value === 'cost' ? '$' + compact(v) : xKey.value === 'seconds' ? compact(v) + 's' : compact(v);
}
function read(m) {
  return xKey.value === 'cost' ? usd(x(m)) : xKey.value === 'seconds' ? secs(x(m)) : num(x(m));
}
const unequal = computed(() => points.value.some((m) => m.scoredTasks !== taskNames.value.length));
const partial = computed(() =>
  points.value.some((m) => m[{ cost: 'priced', seconds: 'timed', tokens: 'tokenized' }[xKey.value]] < m.n),
);
const chart = computed(() => {
  const w = Math.max(width.value, 240),
    h = width.value > 440 ? 314 : 272,
    l = 46,
    r = w - 23,
    b = h - 31,
    t = 22;
  const xs = points.value.map(x),
    ys = points.value.map(y);
  if (!xs.length) return { placed: [], log: false };
  const xmin = Math.min(...xs),
    xmax = Math.max(...xs),
    ymin = Math.min(...ys),
    ymax = Math.max(...ys);
  const log = xmin > 0 && xmax > xmin && (s.scale === 'log' || (s.scale === 'auto' && xmax / xmin > 9));
  const span = ymax - ymin || Math.abs(ymax) * 0.2 || 0.1;
  const unit = ymin >= 0 && ymax <= 1;
  const domain = unit
    ? [Math.max(0, ymin - 0.12 * span), Math.min(1, ymax + 0.12 * span)]
    : [ymin - 0.12 * span, ymax + 0.12 * span];
  const yScale = scaleLinear(domain, [b - 5, t]).nice(5);
  if (unit) yScale.domain([Math.max(0, yScale.domain()[0]), Math.min(1, yScale.domain()[1])]);
  const xspan = xmax - xmin || Math.abs(xmax) || 1;
  const xScale = log
    ? scaleLog([xmin / 1.35, xmax * 1.35], [l, r])
    : scaleLinear([Math.min(0, xmin - 0.04 * xspan), xmax + 0.08 * xspan], [l, r]).nice(w / 85);
  let prev = -Infinity;
  const logTicks = [];
  if (log) {
    for (
      let i = Math.floor(Math.log10(xScale.domain()[0]));
      i <= Math.ceil(Math.log10(xScale.domain()[1]));
      i++
    ) {
      for (const m of [1, 2, 5]) logTicks.push(m * 10 ** i);
    }
  }
  const xticks = (log ? logTicks : xScale.ticks(Math.max(3, Math.floor(w / 75)))).filter((v) => {
    if (v < xScale.domain()[0] || v > xScale.domain()[1]) return false;
    const pos = xScale(v);
    if (pos - prev < Math.max(51, String(tick(v)).length * 7.5)) return false;
    prev = pos;
    return true;
  });
  const yticks = yScale.ticks(5);
  const placed = points.value.map((m) => ({
    m,
    x: xScale(x(m)),
    y: yScale(y(m)),
    label: shortLabel(m),
    edge: efficient.value.includes(m),
  }));
  const zones = placed.map((p) => [p.x - 8, p.y - 8, p.x + 8, p.y + 8]);
  // Label rectangles must clear the polyline as well as neighboring observations.
  const path = efficient.value.map((m) => [xScale(x(m)), yScale(y(m))]);
  path.slice(1).forEach(([x1, y1], i) => {
    const [x0, y0] = path[i];
    const n = Math.ceil(Math.hypot(x1 - x0, y1 - y0) / 4);
    for (let j = 0; j < n; j++) {
      const px = x0 + ((x1 - x0) * j) / n,
        py = y0 + ((y1 - y0) * j) / n;
      zones.push([px - 1, py - 1, px + 1, py + 1]);
    }
  });
  if (ruler) ruler.font = '550 12.5px "Instrument Sans", sans-serif';
  for (const p of placed.slice(0, 40)) {
    const len = Math.max(
      22,
      fontsReady.value && ruler ? ruler.measureText(p.label).width + 2 : p.label.length * 6.7,
    );
    for (const [a, d] of [
      [11, 4],
      [-len - 10, 4],
      [-len / 2, -13],
      [-len / 2, 23],
      [9, -11],
      [-len - 9, -11],
      [9, 21],
      [-len - 9, 21],
      [0, -13],
      [-len, -13],
      [-len * 0.85, 24],
      [-len * 0.25, 24],
      [-len - 10, 15],
      [10, 15],
    ]) {
      const x0 = p.x + a,
        y0 = p.y + d;
      if (
        x0 < l - 2 ||
        x0 + len > w - 1 ||
        y0 < 13 ||
        y0 > b - 3 ||
        zones.some(([x1, y1, x2, y2]) => x0 < x2 && x0 + len > x1 && y0 - 13 < y2 && y0 + 4 > y1)
      )
        continue;
      zones.push([x0 - 3, y0 - 14, x0 + len + 3, y0 + 5]);
      p.offset = [a, d];
      break;
    }
  }
  return {
    w,
    h,
    l,
    r,
    t,
    b,
    xticks,
    yticks,
    xScale,
    yScale,
    log,
    placed,
    path: path.map((p) => p.join(',')).join(' '),
  };
});
const highlight = computed(() => chart.value.placed.find((p) => p.m.id === hover.value));
const tip = (p) =>
  [
    p.m.label,
    scoreFmt(p.m.score) + ' ' + metric.value,
    read(p.m),
    p.edge ? 'Pareto frontier' : 'Dominated',
  ].join(' · ');
</script>

<template>
  <section class="frontier">
    <div class="sectionbar">
      <h2>Pareto frontier</h2>
      <div class="tools">
        <Menu :text="axes[xKey]" plain label="Horizontal axis" v-slot="{ close }">
          <button
            v-for="(txt, k) in axes"
            class="option"
            :class="{ selected: xKey === k }"
            @click="
              go({ x: k });
              close();
            "
          >
            {{ txt }}
          </button>
        </Menu>
        <Menu :text="chart.log ? 'Log' : 'Linear'" plain label="Axis scale" v-slot="{ close }">
          <button
            v-for="(txt, k) in { auto: 'Automatic', linear: 'Linear', log: 'Logarithmic' }"
            class="option"
            :disabled="k === 'log' && points.some((m) => x(m) <= 0)"
            :class="{ selected: s.scale === k }"
            @click="
              go({ scale: k });
              close();
            "
          >
            {{ txt }}
          </button>
        </Menu>
      </div>
    </div>
    <div ref="host" class="canvas" @mouseleave="hover = ''">
      <div v-if="!points.length" class="blank">
        No paired values for {{ metric }} and {{ axes[xKey].toLowerCase() }}.
      </div>
      <template v-else>
        <div class="caption">
          <span>{{ title(metric) }} {{ direction === 1 ? '↑' : '↓' }}</span>
          <span v-if="highlight" class="focusRead">
            {{ highlight.m.label }} · {{ scoreFmt(highlight.m.score) }} · {{ read(highlight.m) }}
          </span>
          <button
            class="warn"
            v-else-if="unequal && sharedTasks.size"
            @click="changeScope({ matched: true })"
          >
            Unequal coverage · Match tasks
          </button>
          <span class="warn" v-else-if="unequal">Unequal task coverage</span>
          <span v-else>{{ efficient.length }} of {{ points.length }} on frontier</span>
        </div>
        <svg
          :width="width"
          :height="chart.h"
          role="img"
          :aria-label="title(metric) + ' versus ' + axes[xKey]"
        >
          <g v-for="v in chart.yticks" :transform="'translate(0,' + chart.yScale(v) + ')'">
            <line :x1="chart.l" :x2="chart.r" stroke="var(--rule)" stroke-dasharray="3 4" />
            <text :x="chart.l - 10" y="4" text-anchor="end">{{ compact(v) }}</text>
          </g>
          <line :x1="chart.l" :x2="chart.r" :y1="chart.b" :y2="chart.b" stroke="var(--strong)" />
          <g v-for="v in chart.xticks" :transform="'translate(' + chart.xScale(v) + ',' + chart.b + ')'">
            <line y2="5" stroke="var(--strong)" />
            <text y="22" text-anchor="middle">{{ tick(v) }}</text>
          </g>
          <polyline
            :points="chart.path"
            fill="none"
            stroke="var(--accent)"
            stroke-width="1.7"
            stroke-linejoin="round"
          />
          <g
            v-for="p in chart.placed"
            :key="p.m.id"
            :transform="'translate(' + p.x + ',' + p.y + ')'"
            class="point"
            tabindex="0"
            role="button"
            :aria-label="tip(p)"
            @focus="hover = p.m.id"
            @blur="hover = ''"
            @keydown.enter="go({ profile: p.m.id })"
            @keydown.space.prevent="go({ profile: p.m.id })"
            @mouseleave="hover = ''"
            :class="{ dimmed: hover && hover !== p.m.id }"
            @mouseenter="hover = p.m.id"
            @click="go({ profile: p.m.id })"
          >
            <title>{{ tip(p) }}</title>
            <circle r="13" fill="transparent" />
            <circle v-if="hover === p.m.id" r="10" :fill="p.m.color" opacity=".18" />
            <circle v-if="p.edge" r="5.6" :fill="p.m.color" stroke="var(--paper)" stroke-width="1.5" />
            <rect v-else x="-4" y="-4" width="8" height="8" transform="rotate(45)" :fill="p.m.color" />
            <text v-if="p.offset" class="direct" :x="p.offset[0]" :y="p.offset[1]">{{ p.label }}</text>
          </g>
        </svg>
        <div class="caption" v-if="points.length !== systems.length || partial">
          <span v-if="partial">Partial resource data</span>
          <span v-if="points.length !== systems.length">
            {{ systems.length - points.length }} without paired values
          </span>
        </div>
      </template>
    </div>
  </section>
</template>
<style scoped>
.frontier {
  min-width: 0;
}
.canvas {
  position: relative;
}
.canvas svg {
  display: block;
  max-width: 100%;
  overflow: visible;
}
.canvas text {
  fill: var(--muted);
  font: 12px var(--font);
  font-variant-numeric: tabular-nums;
}
.canvas .direct {
  fill: var(--ink);
  font-weight: 550;
  font-size: 12.5px;
  paint-order: stroke;
  stroke-width: 3px;
  stroke: var(--paper);
}
.point {
  cursor: pointer;
}
.point.dimmed {
  opacity: 0.5;
}
.caption > span:first-child {
  max-width: 48%;
  overflow: hidden;
  text-overflow: ellipsis;
}
.caption {
  display: flex;
  justify-content: space-between;
  font-size: 12px;
  color: var(--muted);
  gap: 12px;
  line-height: 20px;
  white-space: nowrap;
}
.focusRead {
  color: var(--ink);
  text-overflow: ellipsis;
  overflow: hidden;
}
</style>
