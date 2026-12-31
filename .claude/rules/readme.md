# README

- Write for a first-time visitor: what it does, how to run it, what it looks like.
- Keep it short, about 230 lines at most. Adding a section means trimming another.
- Plain words, short sentences. Design reasoning belongs in docstrings and `docs/`.
- Use a table, diagram or image only where it replaces text.
- Diagrams are generated: edit the source and run `python docs/diagrams/build.py`.
- Screenshots are generated too: `cd core && uv run python ../docs/images/build.py` retakes
  the Dashboard, Facts, Evidence, polish and Info pictures and the header image (`hero.png`) on
  `data/example/`. For the Voyage key guide, `docs/images/voyage.py` takes pictures 1 and 5; 2 to 4
  are behind a sign-in and were taken by hand.
- **Keep the README current without being asked.** A change to a screen the README shows, its
  keys, or `data/example/` reruns that script in the same branch, and the new images are
  looked at before they are committed. A change to a command, a key, a file in `~/LazyApply`
  or a sample output updates the README text in the same branch. A screen the script does not
  take yet gets a step in it, not a hand-taken picture. Say what changed in the PR's `README:`
  line; "no changes needed" only after checking.
- Examples and screenshots use `data/example/` only, never real data.
- Every number is measured, not estimated.
