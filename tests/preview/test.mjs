import assert from 'node:assert/strict';
import { digest, plans, previewOrigin, schedule } from './check.mjs';

// A missing baseline must not silently remove a plan from both browser runs.
assert.deepEqual(Object.fromEntries(Object.entries(plans).map(([slug, [n]]) => [slug, n])), {
  'john-reading-plan': 5, 'luke-reading-plan': 9, 'mark-reading-plan': 7,
  'matthew-reading-plan': 14, 'the-gospel-takes-root': 14,
});
const host = 'https://gw-church-preprod--pr7-example.web.app';
assert.equal(previewOrigin(host + '/'), host);
for (const bad of [undefined, '', host + '.invalid', host + '/path', host + '?q=x',
  'https://gw-church-preprod.web.app', 'https://gw-church.web.app', host.replace('https:', 'http:')]) {
  assert.throws(() => previewOrigin(bad), /preview URL/);
}
const days = Array.from('ABCDE', d => [d, 'Reading ' + d, 'https://example.invalid/' + d]);
const rows = [{ number: '1', date: 'Jan 4', days, quiz: '' }];
const expected = [1, digest(rows)];
schedule(rows, expected);
for (const breakPlan of [
  r => r.pop(), r => r[0].days.pop(), r => r[0].days.reverse(),
  r => r[0].days[1] = r[0].days[0], r => r[0].days[2][2] += '/wrong',
  r => r[0].date = '', r => r[0].quiz = 'https://example.invalid',
]) {
  const broken = structuredClone(rows);
  breakPlan(broken);
  assert.throws(() => schedule(broken, expected), /count|destination/);
}
console.log('Preview URL and synthetic schedule tests passed');
