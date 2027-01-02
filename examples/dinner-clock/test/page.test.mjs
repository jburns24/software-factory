import assert from 'node:assert/strict';
import { after, before, beforeEach, afterEach, test } from 'node:test';
import { chromium } from 'playwright';
import { start } from './server.mjs';

let app;
let browser;
const open = [];
before(async () => {
  app = await start();
  browser = await chromium.launch();
});
after(async () => {
  await browser.close();
  app.stop();
});

let problems;
beforeEach(() => (problems = []));
afterEach(async () => {
  for (const context of open.splice(0)) await context.close();
  assert.deepEqual(problems, [], 'the page had script errors or dialogs');
});

const potatoes = 'potatoes: peel 10 min, boil 25 min';
const meal = `${potatoes}\nbeans: boil 8 min`;

// A browser with its own clock, which stands still until the test moves it.
async function visit(now, { zone = 'Europe/Amsterdam', path = '/', prepare, ...options } = {}) {
  const context = await browser.newContext({ timezoneId: zone, ...options });
  context.setDefaultTimeout(5000);
  open.push(context);
  const page = await context.newPage();
  page.on('pageerror', (error) => problems.push(error.message));
  page.on('dialog', (dialog) => {
    problems.push(`dialog: ${dialog.message()}`);
    return dialog.dismiss();
  });
  await page.clock.install({ time: new Date(now).getTime() - 1000 });
  await page.clock.pauseAt(new Date(now));
  if (prepare) await page.addInitScript(prepare);
  await page.goto(app.url + path);
  return page;
}

const id = (page, name) => page.getByTestId(name);

async function cook(page, eat, dishes) {
  await page.locator('input[type=time][name=eat]').fill(eat);
  await page.locator('textarea[name=dishes]').fill(dishes);
  await page.getByRole('button', { name: 'Plan', exact: true }).click();
  await id(page, 'timeline').waitFor();
}

const shown = (page) =>
  id(page, 'step').evaluateAll((items) =>
    items.map((item) => item.querySelector('time').textContent + ' ' + item.querySelector('.what').textContent),
  );
const times = async (page) => (await shown(page)).map((line) => line.slice(0, 5));
const instants = (page) =>
  id(page, 'step').evaluateAll((items) => items.map((item) => item.dataset.start));

const evening = '2027-01-01T17:00:00+01:00';

test('5: the steps in the order of the API, with 24-hour times', async () => {
  const page = await visit(evening);
  assert.equal(await page.locator('textarea').getAttribute('placeholder'), potatoes);
  await cook(page, '19:00', meal);
  assert.deepEqual(await shown(page), [
    '18:25 potatoes: peel, 10 min',
    '18:35 potatoes: boil, 25 min',
    '18:52 beans: boil, 8 min',
  ]);
  assert.match(await id(page, 'serve').textContent(), /19:00 today/);
  assert.equal(await id(page, 'late').isVisible(), false);
});

test('5: eating shortly after midnight is tomorrow', async () => {
  const page = await visit('2027-01-01T23:00:00+01:00');
  await cook(page, '00:20', potatoes);
  assert.match(await id(page, 'serve').textContent(), /00:20 tomorrow/);
  assert.deepEqual(await times(page), ['23:45', '23:55']);
});

test('5: a time that just passed means too late, not tomorrow', async () => {
  const page = await visit('2027-01-01T19:05:00+01:00');
  await cook(page, '19:00', potatoes);
  assert.match(await id(page, 'late').textContent(), /40 min/);
  assert.match(await id(page, 'serve').textContent(), /19:40 today/);
  assert.deepEqual(await times(page), ['19:05', '19:15']);
});

test('5: the night the clock goes forward', async () => {
  const page = await visit('2027-03-28T00:30:00+01:00');
  await cook(page, '03:30', 'roast: 120 min');
  assert.deepEqual(await times(page), ['00:30']);
  assert.equal(await id(page, 'late').isVisible(), false);
});

test('5: a time that happens twice means the first one that is not long ago', async () => {
  // The clock goes back at 03:00 on 2027-10-31, so 02:30 comes twice.
  const page = await visit('2027-10-31T02:45:00+02:00');
  await cook(page, '02:30', 'toast: 5 min');
  assert.match(new URL(page.url()).searchParams.get('eat'), /^2027-10-31T02:30:00\+02:00$/);
});

test('5: a time that the clocks skip is not turned into another time', async () => {
  // The clock goes from 02:00 to 03:00 on 2027-03-28, so there is no 02:30 that night.
  for (const [now, serve] of [
    ['2027-03-28T00:30:00+01:00', /02:30 tomorrow/],
    ['2027-03-27T23:00:00+01:00', /02:30 on Mon,? 29 Mar/],
  ]) {
    const page = await visit(now);
    await cook(page, '02:30', 'toast: 5 min');
    assert.match(await id(page, 'serve').textContent(), serve);
    assert.equal(new URL(page.url()).searchParams.get('eat'), '2027-03-29T02:30:00+02:00');
  }
});

test('6: the address holds the plan, and another visitor sees the same', async () => {
  const page = await visit(evening);
  await cook(page, '19:00', meal);
  const address = new URL(page.url());
  assert.equal(address.searchParams.get('eat'), '2027-01-01T19:00:00+01:00');
  assert.equal(address.searchParams.get('from'), '2027-01-01T17:00:00+01:00');
  assert.equal(address.searchParams.get('dishes'), meal);

  const other = await visit('2027-01-01T17:10:00+01:00', {
    zone: 'Europe/London',
    path: address.pathname + address.search,
  });
  await id(other, 'timeline').waitFor();
  assert.deepEqual(await instants(other), await instants(page));
  assert.deepEqual(await times(other), ['17:25', '17:35', '17:52']);
  assert.equal(await other.locator('input[name=eat]').inputValue(), '18:00');
  assert.equal(await other.locator('textarea').inputValue(), meal);
});

test('6: a link without from gets one, and a reload shows the same plan', async () => {
  const query = new URLSearchParams({ eat: '2027-01-01T17:10:00+01:00', dishes: potatoes });
  const page = await visit(evening, { path: `/?${query}` });
  await id(page, 'timeline').waitFor();
  assert.equal(new URL(page.url()).searchParams.get('from'), '2027-01-01T17:00:00+01:00');
  const first = await instants(page);
  await page.clock.fastForward('05:00');
  await page.reload();
  await id(page, 'timeline').waitFor();
  assert.deepEqual(await instants(page), first);
});

test('6: share uses the phone when it can', async () => {
  const page = await visit(evening, {
    prepare: () => {
      navigator.share = async (data) => (window.shared = data);
    },
  });
  await cook(page, '19:00', meal);
  await id(page, 'share').click();
  assert.equal((await page.evaluate(() => window.shared)).url, page.url());
});

test('6: share copies the link otherwise', async () => {
  const page = await visit(evening, {
    permissions: ['clipboard-read', 'clipboard-write'],
    prepare: () => Object.defineProperty(Navigator.prototype, 'share', { value: undefined }),
  });
  await cook(page, '19:00', meal);
  await id(page, 'share').click();
  await page.getByText('Link copied').waitFor();
  assert.equal(await page.evaluate(() => navigator.clipboard.readText()), page.url());
});

test('7: an open plan keeps its times, and says when you are late', async () => {
  const page = await visit(evening);
  await cook(page, '19:00', potatoes);
  await page.clock.fastForward('01:20:00'); // 18:20
  assert.equal(await id(page, 'warn-late').isVisible(), false);
  const states = () => id(page, 'step').evaluateAll((items) => items.map((item) => item.dataset.state));
  assert.deepEqual(await states(), ['next', 'next']);

  await page.clock.fastForward('10:00'); // 18:30
  assert.deepEqual(await times(page), ['18:25', '18:35']);
  assert.deepEqual(await states(), ['passed', 'next']);
  assert.match(await id(page, 'warn-late').textContent(), /dinner is 5 min late/);

  await id(page, 'replan').click();
  await id(page, 'serve').getByText('19:05').waitFor();
  assert.deepEqual(await times(page), ['18:30', '18:40']);
  assert.equal(new URL(page.url()).searchParams.get('from'), '2027-01-01T18:30:00+01:00');
  assert.equal(await id(page, 'warn-late').isVisible(), false);

  await page.clock.fastForward('35:00'); // 19:05
  assert.equal(await id(page, 'over').isVisible(), true);
  assert.equal(await id(page, 'warn-late').isVisible(), false);
  assert.equal(await id(page, 'replan').isVisible(), false);
});

test('7: the warning starts two minutes after the first step, and the page moves on by itself', async () => {
  const page = await visit(evening);
  await cook(page, '19:00', potatoes);
  await page.clock.fastForward('01:26:45'); // 18:26:45
  assert.equal(await id(page, 'warn-late').isVisible(), false);
  await page.clock.runFor(15_000); // 18:27
  assert.match(await id(page, 'warn-late').textContent(), /dinner is 2 min late/);
  await page.clock.runFor(33 * 60_000); // 19:00
  assert.equal(await id(page, 'over').isVisible(), true);
  assert.equal(await id(page, 'replan').isVisible(), false);
});

test('8: made for a phone', async () => {
  const page = await visit(evening, { viewport: { width: 360, height: 740 }, hasTouch: true, isMobile: true });
  const long = 'x'.repeat(40);
  await page.locator('input[name=eat]').fill('19:00');
  await page.locator('textarea').fill(`${meal}\nrice: 20 min\n${long}: ${long} 5 min`);
  await page.getByRole('button', { name: 'Plan', exact: true }).tap();
  await id(page, 'timeline').waitFor();

  const size = await page.evaluate(() => ({
    wide: document.documentElement.scrollWidth,
    body: parseFloat(getComputedStyle(document.body).fontSize),
    text: [...document.querySelectorAll('body *')]
      .filter((e) => e.checkVisibility() && [...e.childNodes].some((n) => n.nodeType === 3 && n.data.trim()))
      .map((e) => parseFloat(getComputedStyle(e).fontSize)),
    times: [...document.querySelectorAll('[data-testid=step] time')].map((e) =>
      parseFloat(getComputedStyle(e).fontSize),
    ),
    controls: [...document.querySelectorAll('button, input, textarea')]
      .filter((e) => e.checkVisibility())
      .map((e) => e.getBoundingClientRect())
      .map((box) => Math.min(box.width, box.height)),
    top: document.querySelector('[data-testid=timeline]').getBoundingClientRect().top,
  }));
  assert.ok(size.wide <= 360, `scrolls sideways: ${size.wide}`);
  assert.ok(size.body >= 20 && Math.min(...size.text) >= 20, `small text: ${Math.min(...size.text)}`);
  assert.equal(size.times.length, 5);
  assert.ok(Math.min(...size.times) >= 28);
  assert.equal(size.controls.length, 4);
  assert.ok(Math.min(...size.controls) >= 48, `small control: ${size.controls}`);
  assert.ok(size.top >= -1 && size.top < 200, `timeline not in view: ${size.top}`);
});

test('8: on narrow phones every step time stays on one line', async () => {
  // Ordinary names that are longer than the screen is wide, and one that cannot break at a space.
  const dishes = `chicken thighs: season 5 min, roast 45 min\nroast chicken: 90 min\n${'x'.repeat(40)}: 5 min`;
  for (const width of [320, 360, 390]) {
    const page = await visit(evening, { viewport: { width, height: 740 }, hasTouch: true, isMobile: true });
    await cook(page, '19:00', dishes);

    const { wide, lines } = await page.evaluate(() => ({
      wide: document.documentElement.scrollWidth,
      lines: [...document.querySelectorAll('[data-testid=step] time')].map((time) => {
        const range = document.createRange();
        range.selectNodeContents(time);
        return new Set([...range.getClientRects()].map((box) => Math.round(box.top))).size;
      }),
    }));
    assert.deepEqual(lines, [1, 1, 1, 1], `a time is broken at ${width} px`);
    assert.ok(wide <= width, `scrolls sideways at ${width} px: ${wide}`);
  }
});

test('9: names from a link are only text', async () => {
  const markup = '<img src=x onerror=alert(1)>';
  const query = new URLSearchParams({
    eat: '2027-01-01T19:00:00+01:00',
    from: evening,
    dishes: `${markup}: ${markup} 5 min`,
  });
  const page = await visit(evening, { path: `/?${query}` });
  await id(page, 'timeline').waitFor();
  assert.deepEqual(await shown(page), [`18:55 ${markup}: ${markup}, 5 min`]);
  assert.equal(await page.locator('img').count(), 0);
});

test('9: a bad link says why, and keeps the dishes', async () => {
  const query = new URLSearchParams({ eat: 'dinner time', dishes: meal });
  const page = await visit(evening, { path: `/?${query}` });
  await id(page, 'error').waitFor();
  assert.match(await id(page, 'error').textContent(), /eat must be a time/);
  assert.equal(await page.locator('textarea').inputValue(), meal);
  assert.equal(await id(page, 'timeline').isVisible(), false);
});

test('9: a mistake after a plan removes the timeline', async () => {
  const page = await visit(evening);
  await cook(page, '19:00', meal);
  await page.locator('textarea').fill('potatoes 10 min');
  await page.getByRole('button', { name: 'Plan', exact: true }).click();
  await id(page, 'error').waitFor();
  assert.equal(await id(page, 'timeline').isVisible(), false);
});
