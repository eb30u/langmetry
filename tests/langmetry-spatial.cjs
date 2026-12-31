const assert = require('node:assert/strict');
const { chromium } = require('playwright-core');
const { pathToFileURL } = require('node:url');
const url = pathToFileURL(require('node:path').resolve(__dirname, '../website/langmetry/index.html')).href;
(async () => {
  for (const fallback of [false, true]) {
    const b = await chromium.launch({ channel: 'chrome', args: fallback ? ['--disable-webgl'] : [] });
    try {
      const p = await b.newPage({ viewport: { width: 1366, height: 900 } });
      const errors = [];
      p.on('pageerror', (e) => errors.push(e.message));
      p.setDefaultTimeout(4500);
      await p.goto(url + '#atlas');
      const sky = p.locator('#sky');
      await p.waitForSelector('#annotations button');
      assert.equal(await sky.getAttribute('data-renderer'), fallback ? 'canvas' : 'webgl2');
      const labels = async () =>
        p.locator('#annotations button').evaluateAll((nodes) => {
          const boxes = nodes.map((n) => n.getBoundingClientRect());
          return (
            boxes.length > 0 &&
            boxes.every((a, i) =>
              boxes
                .slice(i + 1)
                .every(
                  (b) => a.right <= b.left || b.right <= a.left || a.bottom <= b.top || b.bottom <= a.top,
                ),
            )
          );
        });
      assert.ok(await labels());
      const pos = await sky.boundingBox();
      const before = await p.locator('#guides').evaluate((c) => c.toDataURL());
      await p.mouse.move(pos.x + 50, pos.y + 60);
      await p.mouse.down();
      await p.mouse.move(pos.x + 185, pos.y + 140, { steps: 10 });
      await p.mouse.up();
      assert.ok(before !== (await p.locator('#guides').evaluate((c) => c.toDataURL())));
      assert.ok(await labels());
      await p.getByRole('button', { name: 'Zoom in' }).click();
      await p.locator('#position').filter({ hasText: '125%' }).waitFor();
      await sky.press('ArrowRight');
      await sky.press('Enter');
      await p.locator('dialog').waitFor();
      await p.keyboard.press('Escape');
      await p.locator('#expand').click();
      assert.ok(await p.locator('body.immersive').count());
      await p.keyboard.press('Escape');
      await p.locator('#annotations button').first().click();
      await p.locator('dialog').waitFor();
      const chosen = await p.locator('#profile').innerText();
      await p.keyboard.press('Escape');
      await p.locator('[data-view=plane]').click();
      await p.getByRole('button', { name: 'Zoom in' }).click();
      await p.locator('#position').filter({ hasText: '125%' }).waitFor();
      await sky.press('Enter');
      assert.equal(await p.locator('#profile').innerText(), chosen);
      await p.keyboard.press('Escape');
      await p.emulateMedia({ reducedMotion: 'reduce' });
      await p.getByRole('button', { name: 'Reset camera' }).click();
      await p.locator('[data-view=space]').click();
      assert.equal(await p.locator('#inspect').isVisible(), false);
      await p.goto(url + '#dataset');
      const links = await p.locator('a[download]').evaluateAll((nodes) => nodes.map((n) => n.href));
      assert.equal(links.length, 35);
      assert(links.every((link) => require('node:fs').existsSync(new URL(link))));
      assert.deepEqual(errors, []);
      console.log(
        fallback ? 'Canvas' : 'WebGL2',
        'camera, selection, labels, focus mode and local links passed',
      );
    } finally {
      await b.close();
    }
  }
})();
