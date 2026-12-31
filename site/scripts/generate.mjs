// Writes the pages that already exist elsewhere in the repository: decisions, learnings, the factory definition and
// the status table. Edit the source, never the generated page.
import { existsSync, mkdirSync, readdirSync, readFileSync, rmSync, statSync, writeFileSync } from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { parse } from 'yaml';

export const BASE = '/software-factory';
export const REPO = 'https://github.com/jburns24/software-factory';

const RECORDS = { decisions: /^\d{4}-.+\.md$/, learnings: /^\d{4}-\d{2}-\d{2}-.+\.md$/ };

/** The site page for a repository file, or undefined if it has none. */
function pageFor(file) {
  const [, folder, name] = file.match(/^docs\/(decisions|learnings)\/([^/]+)$/) ?? [];
  if (!folder) return;
  if (name === 'README.md') return `${BASE}/${folder}/`;
  if (RECORDS[folder].test(name)) return `${BASE}/${folder}/${name.slice(0, -3)}/`;
}

/** Point relative links at the site page if there is one, and at GitHub otherwise. Links inside code are left alone. */
export function rewriteLinks(markdown, source, root) {
  return markdown.replace(/(```[\s\S]*?```|`[^`\n]*`)|\]\(([^)\s]+)\)/g, (whole, code, target) => {
    if (code || /^([a-z]+:|#|\/)/i.test(target)) return whole;
    const [link, anchor] = target.split('#');
    const file = path.posix.normalize(path.posix.join(path.posix.dirname(source), link)).replace(/\/$/, '');
    if (file.startsWith('..') || !existsSync(path.join(root, file))) {
      throw new Error(`${source}: link to ${target}, which does not exist`);
    }
    const kind = statSync(path.join(root, file)).isDirectory() ? 'tree' : 'blob';
    return `](${pageFor(file) ?? `${REPO}/${kind}/main/${file}`}${anchor ? `#${anchor}` : ''})`;
  });
}

/** Split a Markdown file into its first heading and the rest. */
export function splitTitle(markdown, source) {
  const match = markdown.match(/^# (.+)\n+([\s\S]*)$/);
  if (!match) throw new Error(`${source}: must start with a "# " heading`);
  return { title: match[1].trim(), body: match[2] };
}

export function page(data, body) {
  const lines = Object.entries(data).map(([key, value]) => `${key}: ${JSON.stringify(value)}`);
  return `---\n${lines.join('\n')}\n---\n\n${body.trim()}\n`;
}

const editUrl = (source) => `${REPO}/edit/main/${source}`;

function readRecords(root, folder) {
  const dir = path.join(root, 'docs', folder);
  return readdirSync(dir)
    .filter((name) => RECORDS[folder].test(name))
    .sort()
    .map((name) => {
      const source = `docs/${folder}/${name}`;
      const { title, body } = splitTitle(readFileSync(path.join(dir, name), 'utf8'), source);
      return { source, slug: name.slice(0, -3), title, body: rewriteLinks(body, source, root) };
    });
}

export function decisions(root) {
  const records = readRecords(root, 'decisions').map((record) => {
    const field = (name) => {
      const value = record.body.match(new RegExp(`^- ${name}: (.+)$`, 'm'))?.[1];
      if (!value) throw new Error(`${record.source}: has no "- ${name}:" line`);
      return value;
    };
    const [, number, name] = record.title.match(/^(\d{4}): (.+)$/) ?? [];
    if (!number || !record.slug.startsWith(number)) {
      throw new Error(`${record.source}: heading must be "# NNNN: Title" with the number of the file`);
    }
    return { ...record, number, name, status: field('Status'), date: field('Date') };
  });
  const rows = records.map((r) => `| ${r.number} | [${r.name}](${BASE}/decisions/${r.slug}/) | ${r.status} | ${r.date} |`);
  const files = {
    'decisions/index.md': page(
      {
        title: 'Decisions',
        description: 'Every lasting choice, with the options that were passed over.',
        editUrl: false,
        sidebar: { label: 'All decisions', order: 0 },
      },
      `Each lasting choice gets a short record: what forced it, what we chose, what we passed over and what it costs.
Records are history. A changed mind is a new record, and the old one stays.

| # | Decision | Status | Date |\n| --- | --- | --- | --- |\n${rows.join('\n')}`,
    ),
  };
  for (const r of records) {
    files[`decisions/${r.slug}.md`] = page(
      {
        title: r.name,
        description: `Decision ${r.number} of the software factory.`,
        editUrl: editUrl(r.source),
        sidebar: { label: `${r.number} ${r.name}`, order: Number(r.number) },
      },
      r.body,
    );
  }
  return files;
}

export function learnings(root) {
  const records = readRecords(root, 'learnings').reverse();
  const items = records.map((r) => `- **[${r.title}](${BASE}/learnings/${r.slug}/)** (${r.slug.slice(0, 10)})`);
  const files = {
    'learnings/index.md': page(
      {
        title: 'Learnings',
        description: 'What surprised us, the evidence, and what changed because of it.',
        editUrl: false,
        sidebar: { label: 'All learnings', order: 0 },
      },
      `What surprised us, the evidence for it, and what changed because of it. Newest first.\n\n${items.join('\n')}`,
    ),
  };
  records.forEach((r, index) => {
    files[`learnings/${r.slug}.md`] = page(
      {
        title: r.title,
        description: `A learning from ${r.slug.slice(0, 10)}.`,
        editUrl: editUrl(r.source),
        sidebar: { order: index + 1 },
      },
      r.body,
    );
  });
  return files;
}

/** The layout table in README.md says what exists. It is the only place that does. */
export function readStatus(root) {
  const rows = readFileSync(path.join(root, 'README.md'), 'utf8')
    .split('\n')
    .filter((line) => /^\| (\[)?`[^`]+\/`/.test(line))
    .map((line) => line.split(/(?<!\\)\|/).slice(1, -1).map((cell) => cell.trim()))
    .filter((cells) => cells.length === 3)
    .map(([folder, holds, status]) => ({ name: folder.match(/`([^`]+)`/)[1], folder, holds, status }));
  if (!rows.some((row) => row.name === 'factory/')) throw new Error('README.md: found no layout table with a factory/ row');
  return rows;
}

export function status(root) {
  const rows = readStatus(root).map((r) => `| ${r.folder} | ${r.holds} | ${r.status} |`);
  const body = `The factory is being built in the open, so parts of this site describe things that do not run yet. Those parts say
**Planned**. This table comes from the repository's README, which changes in the same pull request as the thing it describes.

| Part | Holds | Status |\n| --- | --- | --- |\n${rows.join('\n')}`;
  return {
    'status.md': page(
      {
        title: 'What exists today',
        description: 'Which parts of the factory are real and which are still planned.',
        editUrl: editUrl('README.md'),
      },
      rewriteLinks(body, 'README.md', root),
    ),
  };
}

function frontmatter(file) {
  const [, head, body] = readFileSync(file, 'utf8').match(/^---\n([\s\S]*?)\n---\n([\s\S]*)$/);
  return { ...parse(head), body: body.trim() };
}

function folders(root, kind) {
  const dir = path.join(root, 'factory', kind);
  return readdirSync(dir, { withFileTypes: true }).filter((e) => e.isDirectory()).map((e) => e.name).sort();
}

const capital = (text) => text[0].toUpperCase() + text.slice(1).replaceAll('_', ' ');
const source = (file, label) => `[${label}](${REPO}/blob/main/factory/${file})`;

export function factory(root) {
  const definition = parse(readFileSync(path.join(root, 'factory/factory.yaml'), 'utf8'));
  const { start, stages } = definition.blueprint;
  const state = readStatus(root).find((row) => row.name === 'factory/').status;
  const notice = `:::note[Status: ${state}]\nThis page is built from \`factory/\` in the repository.\n:::\n\n`;
  const agent = (name) => `[${name}](${BASE}/factory/agents/#${name})`;
  const stage = (name) => (name === 'end' ? 'the end' : `[${name}](${BASE}/factory/workflow/#${name})`);

  const workflow = Object.entries(stages).map(([name, s]) => {
    const next = typeof s.to === 'string' ? [{ stage: s.to }] : s.to;
    const facts = [`- **Agent:** ${agent(s.worker)}`];
    if (s.inputs) facts.push(`- **Receives:** ${s.inputs}`);
    if (s.outputs) facts.push(`- **Hands on:** ${s.outputs}`);
    for (const [gate, g] of Object.entries(s.gates ?? {})) {
      facts.push(`- **Waits for a person (${capital(gate).toLowerCase()}):** ${g.when}`);
    }
    facts.push('- **Goes to:**', ...next.map((n) => `  - ${stage(n.stage)}${n.when ? `: ${n.when}` : ''}`));
    const prompt = splitTitle(readFileSync(path.join(root, 'factory', s.prompt.file), 'utf8'), `factory/${s.prompt.file}`);
    return `## ${capital(name)}\n\n${facts.join('\n')}\n
<details>\n<summary>The instructions the agent gets</summary>\n\n${rewriteLinks(prompt.body, `factory/${s.prompt.file}`, root).trim()}\n
</details>\n\n${source(s.prompt.file, 'Source')}`;
  });

  const automations = folders(root, 'automations').map((name) => ({
    name,
    ...frontmatter(path.join(root, 'factory/automations', name, 'automation.md')),
  }));
  const workers = folders(root, 'workers').map((name) => {
    const w = frontmatter(path.join(root, 'factory/workers', name, 'worker.md'));
    const works = Object.keys(stages).filter((s) => stages[s].worker === name).map(stage);
    const starts = automations
      .filter((a) => (a.worker ?? stages[a.stage]?.worker) === name)
      .map((a) => source(`automations/${a.name}/automation.md`, a.displayName));
    const facts = [`- **Runs on:** \`${w.runner ?? definition.workerDefaults.runner}\``];
    if (works.length) facts.push(`- **Stages:** ${works.join(', ')}`);
    if (starts.length) facts.push(`- **Started by:** ${starts.join(', ')}`);
    return `## ${capital(name)}\n\n${w.description}\n\n${facts.join('\n')}\n\n> ${w.body.replaceAll('\n', '\n> ')}\n
${source(`workers/${name}/worker.md`, 'Source')}`;
  });

  return {
    'factory/workflow.md': page(
      {
        title: 'The workflow',
        description: 'The stages a change goes through, and who may stop it.',
        editUrl: editUrl('factory/factory.yaml'),
      },
      `${notice}A request starts at ${stage(start.to)} and moves from stage to stage. A model judges each move, so nothing that must
hold depends on these moves alone. [Checks and the owner are the gates](${BASE}/decisions/0005-deterministic-gates/).\n\n${workflow.join('\n\n')}`,
    ),
    'factory/agents.md': page(
      {
        title: 'The agents',
        description: 'Each role in the factory, what starts it and what it is told.',
        editUrl: false,
      },
      `${notice}Each agent has one job and a short brief, shown here as a quote. All of them share the owner's GitHub identity, and only
the operator can reach the cluster.\n\n${workers.join('\n\n')}`,
    ),
  };
}

export function generate(root) {
  return { ...decisions(root), ...learnings(root), ...status(root), ...factory(root) };
}

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  const root = fileURLToPath(new URL('../../', import.meta.url));
  const out = path.join(root, 'site/src/content/docs');
  for (const folder of ['decisions', 'learnings', 'factory']) rmSync(path.join(out, folder), { recursive: true, force: true });
  const files = generate(root);
  for (const [name, text] of Object.entries(files)) {
    mkdirSync(path.dirname(path.join(out, name)), { recursive: true });
    writeFileSync(path.join(out, name), text);
  }
  console.log(`Wrote ${Object.keys(files).length} pages from the repository.`);
}
