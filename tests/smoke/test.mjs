import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { plans } from '../preview/check.mjs';

// Smoke suite reads the same plans fixture as the preview suite; a missing
// baseline silently drops a plan from both production and preview runs.
assert.deepEqual(Object.fromEntries(Object.entries(plans).map(([slug, [n]]) => [slug, n])), {
  'john-reading-plan': 5, 'luke-reading-plan': 9, 'mark-reading-plan': 7,
  'matthew-reading-plan': 14, 'the-gospel-takes-root': 14,
});

// The smoke runner must target gw-church.org, never preprod or web.app.
const src = readFileSync(new URL('./run.mjs', import.meta.url), 'utf8');
assert.match(src, /const ORIGIN = 'https:\/\/gw-church\.org'/, 'smoke ORIGIN must be gw-church.org');
assert.doesNotMatch(src, /preprod/, 'smoke must not reference preprod');
assert.doesNotMatch(src, /web\.app/, 'smoke must not reference web.app');

console.log('Smoke unit tests passed');
