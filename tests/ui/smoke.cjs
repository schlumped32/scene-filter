// Screen test: clicks through Scan, untick, Save in light and dark mode, at desktop and phone width.
// Start tests/ui/fake_app.py first, then: node tests/ui/smoke.cjs
// Screenshots go to tests/ui/screens/ (not committed).
const { chromium } = require('playwright');
const fs = require('fs');
const os = require('os');
const path = require('path');

const work = path.join(os.tmpdir(), 'scene-filter-ui');
const shots = path.join(__dirname, 'screens');
fs.mkdirSync(shots, { recursive: true });

async function waitFor(file) {
  for (let i = 0; i < 120; i++) {
    if (fs.existsSync(file) && fs.readFileSync(file, 'utf8').trim()) return fs.readFileSync(file, 'utf8').trim();
    await new Promise(r => setTimeout(r, 500));
  }
  throw new Error(`timed out waiting for ${file}`);
}

async function run(browser, url, video, scheme, width) {
  const page = await browser.newPage({ colorScheme: scheme, viewport: { width, height: 1000 } });
  const errors = [];
  page.on('pageerror', e => errors.push(e.message));
  await page.goto(url);
  await page.getByRole('button', { name: 'Scan movie' }).waitFor();
  // Switching off an explicit category shows a warning naming it; switching it back on clears it.
  await page.getByText('Detection settings').click();
  const lookFor = page.getByRole('checkbox', { name: 'Exposed buttocks', exact: true });
  await lookFor.click();
  await page.locator('.sf-warning').filter({ hasText: 'Exposed buttocks' }).waitFor({ timeout: 5000 });
  await lookFor.click();
  await page.locator('.sf-warning').waitFor({ state: 'detached', timeout: 5000 }).catch(() => {});
  if (await page.locator('.sf-warning').isVisible()) throw new Error('warning stayed after re-ticking');
  await page.getByText('Detection settings').click();
  await page.getByPlaceholder(/Users\/you/).fill(video);
  await page.getByRole('button', { name: 'Scan movie' }).click();
  await page.locator('.sf-count').filter({ hasText: '2' }).waitFor({ timeout: 60000 });
  if (!(await page.getByText('Double-checked with the accurate detector').isVisible())) throw new Error('badge missing');
  if (await page.getByText(/two AIs|Second opinion/).count()) throw new Error('second-opinion badge still shown');
  if (!(await page.getByText('Brighten dark scenes').count())) throw new Error('brighten setting missing');
  if ((await page.locator('.sf-list .sf-unsure').count()) !== 1) throw new Error('expected exactly one Less sure scene');
  const ticked = await page.locator('.sf-list input[type="checkbox"]').evaluateAll(els => els.map(e => e.checked));
  if (ticked.join() !== 'true,true') throw new Error(`less-sure scene should start ticked, got ${ticked}`);
  // Look closer opens a lighter (still blurred) view under that scene only; Blur again closes it.
  const light = page.locator('img[src*="_light.jpg"]');
  if (await light.first().isVisible()) throw new Error('light view open before Look closer');
  await page.getByRole('button', { name: 'Look closer' }).first().click();
  await light.first().waitFor({ state: 'visible', timeout: 5000 });
  if ((await light.evaluateAll(els => els.filter(e => e.offsetParent).length)) !== 1) throw new Error('more than one scene opened');
  await page.getByRole('button', { name: 'Blur again' }).click();
  await light.first().waitFor({ state: 'hidden', timeout: 5000 });
  if (await page.getByText('Show unblurred preview images').count()) throw new Error('old unblurred setting still there');
  if (await page.getByText('Previews', { exact: true }).count()) throw new Error('old previews strip still there');
  // Add a scene the scan missed; a typo gets a plain message first.
  const rows = () => page.locator('.sf-list .sf-item');
  await page.getByLabel('Start').fill('0:4O');
  await page.getByLabel('End').fill('0:44');
  await page.getByRole('button', { name: 'Add scene' }).click();
  await page.getByText(/Use 1:40:27/).first().waitFor({ timeout: 10000 });
  await page.getByLabel('Start').fill('0:40');
  await page.getByLabel('What was missed?').click();
  await page.getByRole('option', { name: 'Exposed buttocks' }).click();
  await page.getByLabel('More detail (optional)').click();
  await page.getByRole('option', { name: 'Side view' }).click();
  await page.getByRole('button', { name: 'Add scene' }).click();
  const mine = page.locator('.sf-list .sf-item').filter({ hasText: 'Added by you · Exposed buttocks' });
  await mine.waitFor({ timeout: 10000 });
  if ((await rows().count()) !== 3) throw new Error('added scene missing from the list');
  if (!(await mine.locator('input[type="checkbox"]').isChecked())) throw new Error('added scene not ticked');
  // Mark the first flagged scene wrong: it unticks and says why; Undo ticks it again.
  const first = rows().first();
  await first.getByRole('button', { name: 'Wrong?' }).click();
  await first.locator('[data-field="kind"]').selectOption('No nudity');
  await first.getByRole('button', { name: 'Mark wrong' }).click();
  await page.locator('.sf-wrong-tag').filter({ hasText: 'Wrong: No nudity' }).waitFor({ timeout: 10000 });
  if (await rows().first().locator('input[type="checkbox"]').isChecked()) throw new Error('wrong scene still ticked');
  await rows().first().getByRole('button', { name: 'Undo' }).click();
  await page.locator('.sf-wrong-tag').waitFor({ state: 'detached', timeout: 10000 });
  if (!(await rows().first().locator('input[type="checkbox"]').isChecked())) throw new Error('Undo did not re-tick');
  // Remove the added scene again.
  await mine.getByRole('button', { name: 'Remove this scene' }).click();
  await mine.waitFor({ state: 'detached', timeout: 10000 });
  if ((await rows().count()) !== 2) throw new Error('removed scene still listed');
  await page.locator('.sf-list').getByText(/Exposed breast/).click();   // untick the second scene
  await page.getByText('Black screen', { exact: true }).click();
  await page.getByRole('button', { name: 'Save filtered movie' }).click();
  await page.getByText(/Done\. 1 scene\(s\) filtered/).waitFor({ timeout: 60000 });
  await page.screenshot({ path: path.join(shots, `${scheme}-${width}.png`), fullPage: true });
  // Scanning again must clear the previous save message, so it can't be mistaken for the new movie's.
  await page.getByRole('button', { name: 'Scan movie' }).click();
  await page.locator('.sf-count').filter({ hasText: '2' }).waitFor({ timeout: 60000 });
  await page.waitForTimeout(500);
  if (await page.getByText(/Done\. 1 scene\(s\) filtered/).isVisible()) throw new Error('old save message still shown after a new scan');
  if (!(await page.locator('.sf-tag').first().isVisible())) throw new Error('scene rows have no pastel tag');
  // A new scan starts with every scene ticked on screen, matching what will be filtered.
  const ticks = await page.locator('.sf-list input[type="checkbox"]').evaluateAll(els => els.map(e => e.checked));
  if (ticks.join() !== 'true,true') throw new Error(`after a rescan the boxes show ${ticks} instead of all ticked`);
  if ((await light.evaluateAll(els => els.filter(e => e.offsetParent).length)) !== 0) throw new Error('light view left open after rescan');
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth);
  await page.close();
  if (overflow) throw new Error(`page scrolls sideways at ${width}px`);
  if (errors.length) throw new Error(`page errors: ${errors.join('; ')}`);
}

async function themeSwitch(browser, url) {
  const bg = p => p.evaluate(() => getComputedStyle(document.body).backgroundColor);
  const dark = p => p.evaluate(() => document.body.classList.contains('dark'));
  const DARK = 'rgb(16, 36, 26)', LIGHT = 'rgb(231, 239, 232)';
  const ctx = await browser.newContext({ colorScheme: 'light' });
  const page = await ctx.newPage();
  await page.goto(url);
  await page.locator('[data-sf-theme-toggle]').waitFor();
  if (await dark(page)) throw new Error('should start light on a light computer');
  await page.locator('[data-sf-theme-toggle]').click();
  if (!(await dark(page)) || (await bg(page)) !== DARK) throw new Error('switch did not turn on dark mode');
  await page.reload(); await page.locator('[data-sf-theme-toggle]').waitFor(); await page.waitForTimeout(800);
  if (!(await dark(page))) throw new Error('dark choice not remembered after reopening');
  await page.locator('[data-sf-theme-toggle]').click();
  if ((await dark(page)) || (await bg(page)) !== LIGHT) throw new Error('switch did not turn on light mode');
  await page.reload(); await page.locator('[data-sf-theme-toggle]').waitFor(); await page.waitForTimeout(800);
  if (await dark(page)) throw new Error('light choice not remembered after reopening');
  await page.evaluate(() => localStorage.removeItem('sf-theme'));
  await page.emulateMedia({ colorScheme: 'dark' });
  await page.reload(); await page.locator('[data-sf-theme-toggle]').waitFor(); await page.waitForTimeout(800);
  if (!(await dark(page))) throw new Error('with no saved choice it should follow a dark computer');
  await ctx.close();
}

(async () => {
  const url = await waitFor(path.join(work, 'url'));
  const video = await waitFor(path.join(work, 'video'));
  const browser = await chromium.launch();
  let failed = false;
  for (const scheme of ['light', 'dark']) {
    try {
      for (const width of [1280, 400]) await run(browser, url, video, scheme, width);
      console.log(`PASS ${scheme}`);
    } catch (e) {
      failed = true;
      console.log(`FAIL ${scheme}: ${e.message}`);
    }
  }
  try { await themeSwitch(browser, url); console.log('PASS switch'); }
  catch (e) { failed = true; console.log(`FAIL switch: ${e.message}`); }
  await browser.close();
  process.exit(failed ? 1 : 0);
})();
