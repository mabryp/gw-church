import { check, inspect, plans, previewOrigin } from './check.mjs';

let stage = 'setup';
let browser;
try {
  const local = process.argv[2] === '--fixtures';
  const origin = local ? 'https://fixture.invalid' : previewOrigin(process.env.PREVIEW_URL);
  stage = 'Playwright import';
  const { chromium } = await import('playwright');
  stage = 'Chromium launch';
  browser = await chromium.launch();
  for (const mobile of [false, true]) {
    const device = mobile ? 'mobile' : 'desktop';
    const context = await browser.newContext({
      viewport: mobile ? { width: 390, height: 844 } : { width: 1440, height: 900 },
      isMobile: mobile, hasTouch: mobile, serviceWorkers: 'block', acceptDownloads: false,
    });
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
      if (request.method() !== 'GET' || url.origin !== origin || !allowed) {
        if (request.method() !== 'GET') clean = false;
        return route.fulfill({ status: 200, contentType: request.resourceType() === 'stylesheet'
          ? 'text/css' : 'text/html', body: '' });
      }
      try {
        if (local) {
          const file = path === '/' ? '/index.html' : path.startsWith('/reading-plan/')
            ? path + '/index.html' : Object.hasOwn(plans, slug) ? path + '.html' : path;
          return await route.fulfill({ path: 'site' + file });
        }
        const get = url => route.fetch({ url, maxRedirects: 0, timeout: 15000 });
        let response = await get(origin + url.pathname);
        // Firebase cleanUrls may redirect an embed to its extensionless path.
        if ([301, 302, 307, 308].includes(response.status())) {
          const target = new URL(response.headers().location, origin + url.pathname);
          check(url.pathname === path + '.html' && target.href === origin + path, 'redirect');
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
      await inspect(page, origin, mobile, slug, expected);
      check(clean, 'runtime error');
      console.log('Passed ' + stage);
    }
    await context.close();
  }
} catch (error) {
  // Playwright errors can include page text, URLs and console output.
  const reason = ['preview URL', 'home overflow', 'page overflow', 'frame layout', 'frame URL',
    'week/day count', 'schedule or destination', 'print layout', 'runtime error'].find(s => s === error.message);
  console.error('Failed ' + stage + ' / ' + (reason ?? 'browser or navigation'));
  process.exitCode = 1;
} finally {
  await browser?.close();
}
