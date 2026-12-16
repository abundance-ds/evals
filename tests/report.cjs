// Run against the generated sample_jobs.py tree with puppeteer-core available.
// Save a report to a disposable directory and exercise it with HTTP disabled.
const assert = require('node:assert/strict');
const puppeteer = require('puppeteer-core');
const fs = require('node:fs/promises');
const os = require('node:os');
const path = require('node:path');
const { pathToFileURL } = require('node:url');
const url = process.argv[2] || 'http://127.0.0.1:8791';
async function main() {
  const executablePath =
    process.env.CHROME_BIN ||
    (process.platform === 'darwin'
      ? '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'
      : '/usr/bin/google-chrome');
  const browser = await puppeteer.launch({ executablePath, headless: true });
  const dir = await fs.mkdtemp(path.join(os.tmpdir(), 'harbor-report-'));
  try {
    const page = await browser.newPage();
    page.setDefaultTimeout(5000);
    const errors = [];
    page.on('pageerror', (e) => errors.push(e.name));
    page.on('console', (e) => {
      if (e.type() === 'error') errors.push('console error');
    });
    const client = await page.createCDPSession();
    await client.send('Page.setDownloadBehavior', { behavior: 'allow', downloadPath: dir });
    const click = async (selector) => (await page.waitForSelector(selector, { visible: true })).click();
    await page.goto(url);
    const favicon = await page.$eval('link[rel="icon"]', (el) => el.href);
    assert.match(favicon, /^data:image\/svg\+xml,/);
    await click('[aria-label="Task versions"]');
    await click('.pop button:nth-of-type(3)');
    await click('[aria-label="Filter systems"]');
    await click('.pop label:nth-of-type(1) input');
    await click('.pop label:nth-of-type(2) input');
    await page.keyboard.press('Escape');
    await page.waitForFunction(() => document.querySelectorAll('.leader tbody tr').length === 2);
    const scores = () =>
      page.$$eval('.leader tbody tr', (els) => els.map((el) => el.querySelector('.score').textContent));
    const expected = await scores();
    await click('[aria-label="Export"]');
    await click('button.report');
    let file;
    for (let i = 0; i < 60 && !file; i++) {
      await new Promise((resolve) => setTimeout(resolve, 80));
      file = (await fs.readdir(dir)).find((name) => name.endsWith('.html'));
    }
    assert.ok(file, 'No report downloaded');
    await page.setOfflineMode(true);
    page.on('request', (r) => {
      if (/^https?:/.test(r.url())) errors.push('remote request');
    });
    await page.goto(pathToFileURL(path.join(dir, file)).href);
    await page.waitForSelector('.leader .score');
    assert.equal(await page.$eval('.brand', (el) => el.textContent.trim()), 'Evals');
    assert.match(await page.title(), / · Evals$/);
    assert.equal(await page.$eval('link[rel="icon"]', (el) => el.href), favicon);
    assert(
      await page.$eval('.brand-mark', (el) => getComputedStyle(el).maskImage.includes('data:image/svg+xml')),
    );
    assert.deepEqual(await scores(), expected);
    assert.equal(await page.$$eval('.mast nav a', (a) => a.length), 5);
    assert.equal(
      await page.$eval('#report-data', (e) => JSON.parse(e.textContent).results.systems.length),
      2,
    );
    await click('nav a[href="#page=Compare"]');
    await click('.swap');
    await click('nav a[href="#page=Trials"]');
    await click('tbody tr:nth-child(1) .pick input');
    await click('tbody tr:nth-child(2) .pick input');
    await click('.sectionbar .action:enabled');
    await page.waitForSelector('.trial-page.double .facts');
    assert.equal(await page.$('.inspector'), null);
    assert.deepEqual(errors, []);
    console.log('PASS: system selection, embedded report, offline comparisons and trial summaries');
  } finally {
    await browser.close();
    await fs.rm(dir, { recursive: true, force: true });
  }
}
main().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
