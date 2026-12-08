# Testing

- Pure logic is TDD'd. Write the test, run it, watch it fail for the right reason, then
  implement. A test that passes the moment you write it has proved nothing.
- **Every test docstring names the wrong implementation it would catch.** Not what the test
  does — what breaks if it is absent:

  ```python
  def test_a_bullet_citing_nothing_is_a_citation_violation(self) -> None:
      """Catches a check that only validates the ids it is given, and so
      passes an empty list. An uncited line is not a weakly-cited one: every
      later check reads the cited blocks to do its work, so it would sail
      through the number and term checks too."""
  ```

  A docstring that restates the assertion is a test nobody can tell is still earning its place.
- The suite is offline, needs no API key, and runs in about thirty seconds. A test that would make a
  network call is a test using the wrong seam: every client takes an injected `client=` for
  exactly this.
- Fakes, not mocks: `FakeEmbedder`, `InMemoryStore`, `FakeExtractor`, `FakeEvaluator`,
  `FakeComposer`. A fake exercises this project's own logic; a mock asserts on the mock.
- Prefer fixtures built through the real code over hand-typed ones. `content_fixtures` composes a
  real `CvContent` through `FakeComposer` and `build_content`, so a bridge bug cannot pass every
  verifier test downstream — a hand-typed `CvContent` would let it.
- Cross-file fixtures are imported by bare module name. There is no `tests/__init__.py`, on
  purpose.
- Tests may run to ~300 lines. A test file is allowed to be longer than the module it covers.
