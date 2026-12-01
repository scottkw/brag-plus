# Tidy

A small to-do app that shows everything left for today in a single list.

## Today view

Tidy opens on the Today view: the date, the tasks left for today and a field to add
another one. Checking a task off moves it to the bottom of the list, dimmed.

## Drag to plan

Drag a task from the Upcoming list into Today and it is planned for today. The task
card tilts while it moves and the list opens a gap where it will land.

## Sync

Tasks sync across devices within a few seconds. A small "Synced" chip in the header
confirms the last sync. See `docs/sync.md`.

## Source

- `src/index.html` is the Today view markup.
- `src/styles.css` holds the design tokens (colors, spacing, radius, font stack).
- `src/app.js` renders the sample tasks.
