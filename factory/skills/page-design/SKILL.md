---
name: page-design
description: The standard for every page that the factory builds, with a stylesheet to start from. Use when a change adds or alters something that people look at.
---
# Page design

A page should look as if someone cared, and let its user do the main thing without thinking. Start from [`page.css`](page.css), and
open [`specimen.html`](specimen.html) in a browser to see its parts in use.

Copy the stylesheet into the application, and add what the application needs below it. Copying keeps the application free of a
dependency, and its page free of requests to other hosts. An application that already has a design keeps its own, and meets the rules below.

## Plan it

Put these in the specification, a few lines in all:

- Who looks at it, on what device, and in what situation: in a hurry, across a room, with wet hands.
- The one thing they came for. It is the largest thing on the page and is visible without scrolling on a phone.
- The states: first visit, empty, loading, working, failed, out of reach. Say what each one tells the user.
- One accent color that suits the subject.

## Rules

**Order**
- The answer comes first, then the actions on it, then the rest. Settings and rare actions come last, or fold away in `<details>`.
- Related things share a `.card`. Space separates groups, not lines or borders around everything.
- On a wide screen, use the width: put cards side by side with `.columns`. Never stretch a button or a line of text across it.

**Emphasis**
- One `.primary` button per view, for the next likely step. Other buttons stay quiet.
  In a list where every row has the same action, no row is primary.
- `.danger` is for the one action that stops everything, and it stays in reach at every scroll position. `.danger-quiet` is for what
  deletes or cancels one thing.
- The number that matters is large, in a `.stat`. If one number is the answer, it is `.value main`. Round it to what the reader can use: 98 °C, not 98.02 °C.
- Color never carries a meaning alone. Put a word next to it.

**Words**
- Labels say what the user gets: "Start print", not "Submit". A message says what happened and what to do now.
- Write a state as a person would say it: "Heating, 98 of 200 °C", not `printing · heating`.

**States**
- Each thing that takes longer than a second shows that it is busy. Each list says what to do when it is empty.
- If many controls are off for the same reason, say the reason once and hide or fold them. A page of gray buttons looks broken.
- A state that comes and goes by itself within seconds never moves or hides a control: somebody is about to press it. Turn the
  control off in its place.
- When a button is replaced by another, such as Pause by Resume, the keyboard focus goes to the new one.
- Old data looks old: say when it was last updated once it can no longer be trusted.

**Everyone can use it**
- Text is at least 16px with a contrast of 4.5 to 1. Controls are at least 44px high and far enough apart for a thumb.
- It works by keyboard with a visible focus, at 320px wide, zoomed to 200 %, in light and dark, and with reduced motion.
- Every input has a visible label. A placeholder is not one.

**Not allowed**
- Fonts, scripts or images from another host. Emoji as icons. Text over a gradient. Animation that carries no information.
- Lorem ipsum or invented numbers in what is delivered.

## Prove it

The specification has one criterion for the page, with the id `page`:

> At 390 and 1280 pixels wide, in light and in dark, axe finds no violation of WCAG 2.2 AA, nothing scrolls sideways, and screenshots
> of every state meet the page design standard.

The builder puts the first two in the browser test, with [axe-core](https://github.com/dequelabs/axe-core) and the tags `wcag2a`,
`wcag2aa`, `wcag21aa` and `wcag22aa`. Run axe through the test browser, so that the page's security policy stays as it is. Use content as long and as odd as real content gets.

The third needs eyes. The builder and the verifier each take the screenshots and **open the images**: every state at 390 pixels in
light, and the two most used states in all four variants. Name for each what you see
first, and compare that with what the user came for. Then go through the rules above. A page that passes every measurement and looks
like a form from 1998 does not meet the standard. Say so, and say which rule it breaks.
