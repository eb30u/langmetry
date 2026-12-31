const { chromium } = require('playwright-core');
const { AxeBuilder } = require('@axe-core/playwright');
const { pathToFileURL } = require('node:url');
const path = require('node:path');
const assert = require('node:assert/strict');
(async () => {
  const browser = await chromium.launch({ channel: 'chrome' });
  const root = pathToFileURL(path.resolve(__dirname, '../website/langmetry/index.html')).href;
  try {
    const failures = [];
    for (const colorScheme of ['light', 'dark']) {
      const context = await browser.newContext({ colorScheme, reducedMotion: 'reduce' });
      const p = await context.newPage();
      await p.addInitScript((theme) => {
        localStorage.langmetry = theme;
      }, colorScheme);
      for (const route of [
        'overview',
        'atlas',
        'explorer',
        'compare',
        'dataset',
        'methodology',
        'roadmap',
      ]) {
        await p.goto(root + '#' + route);
        await p.waitForSelector(`[data-page="${route}"]`);
        assert.equal(await p.locator('html').getAttribute('data-theme'), colorScheme);
        const report = await new AxeBuilder({ page: p })
          .withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa'])
          .analyze();
        for (const v of report.violations)
          failures.push([route, colorScheme, v.id, v.nodes.length, v.nodes[0].target]);
      }
      await context.close();
    }
    console.log('axe WCAG A/AA findings', failures);
    assert.equal(failures.length, 0);
  } finally {
    await browser.close();
  }
})();
