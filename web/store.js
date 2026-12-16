import { computed, ref, shallowRef, reactive } from 'vue';
import { selectTrials, summarize, group, taskKey, value, mean, firstExecutions } from './analysis.js';

const reportNode = document.querySelector('#report-data');
const report = reportNode ? JSON.parse(reportNode.textContent) : null;
export const reportDate = report?.created;
export const tabs = ['Systems', 'Compare', 'Tasks', 'Metrics', 'Trials', ...(report ? [] : ['Jobs'])];
const defaults = {
  page: 'Systems',
  dataset: '',
  jobs: [],
  versions: 'latest',
  metric: '',
  weight: 'task',
  systems: [],
  task: '',
  system: '',
  status: '',
  q: '',
  order: '',
  desc: false,
  offset: 0,
  x: '',
  scale: 'auto',
  direction: 'max',
  left: '',
  right: '',
  measure: 'score',
  detail: '',
  second: '',
  evidence: '',
  profile: '',
  definition: '',
  job: '',
  taskView: 'scores',
  metricView: 'scores',
  criterion: '',
  trialMetric: '',
  layout: 'score',
  matched: false,
  ...report?.view,
};
function readUrl() {
  const p = new URLSearchParams(location.hash.slice(1)),
    next = { ...defaults };
  for (const [k, v] of Object.entries(defaults)) {
    if (!p.has(k)) continue;
    next[k] = Array.isArray(v)
      ? p.getAll(k)
      : typeof v === 'boolean'
        ? p.get(k) === '1'
        : typeof v === 'number'
          ? Math.max(0, Number.parseInt(p.get(k), 10) || 0)
          : p.get(k);
  }
  if (!tabs.includes(next.page)) next.page = 'Systems';
  if (!['latest', 'all', 'original'].includes(next.versions)) next.versions = 'latest';
  return next;
}
export const s = reactive(readUrl());
export const blankOverlay = { profile: '', definition: '', job: '' };
export const blankDetail = { detail: '', second: '', evidence: '', ...blankOverlay };
export const blankTrials = { task: '', system: '', status: '', q: '', offset: 0, trialMetric: '' };
export const plain = { ...blankDetail, ...blankTrials, order: '', desc: false };
export function routeHash(state) {
  const p = new URLSearchParams();
  for (const [k, v] of Object.entries(state)) {
    if (Array.isArray(v)) v.forEach((item) => p.append(k, item));
    else if (v !== defaults[k]) p.set(k, v === true ? '1' : v);
  }
  return '#' + p.toString();
}
export function go(patch, replace = false) {
  const wasTrial = !!s.detail;
  if (patch.page && patch.page !== s.page) patch = { ...plain, ...patch };
  if (
    Object.keys(patch).some((k) =>
      ['status', 'system', 'task', 'q', 'jobs', 'metric', 'systems', 'matched', 'versions', 'order'].includes(
        k,
      ),
    )
  )
    s.offset = 0;
  Object.assign(s, patch);
  const path = routeHash(s);
  if (path !== location.hash) {
    // Keep an entire inspection session one history entry away from its source.
    const state = !s.detail ? null : wasTrial ? history.state : { trialOrigin: s.page, y: window.scrollY };
    history[replace || (wasTrial && s.detail) ? 'replaceState' : 'pushState'](state, '', path);
  }
  if (patch.page) {
    hover.value = '';
    window.scrollTo(0, 0);
  }
}
window.addEventListener('popstate', () => Object.assign(s, readUrl()));
export const raw = shallowRef({ jobs: [], systems: [], trials: [], warnings: [] });
export const defs = shallowRef([]);
export const ready = ref(false),
  busy = ref(false),
  failure = ref(''),
  hover = ref(''),
  flash = ref('');
let timer;
export function notify(str) {
  flash.value = str;
  clearTimeout(timer);
  timer = setTimeout(() => (flash.value = ''), 2400);
}
const tags = new Map();
async function loadView(path, target) {
  const headers = tags.has(path) ? { 'If-None-Match': tags.get(path) } : {};
  const response = await fetch(path, { headers });
  if (response.status === 304) return;
  if (!response.ok) throw Error();
  target.value = await response.json();
  const tag = response.headers.get('etag');
  if (tag) tags.set(path, tag);
  else tags.delete(path);
}
export async function refresh(quiet = false) {
  if (report) {
    raw.value = report.results;
    ready.value = true;
    return;
  }
  if (busy.value) return;
  busy.value = true;
  try {
    await Promise.all([loadView('/api/results', raw), loadView('/api/tasks', defs)]);
    if (!ready.value && !s.dataset && datasets.value.length > 1) go({ dataset: dataset.value }, true);
    ready.value = true;
    failure.value = '';
    if (!quiet) notify('Results refreshed');
  } catch {
    failure.value = 'Results unavailable. Check the local server and retry.';
  } finally {
    busy.value = false;
  }
}
export const uniq = (values) => [...new Set(values)];
export const alpha = (a, b) => a.localeCompare(b, undefined, { numeric: true, sensitivity: 'base' });
export const datasets = computed(() => uniq(raw.value.trials.map((t) => t.dataset)).sort(alpha));
export const dataset = computed(() => s.dataset || datasets.value[0] || '');
export const jobs = computed(() =>
  [...raw.value.jobs].sort((a, b) => (b.started || '').localeCompare(a.started || '')),
);
export const jobMap = computed(() => new Map(jobs.value.map((j) => [j.id, j])));
export const trialMap = computed(() => new Map(raw.value.trials.map((t) => [t.id, t])));
export const jobLabel = (j) => j?.dir || j?.name || '—';
export const byJob = computed(() => group(raw.value.trials, (t) => t.job));
export const availableJobs = computed(() =>
  jobs.value.filter((j) => {
    const tr = byJob.value.get(j.id);
    return !tr?.length || tr.some((t) => t.dataset === dataset.value);
  }),
);
export const selection = computed(() =>
  selectTrials(raw.value.trials, jobs.value, {
    dataset: dataset.value || null,
    jobIds: s.jobs,
    versions: s.versions,
  }),
);
const base = computed(() => selection.value.rows);
export const mixed = computed(() =>
  [...group(base.value, taskKey).values()].some((ts) => new Set(ts.map((t) => t.digest)).size > 1),
);
export const palette = [
  '#007c72',
  '#4963b5',
  '#b46228',
  '#9163a9',
  '#a84764',
  '#47743d',
  '#4587aa',
  '#9c8221',
  '#51616f',
  '#b4523e',
];
export const aliases = ref(report?.labels || loadLocal('aliases', {}));
export function rename(id, value) {
  const name = value.trim();
  if (name) aliases.value[id] = name;
  else delete aliases.value[id];
  if (!report) saveLocal('aliases', aliases.value);
}
const short = (x) => (x || '').split('/').pop();
// Keep colors stable when late-arriving systems change the sort order.
const colorSlots = new Map();
export const sysMap = computed(() => {
  const list = [...raw.value.systems].sort((a, b) => alpha(a.model, b.model) || alpha(a.id, b.id));
  const rootName = (r) => (r.model === 'unknown' ? r.agent : short(r.model));
  const byName = group(list, rootName);
  return new Map(
    list.map((r) => {
      let label = rootName(r);
      const peers = byName.get(label);
      if (peers.length > 1) {
        for (const field of ['model', 'agent', 'effort', 'version']) {
          if (uniq(peers.map((x) => x[field])).length > 1)
            label = field === 'model' ? r.model : label + ' / ' + (r[field] || '–');
        }
        if (
          peers.some(
            (p) => p.id !== r.id && ['model', 'agent', 'version', 'effort'].every((k) => p[k] === r[k]),
          )
        ) {
          const differentSkills = uniq(peers.map((p) => p.skills.map((t) => t.digest).join())).length > 1;
          const skill = r.skills.find((t) => t.digest);
          const distinguishable =
            r.skillVariant && !peers.some((p) => p.id !== r.id && p.skillVariant === r.skillVariant);
          if (differentSkills && distinguishable) {
            if (r.skillVariant !== 'default') label += ' / ' + r.skillVariant;
          } else if (
            differentSkills &&
            skill &&
            !peers.some((p) => p.id !== r.id && p.skills.some((other) => other.digest === skill.digest))
          ) {
            label += ' / ' + hash(skill.digest).slice(0, 6);
          } else label += ' / ' + r.id.slice(-6);
        }
      }
      if (!colorSlots.has(r.id)) colorSlots.set(r.id, colorSlots.size);
      const colorIndex = colorSlots.get(r.id);
      return [
        r.id,
        {
          ...r,
          defaultLabel: label,
          label: aliases.value[r.id] || label,
          color: r.color || palette[colorIndex] || 'hsl(' + ((colorIndex * 137.508) % 360) + ' 57% 43%)',
        },
      ];
    }),
  );
});
export const bySystem = computed(() => group(base.value, (t) => t.system));
export const options = computed(() =>
  [...bySystem.value.keys()].map((id) => sysMap.value.get(id)).sort((a, b) => alpha(a.label, b.label)),
);
const scoped = computed(() =>
  s.systems.length ? base.value.filter((t) => s.systems.includes(t.system)) : base.value,
);
const allTasks = computed(() => uniq(scoped.value.map((t) => t.task)).sort(alpha));
export const rewards = computed(() =>
  uniq(base.value.flatMap((t) => Object.keys(t.rewards))).sort((a, b) =>
    a === 'reward' ? -1 : b === 'reward' ? 1 : alpha(a, b),
  ),
);
export const checks = computed(() =>
  uniq(base.value.flatMap((t) => Object.keys(t.checks)))
    .sort(alpha)
    .map((k) => 'check:' + k),
);
export const keys = computed(() => [...rewards.value, ...checks.value]);
export const label = (k) => k?.replace(/^check:/, '') || 'Score';
export const title = (k) => {
  const x = label(k);
  return (
    (k?.startsWith('check:') && rewards.value.includes(x) ? 'Check · ' : '') +
    x.charAt(0).toUpperCase() +
    x.slice(1)
  );
};
export const shortLabel = (m) => {
  const simple = m.label.replace(/^(gemini|claude|gpt|llama|mistral)[- ]\d+(\.\d+)?[- ]/i, '');
  if (systems.value.some((o) => o.id !== m.id && o.label.endsWith(simple))) return m.label;
  return simple;
};
export const metric = computed(() => (keys.value.includes(s.metric) ? s.metric : keys.value[0] || 'reward'));
export const sharedTasks = computed(() => {
  const groups = [...group(scoped.value, (r) => r.system).values()];
  const sets = groups.map(
    (ts) => new Set(ts.filter((t) => value(t, metric.value) != null).map((t) => t.task)),
  );
  return new Set(allTasks.value.filter((t) => sets.every((set) => set.has(t))));
});
export const taskNames = computed(() => (s.matched ? [...sharedTasks.value] : allTasks.value));
export const rows = computed(() =>
  s.matched ? scoped.value.filter((t) => sharedTasks.value.has(t.task)) : scoped.value,
);
const firstRuns = computed(() => firstExecutions(raw.value.trials, dataset.value));
export const systems = computed(() => {
  const result = [...group(rows.value, (t) => t.system)].map(([id, trials]) => ({
    ...sysMap.value.get(id),
    added: sysMap.value.get(id).added ?? firstRuns.value.get(id) ?? null,
    trials,
    ...summarize(trials, metric.value, s.weight),
    taskMap: group(trials, (t) => t.task),
  }));
  return result.sort((a, b) => cmp(a.score, b.score, s.direction !== 'min') || alpha(a.label, b.label));
});
export function taskScore(ts, key = metric.value) {
  return mean((ts || []).map((t) => value(t, key)));
}
export function cmp(a, b, desc) {
  if (a == null || b == null) return a == null ? (b == null ? 0 : 1) : -1;
  const result = typeof a === 'string' ? alpha(a, String(b)) : a - b;
  return desc ? -result : result;
}
export function sort(k, desc = true) {
  go({ order: k, desc: s.order === k ? !s.desc : desc });
}
export function sorted(list, fn = (r, k) => r[k]) {
  if (!s.order) return list;
  return list.slice().sort((a, b) => cmp(fn(a, s.order), fn(b, s.order), s.desc));
}
export function changeScope(patch) {
  const reset = 'jobs' in patch || 'dataset' in patch || 'versions' in patch;
  go({
    ...plain,
    ...('metric' in patch || 'dataset' in patch ? { direction: 'max' } : {}),
    ...(reset ? { systems: [], left: '', right: '', matched: false } : {}),
    ...patch,
  });
}
export function openTrials(params = {}) {
  go({ ...plain, page: 'Trials', ...params });
}
export function showTrial(id, second = '') {
  go({ ...blankDetail, detail: id, second });
}
export function leaveTrial() {
  if (history.state?.trialOrigin === s.page) history.back();
  else go(blankDetail, true); // A bookmarked trial has no parent history entry.
}
export const metricsForTrials = computed(() => s.trialMetric || metric.value);
export const trialRows = computed(() => {
  const search = s.q.trim().toLowerCase().split(/\s+/).filter(Boolean);
  const mk = metricsForTrials.value;
  const list = rows.value.filter((t) => {
    if ((s.task && t.task !== s.task) || (s.system && t.system !== s.system)) return false;
    const v = value(t, mk);
    switch (s.status) {
      case 'errors':
        if (!t.error) return false;
        break;
      case 'ok':
        if (t.error) return false;
        break;
      case 'scored':
        if (v == null) return false;
        break;
      case 'missing':
        if (v != null) return false;
        break;
      case 'fail':
        if (v !== 0) return false;
        break;
      case 'pass':
        if (v !== 1) return false;
        break;
      case 'unpriced':
        if (t.cost != null) return false;
        break;
      case 'invalid':
        if (t.valid) return false;
        break;
      default:
        if (s.status && s.status !== t.error) return false;
    }
    if (!search.length) return true;
    const sys = sysMap.value.get(t.system);
    const haystack = [
      t.id,
      t.dir,
      t.task,
      sys.model,
      sys.agent,
      sys.effort,
      sys.label,
      t.error,
      jobLabel(jobMap.value.get(t.job)),
      ...Object.keys(t.checks).filter((k) => !t.checks[k]),
    ]
      .join(' ')
      .toLowerCase();
    return search.every((q) => haystack.includes(q));
  });
  const field = s.page === 'Trials' && s.order ? s.order : 'score';
  const desc = s.page === 'Trials' && s.order ? s.desc : false;
  const get = (t) =>
    field === 'score'
      ? value(t, mk)
      : field === 'system'
        ? sysMap.value.get(t.system).label
        : field === 'job'
          ? jobLabel(jobMap.value.get(t.job))
          : field === 'tokens'
            ? totalTokens(t)
            : field === 'status'
              ? statusLabel(t)
              : t[field];
  return list.sort(
    (a, b) => cmp(get(a), get(b), desc) || alpha(a.task, b.task) || cmp(a.started, b.started, false),
  );
});
export const totalTokens = (t) => (t.input != null && t.output != null ? t.input + t.output : null);
export const hash = (v) => v?.replace(/^sha256:/, '').slice(0, 10) || '—';
export const digest = (v) => (v ? hash(v) : 'Unknown version');
export const statusLabel = (t) =>
  t.error || (!t.finished ? 'Unfinished' : !t.valid ? 'Unscored' : 'Completed');
export const fmt = (n, d = 3) => (Number.isFinite(n) ? Number(n).toFixed(d) : '—');
export const signed = (n, d = 3) => (n == null ? '—' : (n > 0 ? '+' : '') + fmt(n, d));
export const usd = (v, d = 3) =>
  v == null ? '—' : v === 0 ? '$0' : v < 0.5 * 10 ** -d ? '$' + Number(v.toPrecision(2)) : '$' + fmt(v, d);
export const num = (n) => (n == null ? '—' : Math.round(n).toLocaleString('en-US'));
export const pct = (n) => (n == null ? '—' : fmt(n * 100, 0) + '%');
export const secs = (n) => (n == null ? '—' : fmt(n, n < 10 ? 1 : 0) + ' s');
export const time = (n) =>
  n == null
    ? '—'
    : n < 60
      ? secs(n)
      : n < 3600
        ? Math.floor(n / 60) + 'm ' + Math.floor(n % 60) + 's'
        : Math.floor(n / 3600) + 'h ' + Math.floor((n / 60) % 60) + 'm';
export function date(t, compact = false) {
  if (t == null) return '—';
  const local = new Date(t);
  const year = compact && local.getFullYear() === new Date().getFullYear() ? undefined : 'numeric';
  return (
    local.toLocaleDateString('en-GB', { day: '2-digit', month: 'short', year }) +
    '  ' +
    local.toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit' })
  );
}
export const scoreFmt = (x, k = metric.value) => (k.startsWith('check:') ? pct(x) : fmt(x));
export function range(values) {
  let lo = Infinity,
    hi = -Infinity;
  for (const v of values)
    if (Number.isFinite(v)) {
      lo = Math.min(lo, v);
      hi = Math.max(hi, v);
    }
  if (lo === Infinity || (lo >= 0 && hi <= 1)) return [0, 1];
  return [Math.min(0, lo), Math.max(0, hi)];
}
export function tint(v, [lo, hi] = [0, 1], reverse = false) {
  if (v == null) return {};
  let f = hi === lo ? 0.5 : (v - lo) / (hi - lo);
  if (reverse) f = 1 - f;
  return { '--shade': Math.round(5 + 37 * f) + '%' };
}
export const bounds = computed(() => range(rows.value.map((t) => value(t, metric.value))));
export const direction = computed(() => (s.direction === 'min' ? -1 : 1));
export function loadLocal(k, fallback) {
  try {
    return JSON.parse(localStorage.getItem('hd.' + k)) ?? fallback;
  } catch {
    return fallback;
  }
}
export function saveLocal(k, v) {
  try {
    localStorage.setItem('hd.' + k, JSON.stringify(v));
  } catch {}
}
