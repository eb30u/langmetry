// Run with Node and playwright-core. Only local file URLs are permitted.
const { chromium } = require('playwright-core');
const assert = require('node:assert/strict');
const path = require('node:path');
const fs = require('node:fs');
const { pathToFileURL } = require('node:url');
const index = path.resolve(__dirname, '../website/langmetry/index.html');
assert(fs.existsSync(index), 'Missing Langmetry entry');
(async () => {
  const browser = await chromium.launch({ channel: 'chrome' });
  try {
    for (const width of [1440, 390, 320]) {
      const p = await browser.newPage({ viewport: { width, height: 900 }, reducedMotion: 'reduce' });
      const errors = [];
      p.on('pageerror', (e) => errors.push(e.message));
      p.on('request', (r) => {
        if (!r.url().startsWith('file:')) errors.push(r.url());
      });
      p.setDefaultTimeout(3500);
      await p.goto(pathToFileURL(index).href);
      const el = (s) => p.locator(s);
      const fit = async () =>
        assert(
          await p.evaluate(() => document.documentElement.scrollWidth <= innerWidth),
          `${width} ${p.url()}`,
        );
      const go = async (id) => {
        await el(`nav a[href="#${id}"]`).click();
        await el(`main[data-page="${id}"]`).waitFor();
        await fit();
      };
      await fit();
      const capture = async (name) => {
        if (width === 320 || !process.env.CAPTURE) return;
        fs.mkdirSync('docs/images', { recursive: true });
        await p.mouse.move(0, 0);
        await p.setViewportSize({ width, height: width === 390 ? 1300 : 1080 });
        await p.evaluate(() => window.scrollTo(0, 0));
        await p.screenshot({ path: `docs/images/${name}-${width}.png` });
        await p.setViewportSize({ width, height: 900 });
      };
      await capture('overview');
      assert.equal(await el('#sky').getAttribute('data-count'), '147');
      await el('#find').fill('python');
      await el('#find').press('Enter');
      await el('dialog').waitFor();
      assert.match(await el('dialog').innerText(), /1991/);
      assert.match(await el('dialog').innerText(), /calc.py/);
      await p.keyboard.press('Escape');
      await el('#theme').click();
      const theme = await el('html').getAttribute('data-theme');
      await p.reload();
      assert.equal(await el('html').getAttribute('data-theme'), theme);
      await go('atlas');
      await capture('atlas');
      await el('#family').selectOption('Lisp');
      assert.ok(Number(await el('#sky').getAttribute('data-count')) >= 5);
      await el('#family').selectOption('');
      await el('[data-view="plane"]').click();
      await el('[data-view="time"]').click();
      assert.match(await el('#timeline').innerText(), /1991/);
      await el('[data-view="list"]').click();
      assert.equal(await el('#matrix rect').count(), 1326);
      await el('#target').selectOption('warm_e2e_ms');
      assert.equal(await el('#matrix rect:not(.dim)').count(), 102);
      await el('#target').selectOption('');
      await capture('matrix');
      await el('#matrix').press('ArrowDown');
      assert.match(await el('#readout').innerText(), /Batch throughput/);
      await el('#matrix').press('Enter');
      await el('dialog').waitFor();
      await p.keyboard.press('Escape');
      await el('#matrix rect').first().click();
      await el('dialog').waitFor();
      await p.keyboard.press('Escape');
      await el('#stage').selectOption('native');
      assert.equal(await el('#matrix rect').count(), 72 * 13);
      await el('#query').fill('python');
      await el('#cards button').first().click();
      assert.match(await el('dialog').innerText(), /Python/);
      await p.keyboard.press('Escape');
      await el('#query').fill('zzzzzzzzzz');
      assert.equal(await el('#cards [data-id]').count(), 0);
      await el('#reset').click();
      assert.equal(await el('#cards [data-id]').count(), 36);
      await el('[data-step="1"]').click();
      assert.match(await el('#count').innerText(), /37–72/);
      await go('explorer');
      for (const kind of ['scatter', 'box', 'distribution', 'heat', 'validity', 'bars']) {
        await el('#chartType').selectOption(kind);
        assert.ok(await el('#graph svg').count());
        assert.ok(
          await el('#graph svg').evaluate(
            (svg) =>
              getComputedStyle(svg.querySelector('rect')).fill !==
              getComputedStyle(svg.querySelector('text')).fill,
          ),
        );
        await fit();
        if (kind === 'scatter') {
          assert.ok(await el('#graph').evaluate((g) => g.scrollWidth <= g.clientWidth + 1));
          await el('#scale').selectOption('log');
          await capture('scatter');
          await el('#scale').selectOption('linear');
        }
      }
      await el('#runtime').selectOption('node');
      assert.ok((await el('#plot details').count()) < 102);
      await el('#runtime').selectOption('');
      await el('#chartType').selectOption('range');
      await el('#grade').selectOption('Stable');
      assert.equal(await el('#plot details').count(), 5);
      await el('#metric').selectOption('throughput');
      assert.equal(await el('#plot details').count(), 7);
      await el('#grade').selectOption('Experimental');
      assert.equal(await el('#plot details').count(), 57);
      await el('#plot summary').first().click();
      await el('#scale').selectOption('log');
      await el('#plot summary').first().click();
      const download = p.waitForEvent('download');
      await el('#export').click();
      assert.match(fs.readFileSync(await (await download).path(), 'utf8'), /Experimental/);
      await capture('explorer');
      await el('#grade').selectOption('');
      await el('#metric').selectOption('complexity');
      assert.equal(await el('#plot .absent').count(), 102);
      const missing = p.waitForEvent('download');
      await el('#export').click();
      assert.match(fs.readFileSync(await (await missing).path(), 'utf8'), /No numeric range/);
      await fit();
      await go('compare');
      await el('#pairs details summary').first().click();
      assert.match(await el('#pairs details').first().innerText(), /thermal unknown/);
      const pairExport = p.waitForEvent('download');
      await el('#pairs article button').first().click();
      assert.match(fs.readFileSync(await (await pairExport).path(), 'utf8'), /thermal unknown/);
      await el('#left').selectOption('rust');
      await el('#right').selectOption('python');
      assert.match(p.url(), /#compare\/rust\/python$/);
      await p.reload();
      assert.equal(await el('#left').inputValue(), 'rust');
      await capture('comparison');
      assert.equal(await el('#pairs small').first().innerText(), 'ms');
      await el('#share').click();
      await el('#shareResult')
        .filter({ hasText: /#compare\/rust\/python/ })
        .waitFor();
      assert.doesNotMatch(await el('#shareResult').innerText(), /file:/);
      await el('#swap').click();
      assert.match(p.url(), /#compare\/python\/rust$/);
      assert.equal(await el('#pairs article').count(), 13);
      assert.match(await el('#pairs').innerText(), /Experimental/);
      assert.match(await el('#pairs').innerText(), /Unavailable/);
      await fit();
      for (const id of ['dataset', 'methodology', 'roadmap', 'overview']) await go(id);
      for (const ids of ['rust', 'rust/python/scheme', 'unknown/python']) {
        await p.goto(pathToFileURL(index).href + '#compare/' + ids);
        await p.getByText('Unknown comparison').waitFor();
      }
      await p.goto(pathToFileURL(index).href + '#unknown');
      await p.getByText('Page unavailable').waitFor();
      assert.deepEqual(errors, []);
      console.log(width, 'passed');
      await p.close();
    }
  } finally {
    await browser.close();
  }
})();
