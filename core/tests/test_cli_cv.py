"""`lazyapply cv --preview` -- a real PDF from profile.json, no model."""

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from typer.testing import CliRunner

from lazyapply_core.cli import app
from lazyapply_core.cli._shared import current_month
from lazyapply_core.compose import build_composer
from lazyapply_core.compose.keys import plan_key
from lazyapply_core.compose.pipeline import plan_for
from lazyapply_core.config import REPO_ROOT, load_settings
from lazyapply_core.ingest.loader import load_evidence_dir
from lazyapply_core.ingest.profile import load_profile
from lazyapply_core.service import build_deps, check_fit
from lazyapply_core.telemetry import Run

runner = CliRunner()
EXAMPLE = REPO_ROOT / "data/example"


def test_preview_writes_a_one_page_pdf(tmp_path: Path) -> None:
    out = tmp_path / "cv.pdf"
    result = runner.invoke(app, ["cv", "--preview", "--data-dir", str(EXAMPLE), "--out", str(out)])

    assert result.exit_code == 0, result.stdout
    assert out.read_bytes().startswith(b"%PDF-")
    assert "1 page" in result.stdout


def test_preview_without_out_writes_to_the_output_folder_not_the_cwd(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Catches a preview that falls back to ``cv.pdf`` in the working
    directory. The page carries the profile's real contact details, and run
    from ``core/`` that is inside the repo, one ``git add`` from a commit."""
    workdir = tmp_path / "work"
    workdir.mkdir()
    monkeypatch.chdir(workdir)

    result = runner.invoke(app, ["cv", "--preview", "--data-dir", str(EXAMPLE)])

    assert result.exit_code == 0, result.stdout
    assert list(workdir.iterdir()) == []
    written = Path(result.stdout.split("wrote ")[1].split("  (")[0])
    assert written.name == "preview.pdf"
    assert written.read_bytes().startswith(b"%PDF-")
    assert load_settings().out_dir in written.parents


def test_preview_runs_with_no_credentials_configured(tmp_path: Path, monkeypatch) -> None:
    """Trip-wire, not a live discriminator.

    ``--preview`` never builds an embedder, extractor or evaluator, so
    nothing on this path reads ``ANTHROPIC_API_KEY`` or ``VOYAGE_API_KEY``
    today -- this test cannot currently fail from a missing key. It exists so
    that stops being true loudly: the day the composer lands and something on
    this path wires in a real client, a missing key should fail this test,
    not slip through silently.
    """
    monkeypatch.setenv("ANTHROPIC_API_KEY", "")
    monkeypatch.setenv("VOYAGE_API_KEY", "")
    out = tmp_path / "cv.pdf"
    result = runner.invoke(app, ["cv", "--preview", "--data-dir", str(EXAMPLE), "--out", str(out)])
    assert result.exit_code == 0, result.stdout


def test_preview_aborts_cleanly_on_a_missing_profile(tmp_path: Path) -> None:
    """A missing profile.json is a setup mistake, not a crash.

    An exit code of 1 alone doesn't prove this: a traceback also exits 1, and
    that's exactly what shipped the first time -- the suite was green because
    nothing checked for the traceback's absence.

    The ``isinstance`` check is the assertion that actually does the work
    here. Click's ``CliRunner`` catches an unhandled exception before it
    ever reaches Typer's own rich-traceback printer, so the fancy boxed
    "Traceback (most recent call last)" a real terminal shows (confirmed by
    running the broken version of this command directly) never appears in
    ``result.stdout``/``result.output`` either way -- that check alone
    would pass even on the unfixed code, and so would ``result.exit_code
    == 1`` alone. ``result.exception`` is the signal that doesn't lie:
    Click sets it to the raw ``ParseError`` when the exception escapes
    ``cv()`` uncaught, and to a plain ``SystemExit`` when ``cv()`` catches
    it and exits cleanly through ``abort()`` instead.
    """
    out = tmp_path / "cv.pdf"
    result = runner.invoke(app, ["cv", "--preview", "--data-dir", str(tmp_path), "--out", str(out)])

    assert result.exit_code == 1
    assert isinstance(result.exception, SystemExit), result.exc_info
    assert "Traceback" not in result.output
    assert str(tmp_path / "profile.json") in result.stdout


def test_preview_aborts_cleanly_on_a_malformed_profile(tmp_path: Path) -> None:
    (tmp_path / "profile.json").write_text(
        json.dumps({"name": "Dana Levi", "headline": "Engineer", "location": "Tel Aviv"})
    )
    out = tmp_path / "cv.pdf"
    result = runner.invoke(app, ["cv", "--preview", "--data-dir", str(tmp_path), "--out", str(out)])

    assert result.exit_code == 1
    assert isinstance(result.exception, SystemExit), result.exc_info
    assert "Traceback" not in result.output
    assert "email" in result.stdout


def test_plan_prints_positions_and_a_key(seeded_cache) -> None:
    result = runner.invoke(
        app,
        [
            "plan",
            str(EXAMPLE / "roles/strong-match.txt"),
            "--data-dir",
            str(EXAMPLE),
            "--cache-dir",
            str(seeded_cache),
            "--fake",
        ],
    )
    assert result.exit_code == 0, result.stdout
    assert "plan_key" in result.stdout


def _plan_key(stdout: str) -> str:
    (line,) = (line for line in stdout.splitlines() if line.startswith("plan_key"))
    return line.split()[-1]


def test_plan_key_is_identical_across_two_separate_runs(seeded_cache) -> None:
    """The whole point of the key: two runs of the same posting against the
    same evidence must produce the same hash, so a cache lookup can recognise
    the second run before anything is composed.

    Comparing the two full stdouts would also pass under a command that
    crashes identically both times and prints nothing useful -- extracting
    just the hash and checking it looks like one (not empty, not an error
    token) is what tells a real match from two empty matches.
    """
    args = [
        "plan",
        str(EXAMPLE / "roles/strong-match.txt"),
        "--data-dir",
        str(EXAMPLE),
        "--cache-dir",
        str(seeded_cache),
        "--fake",
    ]
    first = runner.invoke(app, args)
    second = runner.invoke(app, args)

    assert first.exit_code == 0, first.stdout
    assert second.exit_code == 0, second.stdout

    key_one = _plan_key(first.stdout)
    key_two = _plan_key(second.stdout)
    assert key_one == key_two
    assert len(key_one) == 16
    assert all(c in "0123456789abcdef" for c in key_one)


def test_plan_aborts_cleanly_when_an_employer_is_missing_from_the_profile(
    tmp_path: Path, seeded_cache
) -> None:
    """``build_plan`` refuses employment evidence it cannot source from the
    profile, and that refusal reaches the user as a message, not a traceback.

    ``exit_code == 1`` alone proves nothing -- an uncaught ValueError also
    exits 1. ``result.exception`` is the discriminator, exactly as in the
    missing-profile test above: Click reports the raw ``ValueError`` when it
    escapes the command, and a plain ``SystemExit`` when ``abort()`` handles
    it. This is why ``build_plan`` sits inside the command's try block.
    """
    data = tmp_path / "data"
    shutil.copytree(EXAMPLE, data)
    profile = json.loads((data / "profile.json").read_text())
    profile["positions"][0]["company"] = "Northwind Holdings"
    (data / "profile.json").write_text(json.dumps(profile))

    result = runner.invoke(
        app,
        [
            "plan",
            str(EXAMPLE / "roles/strong-match.txt"),
            "--data-dir",
            str(data),
            "--cache-dir",
            str(seeded_cache),
            "--fake",
        ],
    )
    assert result.exit_code == 1
    assert isinstance(result.exception, SystemExit), result.exc_info
    assert "Traceback" not in result.output
    assert "northwind-trading" in result.stdout


def test_the_printed_plan_key_identifies_the_composer_not_the_fit_evaluator(
    seeded_cache, monkeypatch
) -> None:
    """``plan_key`` identifies composed bullets, so the model folded into it
    must be the one that composes them -- not ``judgment_model``, which is the
    fit evaluator's.

    ``COMPOSITION_MODEL`` is overridden to something ``judgment_model`` is
    not, which is the only way this test can fail on the wrong setting: both
    default to ``claude-haiku-4-5``, so the command read correctly by
    coincidence and a test against the defaults would prove nothing.

    The key is recomputed rather than compared across two runs -- two runs of
    the same bug agree with each other. Recomputing is what makes the printed
    hash checkable against what it claims to mean. Only the key is recomputed
    here, from the same inputs the command used: reimplementing the pipeline
    would test the fixtures, not the key.

    It is recomputed through ``plan_for``, the function ``cv`` composes
    against. Catches ``plan`` building its own plan without the cutoff and the
    quota, which printed a key no ``cv`` run would ever look up.
    """
    monkeypatch.setenv("COMPOSITION_MODEL", "claude-sonnet-4-5")

    args = [
        "plan",
        str(EXAMPLE / "roles/strong-match.txt"),
        "--data-dir",
        str(EXAMPLE),
        "--cache-dir",
        str(seeded_cache),
        "--fake",
    ]
    result = runner.invoke(app, args)
    assert result.exit_code == 0, result.stdout

    settings = load_settings(EXAMPLE, seeded_cache)
    assert settings.composition_model == "claude-sonnet-4-5"
    assert settings.judgment_model != settings.composition_model

    deps = build_deps(settings, fake=True, run=Run.off())
    profile = load_profile(settings.profile_path)
    evidence = tuple(load_evidence_dir(settings.evidence_dir))
    check = check_fit(
        (EXAMPLE / "roles/strong-match.txt").read_text(),
        profile=profile,
        evidence={ev.evidence_id: ev for ev in evidence},
        deps=deps,
        top_k=3,
    )
    role, report = check.role, check.report
    selection = plan_for(
        report=report,
        role=role,
        profile=profile,
        evidence={ev.evidence_id: ev for ev in evidence},
        now=current_month(),
        limits=settings.limits,
    )
    expected = plan_key(
        selection,
        by_id={ev.evidence_id: ev for ev in evidence},
        model_id=settings.composition_model,
    )

    assert _plan_key(result.stdout) == expected


def test_plan_and_cv_agree_on_the_key_when_a_word_is_set(
    seeded_cache: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Catches ``plan`` folding in the word where ``cv`` folds in the exact name: it would
    print a key no CV was ever stored under."""
    args = [
        "plan",
        str(EXAMPLE / "roles/strong-match.txt"),
        "--data-dir",
        str(EXAMPLE),
        "--cache-dir",
        str(seeded_cache),
        "--fake",
    ]
    monkeypatch.setenv("COMPOSITION_MODEL", "sonnet")
    composer = build_composer(load_settings(EXAMPLE, seeded_cache), client=object())
    by_word = runner.invoke(app, args)
    monkeypatch.setenv("COMPOSITION_MODEL", composer.model_id)
    by_name = runner.invoke(app, args)

    assert composer.model_id == "claude-sonnet-5"
    assert _plan_key(by_word.stdout) == _plan_key(by_name.stdout)


def test_importing_the_cli_does_not_import_weasyprint(tmp_path: Path) -> None:
    """Only ``lazyapply cv`` may pay for the PDF renderer.

    WeasyPrint's native libraries are not on the dynamic loader's default
    search path on Apple Silicon, so importing it fails, prints its own
    installation banner, and makes ``_dyld_bootstrap`` relaunch the whole
    process. Loading it from ``cli/__init__`` put that banner and that
    relaunch in front of every command -- ``fit``, ``profile show``, ``cost``
    -- none of which render anything.

    Run in a subprocess because an in-process check would see whatever any
    earlier test in the session already imported.
    """
    probe = tmp_path / "probe.py"
    probe.write_text(
        """
import sys
import lazyapply_core.cli  # noqa: F401

print("weasyprint" in sys.modules)
"""
    )
    result = subprocess.run(
        [sys.executable, str(probe)], capture_output=True, text=True, check=True
    )

    assert result.stdout.strip() == "False", result.stderr


class TestComposeCommand:
    def test_a_posting_produces_a_one_page_pdf_offline(
        self, tmp_path: Path, seeded_cache: Path
    ) -> None:
        """The slice's runnable deliverable. Catches a CLI wired to the
        preview path regardless of its arguments.

        ``--top-k 5`` rather than the default 3, because the limiter offline
        is retrieval and not judgment: the fake embedder's ranking is noise,
        so its top 3 per requirement leaves blocks the overlap evaluator
        needs out of the pack entirely, and this posting lands BORDERLINE for
        a reason that has nothing to do with the composer. At 5 the pack
        holds the whole catalogue, strong-match reaches GENERATE (100%
        coverage, 97) and bad-match still reaches SKIP (19%, 25) -- both
        demos intact.
        """
        out = tmp_path / "cv.pdf"
        result = runner.invoke(
            app,
            [
                "cv",
                str(EXAMPLE / "roles/strong-match.txt"),
                "--out",
                str(out),
                "--data-dir",
                str(EXAMPLE),
                "--cache-dir",
                str(seeded_cache),
                "--top-k",
                "5",
                "--fake",
                "--no-telemetry",
            ],
        )

        assert result.exit_code == 0, result.stdout
        assert out.read_bytes().startswith(b"%PDF")
        assert "1 page" in result.stdout

    def test_preview_and_a_posting_together_are_refused(self, tmp_path: Path) -> None:
        """They are two different jobs: one renders placeholders, one spends
        money. Catches a silent precedence rule, where --preview would quietly
        win and the user would get a placeholder CV they thought was
        tailored."""
        result = runner.invoke(
            app,
            [
                "cv",
                str(EXAMPLE / "roles/strong-match.txt"),
                "--preview",
                "--out",
                str(tmp_path / "cv.pdf"),
                "--data-dir",
                str(EXAMPLE),
            ],
        )

        assert result.exit_code == 1
        assert "not both" in result.stdout

    def test_neither_a_posting_nor_preview_is_refused(self) -> None:
        result = runner.invoke(app, ["cv", "--data-dir", str(EXAMPLE)])

        assert result.exit_code == 1
        assert "not both" in result.stdout

    def test_a_skip_verdict_reports_the_verdict_rather_than_a_traceback(
        self, tmp_path: Path, seeded_cache: Path
    ) -> None:
        """A posting the user does not fit is a fact to report, not a crash.
        Catches a CompositionError escaping the except clause."""
        result = runner.invoke(
            app,
            [
                "cv",
                str(EXAMPLE / "roles/bad-match.txt"),
                "--out",
                str(tmp_path / "cv.pdf"),
                "--data-dir",
                str(EXAMPLE),
                "--cache-dir",
                str(seeded_cache),
                "--fake",
                "--no-telemetry",
            ],
        )

        assert result.exit_code == 1
        assert "lazyapply fit" in result.stdout
        assert "Traceback" not in result.stdout

    def test_a_corrupted_number_fails_the_command(
        self, tmp_path: Path, seeded_cache: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """The slice's deliverable, from the outside: corrupting a number is a
        hard failure. Catches a verifier wired into the graph but not into the
        exit code -- which would print a warning and still write the PDF.

        The corruption is appended to the composer's own output rather than
        substituted into an existing figure, because the fake only quotes a
        block's opening 18 words -- real retrieval decides which block that
        is, and a substitution-based corruption would silently do nothing on
        a run whose first bullet happens to quote a sentence with no digit in
        it. An appended, invented figure corrupts the run regardless of which
        block was selected.
        """
        from lazyapply_core.compose import fake as fake_module

        original = fake_module.FakeComposer.write_position

        def inflating(self: object, position: object, **kwargs: object) -> object:
            written = original(self, position, **kwargs)  # type: ignore[arg-type]
            first, *rest = written.bullets
            corrupted = first.model_copy(
                update={"text": first.text.rstrip(".") + ", lifting throughput 999%."}
            )
            return written.model_copy(update={"bullets": [corrupted, *rest]})

        monkeypatch.setattr(fake_module.FakeComposer, "write_position", inflating)

        out = tmp_path / "cv.pdf"
        result = runner.invoke(
            app,
            [
                "cv",
                str(EXAMPLE / "roles/strong-match.txt"),
                "--out",
                str(out),
                "--data-dir",
                str(EXAMPLE),
                "--cache-dir",
                str(seeded_cache),
                "--top-k",
                "5",
                "--fake",
                "--no-telemetry",
            ],
        )

        assert result.exit_code == 1
        assert "999" in result.output
        assert not out.exists()


class TestTheSpendGate:
    """The flag is wired; the refusal itself is tested in
    ``test_compose_repair.py``.

    The gate cannot be made to fire through this command offline:
    ``--fake`` builds a ``FakeComposer``, whose ``model_id`` is ``"fake"`` and
    therefore free, and no positive budget is exceeded by a run costing
    exactly zero. Firing it here would mean a real, paid call. So the pipeline
    tests inject a composer that reports a priced model id, and these two
    prove the option reaches it and the number reaches the user.
    """

    def test_max_spend_is_accepted_and_does_not_refuse_a_free_run(
        self, tmp_path: Path, seeded_cache: Path
    ) -> None:
        """Catches the option declared but never threaded into compose_cv --
        typer would accept it, the run would succeed, and the gate would
        silently do nothing on a paid run too. Also catches a gate comparing
        against None."""
        out = tmp_path / "cv.pdf"
        result = runner.invoke(
            app,
            [
                "cv",
                str(EXAMPLE / "roles/strong-match.txt"),
                "--out",
                str(out),
                "--data-dir",
                str(EXAMPLE),
                "--cache-dir",
                str(seeded_cache),
                "--top-k",
                "5",
                "--fake",
                "--no-telemetry",
                "--max-spend",
                "0.0000001",
            ],
        )

        assert result.exit_code == 0, result.stdout
        assert out.read_bytes().startswith(b"%PDF")
        assert "up to $0.0000" in result.stdout

    def test_the_estimate_is_printed_on_a_normal_run(
        self, tmp_path: Path, seeded_cache: Path
    ) -> None:
        """Catches an estimate computed and thrown away. Slice 8's claim is
        that the second run is free, and that cannot be shown without the
        first run's number being visible to the user."""
        out = tmp_path / "cv.pdf"
        result = runner.invoke(
            app,
            [
                "cv",
                str(EXAMPLE / "roles/strong-match.txt"),
                "--out",
                str(out),
                "--data-dir",
                str(EXAMPLE),
                "--cache-dir",
                str(seeded_cache),
                "--top-k",
                "5",
                "--fake",
                "--no-telemetry",
            ],
        )

        assert result.exit_code == 0, result.stdout
        assert "calls, up to $" in result.stdout
        assert out.read_bytes().startswith(b"%PDF")

    def test_preview_reports_no_estimate(self, tmp_path: Path) -> None:
        """--preview makes no call, so there is nothing to price. Catches a
        print moved outside the `is not None` guard, which would crash the
        one path in this command that costs nothing."""
        out = tmp_path / "cv.pdf"
        result = runner.invoke(
            app, ["cv", "--preview", "--data-dir", str(EXAMPLE), "--out", str(out)]
        )

        assert result.exit_code == 0, result.stdout
        assert "up to $" not in result.stdout


class TestTheBulletCache:
    def test_a_second_run_reuses_the_cached_bullets(self, tmp_path: Path) -> None:
        """Catches a CLI that never builds a cache, or builds one and drops it
        on the floor -- every run would pay full price with nothing visible to
        say so. Asserted on the files rather than on call counts, which the
        CLI does not expose."""
        cache_dir = tmp_path / "cache"
        args = [
            "cv",
            str(EXAMPLE / "roles/strong-match.txt"),
            "--out",
            str(tmp_path / "cv.pdf"),
            "--data-dir",
            str(EXAMPLE),
            "--cache-dir",
            str(cache_dir),
            "--top-k",
            "5",
            "--fake",
            "--no-telemetry",
        ]

        first = runner.invoke(app, args)

        assert first.exit_code == 0, first.output
        written = sorted(p.name for p in (cache_dir / "bullets").iterdir())
        assert written, "the first run stored nothing"

        second = runner.invoke(app, args)

        assert second.exit_code == 0, second.output
        assert sorted(p.name for p in (cache_dir / "bullets").iterdir()) == written

    def test_the_cache_honours_the_cache_dir_override(self, tmp_path: Path) -> None:
        """Catches bullets written to the repository's real .cache/ while
        --cache-dir pointed somewhere disposable -- the exact bug load_settings
        was changed to prevent for the usage log."""
        cache_dir = tmp_path / "elsewhere"
        result = runner.invoke(
            app,
            [
                "cv",
                str(EXAMPLE / "roles/strong-match.txt"),
                "--out",
                str(tmp_path / "cv.pdf"),
                "--data-dir",
                str(EXAMPLE),
                "--cache-dir",
                str(cache_dir),
                "--top-k",
                "5",
                "--fake",
                "--no-telemetry",
            ],
        )

        assert result.exit_code == 0, result.output
        assert (cache_dir / "bullets").is_dir()


class TestTheCvStore:
    def test_a_second_identical_run_reports_reuse(self, tmp_path: Path) -> None:
        """Catches a CLI that builds a store but never passes it, which would
        make every run pay full price with no visible difference."""
        args = _cv_args(tmp_path)

        first = runner.invoke(app, args)
        second = runner.invoke(app, args)

        assert first.exit_code == 0, first.output
        assert "reused" not in first.output
        assert second.exit_code == 0, second.output
        assert "reused" in second.output

    def test_a_reused_run_reports_no_calls_and_no_cost(self, tmp_path: Path) -> None:
        """The slice's headline, as the user sees it. Catches a reuse path
        that prints the cold estimate -- which is what the pre-flight figure
        did before the store was consulted ahead of it."""
        args = _cv_args(tmp_path)
        runner.invoke(app, args)

        second = runner.invoke(app, args)

        assert "0 calls, up to $0.0000" in second.output

    def test_the_reused_pdf_is_byte_identical(self, tmp_path: Path) -> None:
        """Reuse fixes a quality problem as well as a cost one: the model is
        not a pure function of its input, so two near-identical roles would
        otherwise yield two differently worded CVs. Catches a reuse that
        re-renders from cached bullets -- cheaper, but no longer the same
        document."""
        cold, warm = tmp_path / "cold.pdf", tmp_path / "warm.pdf"
        runner.invoke(app, _cv_args(tmp_path, out=cold))
        runner.invoke(app, _cv_args(tmp_path, out=warm))

        assert warm.read_bytes() == cold.read_bytes()

    def test_the_store_honours_the_cache_dir_override(self, tmp_path: Path) -> None:
        """Catches CVs written to the repository's real .cache/ while
        --cache-dir pointed somewhere disposable."""
        result = runner.invoke(app, _cv_args(tmp_path))

        assert result.exit_code == 0, result.output
        assert (tmp_path / "cache" / "cvs").is_dir()


def _cv_args(tmp_path: Path, out: Path | None = None) -> list[str]:
    """One `cv` invocation against the committed example, offline.

    The cache directory is shared across calls with the same ``tmp_path`` on
    purpose -- that is what makes the second run a warm one.
    """
    return [
        "cv",
        str(EXAMPLE / "roles/strong-match.txt"),
        "--out",
        str(out if out is not None else tmp_path / "cv.pdf"),
        "--data-dir",
        str(EXAMPLE),
        "--cache-dir",
        str(tmp_path / "cache"),
        "--top-k",
        "5",
        "--fake",
        "--no-telemetry",
    ]


def test_plan_lists_cut_positions_with_their_reason(seeded_cache, monkeypatch) -> None:
    """Catches a cut the user cannot see, which reads as a job silently
    missing from their CV."""
    monkeypatch.setattr("lazyapply_core.cli.cv.current_month", lambda: "2099-01")

    result = runner.invoke(
        app,
        [
            "plan",
            str(EXAMPLE / "roles/strong-match.txt"),
            "--data-dir",
            str(EXAMPLE),
            "--cache-dir",
            str(seeded_cache),
            "--fake",
        ],
    )

    assert result.exit_code == 0, result.stdout
    (line,) = (ln for ln in result.stdout.splitlines() if ln.startswith("cut "))
    assert "Orchid Labs" in line
    assert "ended over 15 years ago" in line
