// Simulate a large independent feed in memory. No registry or dataset writes.
const { chromium } = require('playwright-core');
const { pathToFileURL } = require('node:url');
const path = require('node:path');
const assert = require('node:assert/strict');

(async () => {
  const browser = await chromium.launch({ channel: 'chrome' });
  const entry = pathToFileURL(path.resolve(__dirname, '../website/index.html')).href;
  try {
    const p = await browser.newPage({
      viewport: { width: 412, height: 915 },
      hasTouch: true,
      isMobile: true,
    });
    p.setDefaultTimeout(5000);
    await p.addInitScript(() => {
      let snapshot;
      Object.defineProperty(window, 'LANGMETRY', {
        get: () => snapshot,
        set: (value) => {
          snapshot = value;
          value.catalog = Array.from({ length: 2100 }, (_, i) => ({
            id: `fixture-${i}`,
            name: `Fixture ${i}`,
            source: 'https://example.org/spec',
          }));
        },
      });
    });
    await p.goto(entry + '#atlas');
    await p.waitForSelector('#sky[data-count="2247"]');
    await p.locator('#find').fill('fixture-2099');
    await p.locator('#find').press('Enter');
    assert.match(await p.locator('dialog').innerText(), /Fixture 2099/);
    await p.locator('dialog button').tap();
    await p.locator('[data-track="catalog only"]').tap();
    assert.equal(await p.locator('#sky').getAttribute('data-count'), '2100');
    await p.locator('[data-track="catalog only"]').tap();
    await p.locator('[data-view="list"]').tap();
    await p.locator('#count').filter({ hasText: '2247' }).waitFor();
    assert.equal(await p.locator('#cards [data-id]').count(), 36);
    assert.equal(await p.locator('#matrix rect').count(), 1326);
    await p.locator('#query').fill('fixture 2099');
    await p.locator('#cards [data-id]').tap();
    assert.match(await p.locator('dialog').innerText(), /No implementation/);
    assert.equal(await p.locator('dialog details').count(), 0);
    await p.locator('dialog button').tap();
    await p.locator('nav a[href="#compare"]').tap();
    await p.locator('#left').waitFor();
    assert.equal(await p.locator('#left option').count(), 102);
    const missing = await browser.newPage();
    missing.setDefaultTimeout(5000);
    await missing.route('**/data.js', (route) => route.abort());
    await missing.goto(entry);
    await missing.getByRole('alert').filter({ hasText: 'Snapshot unavailable' }).waitFor();
    console.log(
      'Large catalog, touch profiles, comparison separation, entry redirect and missing file passed',
    );
  } finally {
    await browser.close();
  }
})();
