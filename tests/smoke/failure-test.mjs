import assert from 'node:assert/strict';
import { mkdtempSync, writeFileSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { spawnSync } from 'node:child_process';

// Build a fixture that overflows the desktop viewport horizontally.
// No site nav or reading-plan content is present, so only the home-overflow
// check fires — keeping the failure scenario narrow and predictable.
const dir = mkdtempSync(join(tmpdir(), 'smoke-fail-'));
try {
  writeFileSync(join(dir, 'index.html'),
    '<html><body><div style="width:9999px;height:1px"></div></body></html>');

  const result = spawnSync('node', ['tests/smoke/run.mjs', '--fixtures'], {
    env: { ...process.env, SMOKE_FIXTURES_DIR: dir },
    encoding: 'utf8',
    timeout: 60_000,
  });

  assert.ok(!result.error, 'smoke subprocess error: ' + (result.error?.message ?? 'unknown'));
  const code = result.status ?? 1;
  const out = (result.stdout ?? '') + (result.stderr ?? '');

  // Must exit non-zero.
  assert.equal(code, 1, 'smoke runner must exit 1 on failure (got ' + code + ')');

  // Must report the exact failing stage and reason code.
  // desktop runs before mobile; john-reading-plan is first in plans.json.
  assert.match(out, /Failed desktop \/ john-reading-plan \/ home overflow/,
    'stderr must report exact stage and reason; got: ' + out.slice(0, 300));

  // Must not include raw page content or internal error details.
  assert.doesNotMatch(out, /<html|outerHTML|innerHTML|document\.body/,
    'output must not include raw page content');

  // Total output must be bounded to a few lines.
  assert.ok(out.length < 4000, 'output must not include large blobs; length=' + out.length);
} finally {
  try { rmSync(dir, { recursive: true }); } catch {}
}

console.log('Smoke failure tests passed');
