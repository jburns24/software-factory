import starlight from '@astrojs/starlight';
import { defineConfig } from 'astro/config';
import starlightLinksValidator from 'starlight-links-validator';
import { BASE, REPO } from './scripts/generate.mjs';

export default defineConfig({
  site: 'https://jburns24.github.io',
  base: BASE,
  trailingSlash: 'always',
  integrations: [
    starlight({
      title: 'Software factory',
      description: 'How to build and run a software factory, told by one that is being built in the open.',
      social: [{ icon: 'github', label: 'GitHub', href: REPO }],
      editLink: { baseUrl: `${REPO}/edit/main/site/` },
      customCss: ['./src/styles/custom.css'],
      // Fails the build on a broken link between pages.
      plugins: [starlightLinksValidator()],
      sidebar: [
        { label: 'Start here', items: ['status', 'principles', 'build-your-own'] },
        { label: 'How it works', items: ['architecture', 'path-to-production', 'factory/workflow', 'factory/agents'] },
        { label: 'Learnings', items: [{ autogenerate: { directory: 'learnings' } }] },
        { label: 'Decisions', items: [{ autogenerate: { directory: 'decisions' } }] },
      ],
    }),
  ],
});
