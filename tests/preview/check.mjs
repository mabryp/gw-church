import { createHash } from 'node:crypto';
import { readFileSync } from 'node:fs';

export const plans = JSON.parse(readFileSync(new URL('./plans.json', import.meta.url)));
export function check(ok, code) {
  if (!ok) throw new Error(code);
}

export function previewOrigin(url) {
  check(/^https:\/\/gw-church-preprod--[a-z0-9-]+\.web\.app\/?$/.test(url), 'preview URL');
  return new URL(url).origin;
}

// Pin the ordered dates, readings and destinations independently of the deployed DOM.
export function digest(rows) {
  return createHash('sha256').update(JSON.stringify(rows)).digest('hex');
}

export function schedule(rows, [count, expected]) {
  check(rows.length === count && rows.every(w => w.days.length === 5), 'week/day count');
  check(digest(rows) === expected, 'schedule or destination');
}

export async function inspect(page, origin, mobile, slug, expected) {
  const path = '/reading-plan/' + slug;
  check((await page.goto(origin)).ok(), 'home');
  const fits = () => document.documentElement.scrollWidth <= innerWidth + 1;
  check(await page.evaluate(fits), 'home overflow');
  if (mobile) await page.locator('.nav-toggle').tap();
  else await page.locator('.site-nav > ul > li > a', { hasText: /^Reading Plan$/ }).hover();
  const link = page.locator(`.site-nav ul ul a[href="${path}"]`);
  if (mobile) await link.tap();
  else await link.click();
  await page.waitForURL(origin + path);
  check(await page.evaluate(fits), 'page overflow');
  const iframe = page.locator('.embed-frame iframe');
  await iframe.scrollIntoViewIfNeeded();
  const frame = await (await iframe.elementHandle()).contentFrame();
  await frame.locator('.print-btn').waitFor();
  check([origin + '/embeds/' + slug, origin + '/embeds/' + slug + '.html'].includes(frame.url()), 'frame URL');
  await frame.evaluate(() => document.fonts.ready.then(() => true));
  await frame.waitForFunction(() => document.documentElement.scrollHeight <= innerHeight + 1);
  check(await iframe.isVisible() && await frame.evaluate(fits) && await iframe.evaluate(el =>
    Math.abs(el.clientWidth - el.parentElement.clientWidth) <= 1
  ), 'frame layout');
  check(await frame.locator('.day span').evaluateAll(days => days.every(d =>
    d.checkVisibility({ visibilityProperty: true }) && d.getBoundingClientRect().width > 0
  )), 'frame layout');
  const rows = await frame.locator('.week').evaluateAll(weeks => weeks.map(w => ({
    number: w.querySelector('.week-number span')?.textContent.trim(),
    date: w.querySelector('.date')?.textContent.trim(),
    days: [...w.querySelectorAll('.day')].map(d => [
      d.querySelector('strong')?.textContent.trim(), d.querySelector('span')?.textContent.trim(),
      d.querySelector('a')?.href ?? '',
    ]),
    quiz: w.querySelector('.quiz-btn')?.href ?? '',
  })));
  schedule(rows, expected);
  await page.emulateMedia({ media: 'print' });
  check(await frame.evaluate(fits) && await frame.evaluate(() =>
    !document.querySelector('.print-btn').getClientRects().length &&
    [...document.querySelectorAll('.week')].every(w => getComputedStyle(w).breakInside === 'avoid') &&
    [...document.querySelectorAll('.day')].every(d => d.getClientRects().length) &&
    ![...document.querySelectorAll('.quiz-btn')].some(q => q.getClientRects().length)
  ), 'print layout');
  await page.emulateMedia({ media: 'screen' });
}
