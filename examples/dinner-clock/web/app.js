// The page asks /api/plan and shows the answer. All planning happens there.
const form = document.querySelector('form');
const find = (name) => document.querySelector(`[data-testid=${name}]`);
const timeline = find('timeline');
const list = timeline.querySelector('ol');
const shared = timeline.querySelector('.shared');

let plan; // the answer on the screen, and the parameters that it came from
let asked = 0;

const two = (number) => String(number).padStart(2, '0');
const clock = (date) => `${two(date.getHours())}:${two(date.getMinutes())}`;

// RFC 3339 in the viewer's zone.
function instant(date) {
  const offset = -date.getTimezoneOffset();
  const sign = offset < 0 ? '-' : '+';
  const day = `${date.getFullYear()}-${two(date.getMonth() + 1)}-${two(date.getDate())}`;
  const time = `${clock(date)}:${two(date.getSeconds())}`;
  return `${day}T${time}${sign}${two(Math.floor(Math.abs(offset) / 60))}:${two(Math.abs(offset) % 60)}`;
}

// A typed time means its first occurrence that is not more than 4 hours ago.
function occurrence(typed, now) {
  const [hours, minutes] = typed.split(':').map(Number);
  const earliest = Math.floor(now / 60000) * 60000 - 4 * 3600000;
  const found = [];
  // Up to the day after tomorrow: tonight the clock may have passed this time, and tomorrow may skip it.
  for (const days of [-1, 0, 1, 2]) {
    const first = new Date(now.getFullYear(), now.getMonth(), now.getDate() + days, hours, minutes);
    // When the clock goes back, the same time comes a second time, half an hour or an hour later.
    // When it goes forward, a skipped time turns into another one here, and does not count.
    for (const later of [0, 30, 60]) {
      const date = new Date(first.getTime() + later * 60000);
      if (clock(date) === typed) found.push(date);
    }
  }
  return found.filter((date) => date >= earliest).sort((a, b) => a - b)[0];
}

function dayName(date, now) {
  const number = (d) => Date.UTC(d.getFullYear(), d.getMonth(), d.getDate()) / 86400000;
  const away = number(date) - number(now);
  if (away === 0) return 'today';
  if (away === 1) return 'tomorrow';
  return `on ${date.toLocaleDateString('en-GB', { weekday: 'short', day: 'numeric', month: 'short' })}`;
}

function element(tag, text, properties = {}) {
  return Object.assign(document.createElement(tag), { textContent: text, ...properties });
}

function fail(message) {
  Object.assign(find('error'), { textContent: message, hidden: false });
  find('error').scrollIntoView({ block: 'nearest' });
}

async function show(parameters) {
  const mine = ++asked;
  find('error').hidden = true;
  let response;
  let body;
  try {
    response = await fetch(`/api/plan?${new URLSearchParams(parameters)}`);
    body = await response.json();
  } catch {
    // A plan that is on the screen stays: the cook is still following it.
    if (mine === asked) fail('Could not reach the server. Try again.');
    return;
  }
  if (mine !== asked) return; // a newer tap is on its way
  if (!response.ok) {
    plan = undefined;
    timeline.hidden = true;
    fail(body.error);
    return;
  }
  plan = { ...body, parameters };
  history.replaceState(null, '', `/?${new URLSearchParams(parameters)}`);
  list.replaceChildren(
    ...body.steps.map((step) => {
      const item = element('li', '');
      item.dataset.testid = 'step';
      item.dataset.start = step.start;
      const what = element('div', '');
      what.append(
        element('span', `${step.dish}: ${step.step}, ${step.minutes} min`, { className: 'what' }),
        element('span', '', { className: 'day' }),
      );
      item.append(element('time', clock(new Date(step.start)), { dateTime: step.start }), what);
      return item;
    }),
  );
  Object.assign(find('late'), {
    textContent: `Dinner will be ${body.lateMinutes} min late.`,
    hidden: body.lateMinutes === 0,
  });
  shared.hidden = true;
  timeline.hidden = false;
  update();
  timeline.scrollIntoView();
}

// What changes while the plan stays the same.
function update() {
  if (!plan) return;
  const now = new Date();
  const serve = new Date(plan.serveAt);
  const serveDay = dayName(serve, now);
  find('serve').textContent = `Dinner at ${clock(serve)} ${serveDay}`;
  for (const item of list.children) {
    const start = new Date(item.dataset.start);
    item.dataset.state = start <= now ? 'passed' : 'next';
    const day = item.querySelector('.day');
    day.textContent = dayName(start, now);
    day.hidden = day.textContent === serveDay;
  }

  const first = new Date(plan.steps[0].start);
  const over = now >= serve;
  // The longest dish takes from the first start to the serve time.
  const late = Math.ceil((now.getTime() + (serve - first) - new Date(plan.eat)) / 60000);
  const warn = !over && now - first >= 2 * 60000 && late > 0;
  const warning = find('warn-late');
  const text = `Not started yet? Starting now, dinner is ${late} min late.`;
  // Only on a change, so that a screen reader does not repeat it.
  if (warn && warning.textContent !== text) warning.textContent = text;
  warning.hidden = !warn;
  find('replan').hidden = !warn;
  find('over').hidden = !over;
}

form.addEventListener('submit', (event) => {
  event.preventDefault();
  const now = new Date();
  const typed = form.elements.eat.value;
  show({
    eat: typed ? instant(occurrence(typed, now)) : '',
    from: instant(new Date(Math.ceil(now / 1000) * 1000)),
    dishes: form.elements.dishes.value,
  });
});

find('replan').addEventListener('click', () => {
  show({ ...plan.parameters, from: instant(new Date(Math.ceil(Date.now() / 1000) * 1000)) });
});

find('share').addEventListener('click', async () => {
  const url = location.href;
  if (navigator.share) {
    try {
      await navigator.share({ title: 'Dinner clock', url });
      return;
    } catch (error) {
      if (error.name === 'AbortError') return; // the cook closed the sheet
    }
  }
  try {
    await navigator.clipboard.writeText(url);
    shared.textContent = 'Link copied';
  } catch {
    shared.textContent = 'Copy the link from the address bar.';
  }
  shared.hidden = false;
});

setInterval(update, 5000);
document.addEventListener('visibilitychange', update);

// A link carries the whole plan.
const link = new URLSearchParams(location.search);
if (['eat', 'from', 'dishes'].some((name) => link.has(name))) {
  const parameters = Object.fromEntries(['eat', 'from', 'dishes'].map((name) => [name, link.get(name)]));
  parameters.eat ??= '';
  parameters.dishes ??= '';
  parameters.from ??= instant(new Date(Math.ceil(Date.now() / 1000) * 1000));
  form.elements.dishes.value = parameters.dishes;
  const eat = new Date(parameters.eat);
  if (!Number.isNaN(eat.getTime())) form.elements.eat.value = clock(eat);
  show(parameters);
}
