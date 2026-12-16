// Run via tests/browser.py with generated records and examples/records.metrics.toml.
const puppeteer = require('puppeteer-core');
const assert = require('node:assert/strict');
const url = new URL(process.argv[2]);
const job = 'synthetic-records-repeats';
let stage = 'launch';
const errors = [];

async function test(page) {
  page.setDefaultTimeout(5000);
  page.on('pageerror', () => errors.push('uncaught JS error'));
  page.on('console', (m) => {
    if (m.type() === 'error') errors.push('console error');
  });
  page.on('response', (r) => {
    if (r.status() >= 400) errors.push('HTTP ' + r.status());
  });
  await page.setRequestInterception(true);
  page.on('request', (r) => {
    // Chromium reports the embedded logo as an image request, even offline.
    const inlineSvg = r.resourceType() === 'image' && r.url().startsWith('data:image/svg+xml,');
    if (r.method() === 'GET' && (inlineSvg || new URL(r.url()).origin === url.origin)) return r.continue();
    errors.push('unexpected external or non-GET request');
    return r.abort();
  });
  const wait = (selector) => page.waitForSelector(selector, { visible: true });
  const click = async (selector) => (await wait(selector)).click();
  const tab = async (name) => {
    const link = '.mast nav a[href="#page=' + name + '"]';
    await click(link);
    await wait(link + '[aria-current=page]');
  };
  const press = (key) => page.keyboard.press(key);
  const close = async () => {
    await press('Escape');
    await page.waitForSelector('dialog, .trial-page', { hidden: true });
  };
  const option = async (selector) => {
    await wait(selector);
    const value = await page.$eval(selector, (el) => el.options[1].value);
    await page.select(selector, value);
  };
  const params = () => new URLSearchParams(new URL(page.url()).hash.slice(1));
  const pair = () => page.$$eval('.pairbar select', (els) => els.map((el) => el.value));
  const checkBreadcrumb = async () => {
    const parts = await page.$$eval('nav[aria-label="Breadcrumb"] > *', (els) =>
      els.map((el) => el.textContent.trim()),
    );
    assert.equal(parts.length, 3);
    assert.equal(parts[1], '/');
    assert(!parts[2].includes('__'));
  };
  const switchEvidence = async (side, name) => {
    const target = await page.waitForFunction(
      (side, name) =>
        [...document.querySelectorAll('.inspector nav')[side].querySelectorAll('button')].find(
          (el) => el.textContent.trim() === name,
        ),
      {},
      side,
      name,
    );
    await target.asElement().click();
    await page.waitForFunction(
      (name) => {
        const active = [...document.querySelectorAll('.inspector nav button[aria-pressed=true]')];
        return active.length === 2 && active.every((el) => el.textContent.trim() === name);
      },
      {},
      name,
    );
  };

  stage = 'job search and selection';
  await page.goto(url.href, { waitUntil: 'domcontentloaded' });
  await tab('Jobs');
  const search = '.history-bar input[type=search]';
  await wait(search);
  await page.type(search, job);
  const box = await page.waitForFunction(
    (name) =>
      Array.from(document.querySelectorAll('.history tbody input')).find(
        (el) => el.ariaLabel === 'Select ' + name,
      ),
    {},
    job,
  );
  await box.asElement().click();
  await click('.history-bar .action:not(:disabled)');
  await wait('.leader .system-name');
  assert.equal(params().getAll('jobs').length, 1);
  stage = 'system dates';
  const added = '.leader th[title^="First recorded execution"] button';
  const timestamps = () =>
    page.$$eval('.leader .added time', (els) => els.map((el) => Date.parse(el.dateTime)));
  const dates = await timestamps();
  assert(dates.length > 1 && dates.every(Number.isFinite));
  await click(added);
  assert.deepEqual(
    await timestamps(),
    [...dates].sort((a, b) => b - a),
  );
  await click(added);
  assert.deepEqual(
    await timestamps(),
    [...dates].sort((a, b) => a - b),
  );
  await click('.leader th[title="Mean of valid scores"] button');
  stage = 'system profile and comparison';
  await click('.leader .system-name');
  await wait('dialog[open][aria-label=System]');
  await close();
  await click('.leader tbody tr:nth-child(1) input');
  await click('.leader tbody tr:nth-child(2) input');
  await click('.sectionbar .primary');
  await wait('.pairbar select');
  const before = await pair();
  assert.equal(new Set(before).size, 2);
  await click('.swap');
  assert.deepEqual(await pair(), before.reverse());

  stage = 'paired trial selection';
  await click('.row button[aria-expanded=false]');
  await option('[aria-label="Trial A"]');
  await option('[aria-label="Trial B"]');
  await click('.inspect button.action');
  await wait('.trial-page.double .pane:nth-child(2) .inspector nav');
  await wait('.trial-page.double .pane:first-child .inspector nav');
  assert.equal(await page.$('dialog'), null);
  stage = 'synchronized comparison evidence';
  await checkBreadcrumb();
  await switchEvidence(1, 'Settings');
  await wait('.pane:first-child .inspector .settings');
  await wait('.pane:nth-child(2) .inspector .settings');
  await switchEvidence(0, 'Trajectory');
  await wait('.pane:first-child .inspector article');
  await wait('.pane:nth-child(2) .inspector article');
  const scroll = () =>
    page.evaluate(() => [window.scrollY, document.querySelector('.pane:nth-child(2)').scrollTop]);
  const beforeJump = await scroll();
  await page.select('.pane:first-child .trajectory select', '1');
  assert.deepEqual(await scroll(), beforeJump);
  assert(await page.$eval('.pane:first-child', (el) => el.scrollTop > 0));
  await switchEvidence(1, 'Verifier');
  await wait('.pane:first-child .inspector .checks');
  await wait('.pane:nth-child(2) .inspector .checks');
  assert.equal(await page.$eval('.parent', (e) => e.textContent.trim()), 'Compare');
  await click('.trial-page .parent');
  stage = 'paired breadcrumb';
  await wait('.inspect button.action:enabled');
  assert.deepEqual(await pair(), before);

  stage = 'matrix navigation';
  await wait('.metric-breakdown tbody tr');
  await click('.metric-breakdown .heat button');
  await wait('#find-trial');
  assert(params().get('trialMetric'));
  assert.equal(params().getAll('systems').length, 2);
  await tab('Tasks');
  await wait('[aria-label="Find tasks"]');
  await click('.segments button:nth-child(2)');
  await wait('.summary .strip .dot');
  await click('.segments button:first-child');
  await click('.matrix .heat .cell');
  await wait('#find-trial');
  assert(params().has('task'));
  await tab('Metrics');
  await wait('[aria-label="Find metrics"]');
  await wait('.matrix .reward .cell');
  await wait('.matrix .assertion .cell');
  assert.equal(await page.$('.matrix .dot'), null);
  const linked = '.matrix tbody:first-of-type .assertion';
  await wait(linked + ' [title="Use round-trip as primary metric"]');
  stage = 'metric definitions and search';
  await click(linked + ' .meaning');
  await wait('.guide article dl');
  assert.equal(params().get('criterion'), 'check:round-trip');
  assert.equal(await page.$$eval('.guide article li', (items) => items.length), 2);
  assert.equal(await page.$$eval('.guide article dt', (items) => items.length), 2);
  await page.type('[aria-label="Find metrics"]', 'schema_match');
  await page.waitForFunction(() =>
    document.querySelector('.guide .titlebar')?.textContent.includes('Schema match'),
  );
  await wait('.guide article .scoring');
  await click('.segments button:first-child');
  await wait('.matrix .reward');
  await page.type('[aria-label="Find metrics"]', 'round-trip');
  assert.equal(await page.$$eval('.matrix .assertion', (rows) => rows.length), 1);
  assert.equal(await page.$$eval('.matrix .reward', (rows) => rows.length), 1);
  await click('.matrix .heat .cell');
  await wait('#find-trial');
  await tab('Trials');
  await click('[aria-label="Filter systems"]');
  await click('.pop button:first-of-type');
  assert.equal(params().getAll('systems').length, 0);
  await wait('.trial');
  stage = 'trial search and status filter';
  await press('/');
  assert(await page.$eval('#find-trial', (el) => document.activeElement === el));
  await page.keyboard.type('missing-trial-zzzzzzzz');
  await wait('.query + .blank');
  await click('.query .link');
  await page.select('select[aria-label="Status"]', 'scored');
  await wait('.trial');
  assert.equal(params().get('status'), 'scored');
  await click('th[aria-sort=ascending] .col');
  await wait('th[aria-sort=descending]');
  stage = 'trial pagination';
  await click('.foot .action:last-child');
  assert(Number(params().get('offset')) > 0);
  await click('.foot .action:not(:disabled)');
  assert(!params().has('offset'));

  stage = 'breadcrumb, deep link and browser history';
  const trigger = 'tbody tr:nth-child(16) .trial';
  await page.$eval(trigger, (el) => el.scrollIntoView({ block: 'center' }));
  const y = await page.evaluate(() => window.scrollY);
  const original = page.url();
  await click(trigger);
  await wait('.trial-page .facts');
  assert.equal(await page.$('dialog'), null);
  assert.equal(await page.evaluate(() => window.scrollY), 0);
  const detail = page.url();
  await click('.trial-page .ids .jump');
  await wait('dialog[open]');
  await press('Escape');
  await page.waitForSelector('dialog', { hidden: true });
  assert.equal(page.url(), detail);
  await click('.trial-page .parent');
  await wait(trigger);
  assert.equal(page.url(), original);
  assert.equal(await page.evaluate(() => window.scrollY), y);
  await page.goForward();
  await wait('.trial-page .facts');
  assert.equal(page.url(), detail);
  await page.goBack();
  await wait(trigger);
  assert.equal(await page.evaluate(() => window.scrollY), y);
  await page.goto(detail);
  await page.reload({ waitUntil: 'domcontentloaded' });
  await wait('.trial-page .facts');
  await click('.trial-page .parent');
  await wait(trigger);
  assert.equal(page.url(), original);

  stage = 'keyboard navigation';
  await press('j');
  await press('j');
  await press('k');
  assert(await page.$eval('.trial', (el) => document.activeElement === el));
  await press('Enter');
  await wait('.trial-page .inspector nav');
  await checkBreadcrumb();
  const first = params().get('detail');
  await press('ArrowRight');
  assert(first && params().get('detail') !== first);
  await press('ArrowLeft');
  assert.equal(params().get('detail'), first);
  stage = 'verifier preview and evidence navigation';
  await wait('.inspector .filters');
  const nav = '.inspector nav button';
  const evidence = async (name) => {
    const target = await page.waitForFunction(
      (selector, name) =>
        Array.from(document.querySelectorAll(selector)).find((el) => el.textContent.trim() === name),
      {},
      nav,
      name,
    );
    await target.asElement().click();
  };
  await evidence('Verifier');
  await wait('.inspector .checks');
  await evidence('Artifacts');
  await wait('.inspector .sheet tbody tr');
  const records = () => page.$$eval('.sheet tbody tr', (rows) => rows.length);
  assert.equal(await records(), 12);
  await page.type('[aria-label="Search preview"]', 'example-12');
  assert.equal(await records(), 1);
  await option('[aria-label="Evidence file"]');
  await wait('.inspector pre');
  assert(await page.$eval('.inspector pre', (el) => JSON.parse(el.textContent).synthetic));
  await evidence('Logs');
  await page.waitForFunction(() =>
    document.querySelector('.inspector pre')?.textContent.startsWith('Simulating'),
  );
  await evidence('Settings');
  await wait('.inspector .settings');
  stage = 'trajectory inspection';
  await evidence('Trajectory');
  await wait('.trajectory article');
  assert.equal(params().get('evidence'), 'trajectory');
  await page.reload({ waitUntil: 'domcontentloaded' });
  await wait('.trajectory article');
  const trace = await page.$('.trajectory');
  const count = () => trace.$$eval('article', (els) => els.length);
  const total = await count();
  assert(total > 1);
  assert.equal(await trace.$$eval('select option', (els) => els.length - 1), total);
  assert.equal(await trace.$('[aria-label="Next step"]'), null);
  assert(await trace.$('.tool .result pre'));
  await (await trace.$('[aria-label="Jump to step"]')).select('1');
  assert.equal(await count(), total);
  assert(
    await trace.evaluate((el) => {
      const top = el.querySelectorAll('article')[1].getBoundingClientRect().top;
      return top >= el.querySelector('.controls').getBoundingClientRect().bottom - 1 && top < innerHeight;
    }),
  );
  const fold = await trace.$('.folded button');
  assert(fold);
  await fold.click();
  assert.equal(await fold.evaluate((b) => b.getAttribute('aria-expanded')), 'true');
  await fold.click();
  assert.equal(await fold.evaluate((b) => b.getAttribute('aria-expanded')), 'false');
  await trace.$eval('.controls button', (b) => b.click());
  assert.equal(await trace.$('.folded'), null);
  await trace.$eval('.controls button', (b) => b.click());
  assert(await trace.$('.folded'));
  const traceQuery = await trace.$('[aria-label="Search trajectory"]');
  await traceQuery.type('bash');
  assert(await trace.$('article mark'));
  assert((await count()) > 0);
  await traceQuery.type('-nonexistent-zzzz');
  assert.equal(await count(), 0);
  await (await trace.$('.blank button')).click();
  assert.equal(await count(), total);
  await close();

  stage = 'trial checkbox comparison';
  await click('tbody tr:nth-child(1) .pick input');
  await click('tbody tr:nth-child(2) .pick input');
  await click('.sectionbar .action:enabled');
  await wait('.trial-page.double .pane:nth-child(2) .inspector nav');
  await close();
  stage = 'browser errors';
  assert.equal(errors.length, 0);
}

async function run() {
  const executablePath =
    process.env.CHROME_BIN ||
    (process.platform === 'darwin'
      ? '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'
      : '/usr/bin/google-chrome');
  const browser = await puppeteer.launch({
    executablePath,
    headless: true,
    defaultViewport: { width: 1360, height: 850 },
  });
  try {
    await test(await browser.newPage());
    console.log('PASS: jobs, systems, comparison, matrices, trials, keyboard, evidence, read-only requests');
  } finally {
    await browser.close();
  }
}
run().catch((error) => {
  // Browser errors and assertion diffs can contain local paths or trial output.
  console.error('FAIL:', stage, error.name, errors.join(', '));
  process.exitCode = 1;
});
