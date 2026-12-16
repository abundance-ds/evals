import { notify, dataset, s, raw, rows, systems, jobs, metric, reportDate } from './store.js';
import { snapshot, embed } from './snapshot.js';

function serialize(cells, markdown) {
  const cell = (x) => {
    if (x == null) return '';
    if (typeof x === 'number') return String(+x.toPrecision(10));
    let str = String(x);
    if (markdown) return str.replaceAll('|', '\\|').replace(/[\r\n]+/g, ' ');
    if (/^\s*[=+\-@]/.test(str)) str = "'" + str;
    return '"' + str.replaceAll('"', '""') + '"';
  };
  const lines = cells.map((row) =>
    markdown ? '| ' + row.map(cell).join(' | ') + ' |' : row.map(cell).join(','),
  );
  if (markdown) lines.splice(1, 0, '| ' + cells[0].map(() => '---').join(' | ') + ' |');
  return lines.join('\r\n');
}
export function saveBlob(blob, suffix) {
  const a = document.createElement('a'),
    url = URL.createObjectURL(blob);
  a.href = url;
  a.download = [dataset.value, s.page].join('-').replace(/[^\w.-]/g, '-') + suffix;
  document.body.append(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 2000);
}
export async function exportRows(rows, markdown) {
  if (!rows?.length) {
    notify('No data in this view');
    return;
  }
  const out = serialize(rows, markdown);
  if (markdown) {
    try {
      await navigator.clipboard.writeText(out);
      notify('Markdown copied');
    } catch {
      saveBlob(new Blob([out], { type: 'text/markdown' }), '.md');
    }
  } else saveBlob(new Blob([out], { type: 'text/csv;charset=utf-8' }), '.csv');
}

async function local(path) {
  const url = new URL(path, location.href);
  if (url.origin !== location.origin) throw Error();
  const response = await fetch(url);
  if (!response.ok) throw Error();
  return response;
}

async function inlineFonts(css) {
  const links = [...new Set(css.match(/\/fonts\/[\w.-]+\.woff2/g))];
  for (const path of links) {
    const bytes = new Uint8Array(await (await local(path)).arrayBuffer());
    let str = '';
    for (const byte of bytes) str += String.fromCharCode(byte);
    css = css.replaceAll(path, 'data:font/woff2;base64,' + btoa(str));
  }
  return css;
}

export async function exportReport() {
  if (!rows.value.length || reportDate) return;
  try {
    // Freeze first. A refresh during download must not mix two samples.
    const data = embed(
      snapshot(rows.value, systems.value, jobs.value, { ...s, metric: metric.value }, raw.value.metricGuides),
    );
    const [js, css, ...licenses] = await Promise.all(
      [
        document.querySelector('script[type=module][src]').src,
        document.querySelector('link[rel=stylesheet]').href,
        '/third-party.txt',
        '/fonts/LICENSE-DMMONO.txt',
        '/fonts/LICENSE-INSTRUMENTSANS.txt',
      ].map(async (path) => (await local(path)).text()),
    );
    const nonce = crypto.randomUUID().replaceAll('-', '');
    const html = [
      '<!doctype html><html lang="en"><head><meta charset="utf-8">',
      '<meta name="viewport" content="width=device-width,initial-scale=1">',
      `<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'nonce-${nonce}'; style-src 'unsafe-inline'; font-src data:; img-src data:; base-uri 'none'; form-action 'none'">`,
      document.querySelector('link[rel="icon"]').outerHTML,
      '<title>Evals report</title><style>',
      await inlineFonts(css),
      '</style>',
      '</head><body style="margin:0"><div id="app"></div>',
      '<script type="application/json" id="report-data">',
      data,
      '</script>',
      '<script type="application/json" id="licenses">',
      embed(licenses),
      '</script>',
      `<script nonce="${nonce}" type="module">`,
      js.replace(/<\/script/gi, '<\\/script'),
      '</script></body></html>',
    ];
    saveBlob(new Blob(html, { type: 'text/html;charset=utf-8' }), '.html');
  } catch {
    notify('Report unavailable. Refresh the page and retry.');
  }
}
