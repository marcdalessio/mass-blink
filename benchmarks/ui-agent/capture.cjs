// Reproduce a capture of one of the original UI benchmark variants.
const path = require('node:path');
const {pathToFileURL} = require('node:url');
const {chromium} = require(process.env.PLAYWRIGHT_MODULE || 'playwright');
const tasks = {'task-citrine': {width: 1280, height: 800}, 'task-lantern': {width: 390, height: 844}};
const variants = ['initial', 'reference', 'visual-only', 'mass-blink', 'visual-only-luna', 'mass-blink-luna'];

async function main() {
  const [task, variant, dest] = process.argv.slice(2);
  if (!tasks[task] || !variants.includes(variant) || !dest) {
    throw new Error(`Usage: node capture.cjs <task-citrine|task-lantern> <${variants.join('|')}> <output.png>`);
  }
  const browser = await chromium.launch({
    ...(process.env.CHROMIUM_PATH ? {executablePath: process.env.CHROMIUM_PATH} : {}),
    headless: true,
    args: ['--disable-lcd-text', '--font-render-hinting=none', '--hide-scrollbars'],
  });
  try {
    const context = await browser.newContext({viewport: tasks[task], deviceScaleFactor: 1,
      locale: 'en-GB', timezoneId: 'UTC', colorScheme: 'light', reducedMotion: 'reduce'});
    const page = await context.newPage();
    const url = pathToFileURL(path.resolve(__dirname, 'fixtures', task, variant, 'index.html')).href;
    await page.goto(url, {waitUntil: 'load'});
    await page.evaluate(async () => {await document.fonts.ready; window.scrollTo(0, 0);});
    await page.screenshot({path: path.resolve(dest), animations: 'disabled', caret: 'hide', fullPage: false});
    await context.close();
  } finally {
    await browser.close();
  }
}
main().catch(error => {console.error(error); process.exitCode = 1;});
