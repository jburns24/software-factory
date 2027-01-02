import assert from 'node:assert/strict';
import { after, before, test } from 'node:test';
import { start } from './server.mjs';

let app;
before(async () => (app = await start()));
after(() => app.stop());

const potatoes = 'potatoes: peel 10 min, boil 25 min';
const meal = {
  eat: '2027-01-01T19:00:00+01:00',
  from: '2027-01-01T17:00:00+01:00',
  dishes: `${potatoes}\nbeans: boil 8 min`,
};

async function get(parameters) {
  const response = await fetch(`${app.url}/api/plan?${new URLSearchParams(parameters)}`);
  assert.match(response.headers.get('content-type'), /^application\/json/);
  return { status: response.status, body: await response.json() };
}

const step = (time, dish, name, minutes) => ({
  start: `2027-01-01T${time}:00+01:00`,
  dish,
  step: name,
  minutes,
});

test('1: one timeline for the whole meal, in order', async () => {
  const { status, body } = await get(meal);
  assert.equal(status, 200);
  assert.deepEqual(body, {
    eat: meal.eat,
    serveAt: meal.eat,
    lateMinutes: 0,
    steps: [
      step('18:25', 'potatoes', 'peel', 10),
      step('18:35', 'potatoes', 'boil', 25),
      step('18:52', 'beans', 'boil', 8),
    ],
  });
});

test('1: without from, the current time is used', async () => {
  const soon = new Date(Date.now() + 60_000).toISOString().replace(/:\d\d\.\d+Z$/, ':00Z');
  const { body } = await get({ eat: soon, dishes: potatoes });
  const first = new Date(body.steps[0].start).getTime();
  assert.ok(first >= Date.now() - 1000 && first <= Date.now() + 61_000, body.steps[0].start);
  assert.ok(body.lateMinutes >= 34);
});

test('2: shortly after midnight, in the offset of eat', async () => {
  const { body } = await get({
    eat: '2027-01-02T00:20:00+01:00',
    from: '2027-01-01T22:00:00Z',
    dishes: potatoes,
  });
  assert.deepEqual(
    body.steps.map((s) => s.start),
    ['2027-01-01T23:45:00+01:00', '2027-01-01T23:55:00+01:00'],
  );
  assert.equal(body.serveAt, '2027-01-02T00:20:00+01:00');
  const utc = await get({ eat: '2027-01-01T19:00:00Z', from: '2027-01-01T17:00:00+01:00', dishes: potatoes });
  assert.equal(utc.body.eat, '2027-01-01T19:00:00+00:00');
  assert.equal(utc.body.steps[0].start, '2027-01-01T18:25:00+00:00');
});

test('3: too late says how late, and shows no time in the past', async () => {
  const { body } = await get({ ...meal, from: '2027-01-01T18:40:30+01:00' });
  assert.equal(body.lateMinutes, 16);
  assert.equal(body.serveAt, '2027-01-01T19:16:00+01:00');
  assert.deepEqual(
    body.steps.map((s) => s.start.slice(11, 16)),
    ['18:41', '18:51', '19:08'],
  );
  assert.equal((await get({ ...meal, from: '2027-01-01T18:25:00+01:00' })).body.lateMinutes, 0);
  assert.equal((await get({ ...meal, from: '2027-01-01T18:25:00.001+01:00' })).body.lateMinutes, 1);
});

test('4: the ways to write a duration', async () => {
  for (const dishes of [
    'rice: 1 h 30 min',
    'rice: 90min',
    'rice: cook 90 minutes',
    'rice: 1hr 30m',
    'rice: 1 HOUR 30 Mins',
    '\n  rice :  cook   90 minute \r\n\n',
  ]) {
    const { status, body } = await get({ ...meal, dishes });
    assert.equal(status, 200, dishes);
    assert.deepEqual(
      body.steps.map((s) => [s.dish, s.step, s.minutes]),
      [['rice', 'cook', 90]],
      dishes,
    );
  }
  assert.equal((await get({ ...meal, dishes: 'stock: simmer 2 hours' })).body.steps[0].minutes, 120);
});

const name = (length) => 'é'.repeat(length);
const lines = (count, line) => Array.from({ length: count }, (_, i) => line(i)).join('\n');
const steps = (count, minutes = 1) => Array(count).fill(`${minutes} min`).join(', ');
const text = (length) => {
  const dish = 'a: 1 min';
  return dish + '\n'.repeat(length - dish.length);
};

test('4: bad input', async () => {
  const { eat, dishes } = meal;
  const bad = [
    ['no eat', { dishes }, null],
    ['empty eat', { eat: '', dishes }, null],
    ['no dishes', { eat }, null],
    ['empty dishes', { eat, dishes: '' }, null],
    ['blank dishes', { eat, dishes: ' \n ' }, null],
    ['eat without seconds', { eat: '2027-01-01T19:00+01:00', dishes }, null],
    ['eat without offset', { eat: '2027-01-01T19:00:00', dishes }, null],
    ['eat that is no date', { eat: '2027-02-30T19:00:00Z', dishes }, null],
    ['offset out of range', { eat: '2027-01-01T19:00:00+99:00', dishes }, null],
    ['from without offset', { ...meal, from: '2027-01-01T17:00:00' }, null],
    ['empty from', { ...meal, from: '' }, null],
    ['eat with seconds', { eat: '2027-01-01T19:00:30+01:00', dishes }, null],
    ['eat with a fraction', { eat: '2027-01-01T19:00:00.000+01:00', dishes }, null],
    ['13 dishes', { eat, dishes: lines(13, () => 'a: 1 min') }, 13],
    ['11 steps', { eat, dishes: `a: ${steps(11)}` }, 1],
    ['dish name of 41', { eat, dishes: `${name(41)}: 1 min` }, 1],
    ['step name of 41', { eat, dishes: `a: ${name(41)} 1 min` }, 1],
    ['comma in a dish name', { eat, dishes: 'a, b: 1 min' }, 1],
    ['colon in a step name', { eat, dishes: 'a: b: 1 min' }, 1],
    ['step of 721', { eat, dishes: 'a: 721 min' }, 1],
    ['step of a huge number', { eat, dishes: 'a: 99999999999999999999 h' }, 1],
    ['dish of 1441', { eat, dishes: 'a: 720 min, 720 min, 1 min' }, 1],
    ['text of 2001', { eat, dishes: text(2001) }, null],
    ['no colon', { eat, dishes: `${potatoes}\n\nbeans 8 min` }, 3],
    ['no dish name', { eat, dishes: ': 8 min' }, 1],
    ['no steps', { eat, dishes: 'a:' }, 1],
    ['empty step', { eat, dishes: 'a: 1 min,' }, 1],
    ['no duration', { eat, dishes: 'a: boil' }, 1],
    ['no unit', { eat, dishes: 'a: boil 8' }, 1],
    ['zero', { eat, dishes: 'a: boil 0 min' }, 1],
    ['decimal', { eat, dishes: 'a: boil 1.5 h' }, 1],
    ['decimal with a comma', { eat, dishes: 'a: boil 1,5 h' }, 1],
    ['unknown unit', { eat, dishes: 'a: boil 8 sec' }, 1],
    ['a time the program does not know', { eat, dishes: 'a: roast 2 hrs 15 mins' }, 1],
    ['negative', { eat, dishes: 'a: boil -8 min' }, 1],
  ];
  for (const [what, parameters, line] of bad) {
    const { status, body } = await get(parameters);
    assert.equal(status, 400, what);
    assert.deepEqual(Object.keys(body), ['error', 'line'], what);
    assert.ok(body.error, what);
    assert.equal(body.line, line, what);
  }
  const plain = await fetch(`${app.url}/api/plan?eat=${meal.eat}&dishes=a%3A%201%20min`);
  assert.equal(plain.status, 400, 'an unencoded + arrives as a space');
});

test('4: exactly at each limit', async () => {
  for (const dishes of [
    lines(12, () => 'a: 1 min'),
    `a: ${steps(10)}`,
    `${name(40)}: ${name(40)} 1 min`,
    'a: 720 min',
    'a: 12 h, 12 h',
    text(2000),
  ]) {
    assert.equal((await get({ ...meal, dishes })).status, 200, dishes.slice(0, 60));
  }
});

test('4: only GET', async () => {
  assert.equal((await fetch(`${app.url}/api/plan`, { method: 'POST' })).status, 405);
});

test('health', async () => {
  assert.equal((await fetch(`${app.url}/healthz`)).status, 200);
});
