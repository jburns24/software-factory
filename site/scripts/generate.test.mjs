import assert from 'node:assert/strict';
import { cpSync, existsSync, mkdtempSync, readdirSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import path from 'node:path';
import { test } from 'node:test';
import { fileURLToPath } from 'node:url';
import { generate, REPO, rewriteLinks } from './generate.mjs';

const ROOT = fileURLToPath(new URL('../../', import.meta.url));

/** A copy of the real sources that a test may break. */
function copy(t) {
  const root = mkdtempSync(path.join(tmpdir(), 'site-'));
  t.after(() => rmSync(root, { recursive: true }));
  for (const name of ['docs', 'factory', 'tests', 'README.md', '.github']) {
    cpSync(path.join(ROOT, name), path.join(root, name), { recursive: true });
  }
  for (const name of ['delivery', 'examples', 'platform', 'runtime', 'site/scripts', 'site/package.json']) {
    cpSync(path.join(ROOT, name), path.join(root, name), { recursive: true });
  }
  return root;
}

test('every decision, learning, stage and worker in the repository reaches the site', () => {
  const files = generate(ROOT);
  for (const [folder, pattern] of [['decisions', /^\d{4}-/], ['learnings', /^\d{4}-/]]) {
    for (const name of readdirSync(path.join(ROOT, 'docs', folder)).filter((n) => pattern.test(n))) {
      assert.ok(files[`${folder}/${name}`], name);
      assert.ok(files[`${folder}/index.md`].includes(name.slice(0, -3)), `${name} is missing from the index`);
    }
  }
  for (const [kind, page] of [['stages', 'workflow'], ['workers', 'agents']]) {
    for (const entry of readdirSync(path.join(ROOT, 'factory', kind))) {
      const heading = entry.replace('.md', '');
      assert.match(files[`factory/${page}.md`], new RegExp(`^## ${heading}$`, 'im'));
    }
  }
});

test('a new record appears without any other edit', (t) => {
  const root = copy(t);
  writeFileSync(path.join(root, 'docs/decisions/9999-new.md'), '# 9999: New\n\n- Status: Accepted\n- Date: 2030-01-01\n\nText\n');
  writeFileSync(path.join(root, 'docs/learnings/2030-01-01-new.md'), '# Newest\n\nText\n');
  const files = generate(root);
  assert.match(files['decisions/index.md'], /\| 9999 \| \[New\]\(\/software-factory\/decisions\/9999-new\/\) \| Accepted \|/);
  assert.match(files['learnings/index.md'], /first\.\n\n- \*\*\[Newest\]/);
});

test('the status of the factory comes from the README', (t) => {
  const root = copy(t);
  const readme = readFileSync(path.join(root, 'README.md'), 'utf8');
  writeFileSync(path.join(root, 'README.md'), readme.replace('| Defined, first runs under way |', '| Running |'));
  const files = generate(root);
  assert.match(files['status.md'], /\| Running \|/);
  assert.match(files['factory/agents.md'], /Status: Running/);
});

test('a decision without a status is an error that names the file', (t) => {
  const root = copy(t);
  writeFileSync(path.join(root, 'docs/decisions/9999-new.md'), '# 9999: New\n\nText\n');
  assert.throws(() => generate(root), /9999-new\.md: has no "- Status:" line/);
});

test('links go to the site page if there is one, and to GitHub otherwise', () => {
  const from = 'docs/decisions/0001-public-factory-repository.md';
  const rewrite = (text) => rewriteLinks(text, from, ROOT);
  assert.equal(
    rewrite('[a](0004-stateless-cluster.md#context)'),
    '[a](/software-factory/decisions/0004-stateless-cluster/#context)',
  );
  assert.equal(rewrite('[a](../learnings/README.md)'), '[a](/software-factory/learnings/)');
  assert.equal(rewrite('[a](template.md)'), `[a](${REPO}/blob/main/docs/decisions/template.md)`);
  assert.equal(rewrite('[`a`](../../README.md#branch-rules)'), `[\`a\`](${REPO}/blob/main/README.md#branch-rules)`);
  assert.equal(rewrite('[a](../../factory/)'), `[a](${REPO}/tree/main/factory)`);
  assert.equal(rewrite('[a](https://example.com) `[b](c.md)`'), '[a](https://example.com) `[b](c.md)`');
  assert.throws(() => rewrite('[a](missing.md)'), /missing\.md, which does not exist/);
});

test('links from hand-written pages to files in the repository work', () => {
  const dir = path.join(ROOT, 'site/src/content/docs');
  for (const name of readdirSync(dir).filter((n) => /\.mdx?$/.test(n))) {
    for (const [, file] of readFileSync(path.join(dir, name), 'utf8').matchAll(/software-factory\/(?:blob|tree)\/main\/([^)#"\s]+)/g)) {
      assert.ok(existsSync(path.join(ROOT, file)), `${name} links to ${file}, which does not exist`);
    }
  }
});
