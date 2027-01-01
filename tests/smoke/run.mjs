import { check, inspect, plans } from '../preview/check.mjs';

const ORIGIN = 'https://gw-church.org';
const MAX_ATTEMPTS = 3;
const RETRY_MS = 30_000;
const fixturesDir = process.env.SMOKE_FIXTURES_DIR ?? 'site';

const sleep = ms => new Promise(r => setTimeout(r, ms));
let stage = 'setup';
let browser;

async function run(local) {
  for (const mobile of [false, true]) {
    const device = mobile ? 'mobile' : 'desktop';
    const context = await browser.newContext({
      viewport: mobile ? { width: 390, height: 844 } : { width: 1440, height: 900 },
      isMobile: mobile, hasTouch: mobile, serviceWorkers: 'block', acceptDownloads: false,
    });
    try {
      let clean = true;
      context.on('weberror', () => { clean = false; });
      context.on('console', msg => { if (msg.type() === 'error') clean = false; });
      await context.routeWebSocket('**/*', socket => socket.close());
      await context.route('**/*', async route => {
        const request = route.request();
        const url = new URL(request.url());
        const path = url.pathname.replace(/\.html$/, '');
        const slug = path.split('/').at(-1);
        // Allow only static reads. Strip queries and stub third-party resources.
        const allowed = ['/', '/css/style.css', '/embeds/reading-plan.css', '/assets/home.png'].includes(path)
          || (Object.hasOwn(plans, slug) && ['/reading-plan/' + slug, '/embeds/' + slug].includes(path));
        if (request.method() !== 'GET' || url.origin !== ORIGIN || !allowed) {
          if (request.method() !== 'GET') clean = false;
          return route.fulfill({ status: 200, contentType: request.resourceType() === 'stylesheet'
            ? 'text/css' : 'text/html', body: '' });
        }
        try {
          if (local) {
            const file = path === '/' ? '/index.html' : path.startsWith('/reading-plan/')
              ? path + '/index.html' : Object.hasOwn(plans, slug) ? path + '.html' : path;
            return await route.fulfill({ path: fixturesDir + file });
          }
          const get = u => route.fetch({ url: u, maxRedirects: 0, timeout: 15000 });
          let response = await get(ORIGIN + url.pathname);
          // Firebase cleanUrls may redirect an embed to its extensionless path.
          if ([301, 302, 307, 308].includes(response.status())) {
            const target = new URL(response.headers().location, ORIGIN + url.pathname);
            check(url.pathname === path + '.html' && target.href === ORIGIN + path, 'redirect');
            response = await get(target.href);
          }
          check(response.ok(), 'response');
          await route.fulfill({ response });
        } catch {
          clean = false;
          await route.abort();
        }
      });
      const page = await context.newPage();
      page.setDefaultTimeout(15000);
      for (const [slug, expected] of Object.entries(plans)) {
        stage = device + ' / ' + slug;
        await inspect(page, ORIGIN, mobile, slug, expected);
        check(clean, 'runtime error');
        console.log('Passed ' + stage);
      }
    } finally {
      await context.close();
    }
  }
}

try {
  const local = process.argv[2] === '--fixtures';
  const attempts = local ? 1 : MAX_ATTEMPTS;
  stage = 'Playwright import';
  const { chromium } = await import('playwright');
  stage = 'Chromium launch';
  browser = await chromium.launch();
  let lastError;
  for (let attempt = 1; attempt <= attempts; attempt++) {
    try {
      await run(local);
      lastError = undefined;
      break;
    } catch (error) {
      lastError = error;
      if (attempt < attempts) {
        console.error('Attempt ' + attempt + '/' + attempts + ' failed at ' + stage + ' — retrying in ' + (RETRY_MS / 1000) + 's');
        await sleep(RETRY_MS);
      }
    }
  }
  if (lastError) {
    const reason = ['home', 'home overflow', 'page overflow', 'frame layout', 'frame URL',
      'week/day count', 'schedule or destination', 'print layout', 'runtime error', 'response', 'redirect'].find(s => s === lastError.message);
    console.error('Failed ' + stage + ' / ' + (reason ?? 'browser or navigation'));
    process.exitCode = 1;
  }
} catch (error) {
  const reason = ['home', 'home overflow', 'page overflow', 'frame layout', 'frame URL',
    'week/day count', 'schedule or destination', 'print layout', 'runtime error', 'response', 'redirect'].find(s => s === error.message);
  console.error('Failed ' + stage + ' / ' + (reason ?? 'browser or navigation'));
  process.exitCode = 1;
} finally {
  await browser?.close();
}
