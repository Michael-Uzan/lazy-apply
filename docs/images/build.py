#!/usr/bin/env python3
"""Retake the README's terminal screenshots and its header image.

A screenshot taken by hand goes stale the first time a screen changes, and
nobody notices until a visitor sees a key the app no longer has. So every
image of the terminal UI is taken by this script, on the committed sample
(``data/example``, the fictional Dana Levi) with ``--fake``: no key, no model,
nothing private, and the same picture on every machine.

    cd core && uv run python ../docs/images/build.py

It runs in a throwaway home folder, stages the sample postings in every state
the dashboard draws, and saves:

- ``tui-dashboard.png``: the queue, a posting in each state it can end in
- ``tui-hard-facts.png``: the hard facts screen
- ``tui-evidence.png``: the evidence screen
- ``tui-polish.png``: the polish screen, on the story open there
- ``tui-info.png``: the Info screen, from its top
- ``hero.png``: the header image, the hard-facts screen and the dashboard beside the CV

Textual saves SVG; Google Chrome, run headless, turns it into PNG, because
GitHub shows an SVG screenshot's text in whatever font the visitor has.
``cv-example-top.png`` is not taken here: it is a crop of a rendered PDF.
"""

from __future__ import annotations

import asyncio
import os
import re
import subprocess
import sys
import tempfile
from datetime import datetime
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
ROLES = REPO / "data" / "example" / "roles"

CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
"""Where macOS keeps Chrome; ``CHROME`` in the environment overrides it."""

HERO_DASHBOARD = (104, 23)
"""The dashboard as the header image shows it: a small terminal, so its rows stay readable
when the picture is shrunk to a corner of the header."""

SIZE = (150, 46)
"""Terminal columns and rows: wide enough that the hard-facts help panel does not wrap
every word, short enough that the image reads at the README's width."""

FINTECH = ("Senior Full-Stack Engineer — Fintech Platform", "Meridian Systems")
FIRMWARE = ("Senior Embedded Firmware Engineer — Medical Devices", "Caliper Medical")

ROWS = (
    ("strong-match.txt", "quick", "exported", FINTECH, {}),
    ("strong-match.txt", "deep", "ready", FINTECH, {}),
    ("strong-match.txt", "deep", "doesnt_fit", FINTECH, {"verdict": "borderline", "gaps": ("r4",)}),
    (
        "bad-match.txt",
        "deep",
        "doesnt_fit",
        FIRMWARE,
        {"verdict": "skip", "gaps": tuple(f"r{i}" for i in range(1, 6))},
    ),
    ("strong-match.txt", "quick", "failed", FINTECH, {"error": "the model did not answer"}),
)
"""What the dashboard shows, oldest first: each state a posting can end in. Staged rather
than run, because the fake pipeline gives every posting the same role and the same verdict;
the statuses are the dashboard's to draw, and that is what the picture is of."""


class _NoOpen:
    """The screens may ask to open a file; a screenshot run opens nothing."""

    def open(self, *_args: object, **_kwargs: object) -> None:
        return None


async def _shoot(folder: Path) -> tuple[Path, Path, Path, Path, Path, Path]:
    from lazyapply_core.applications import profile_folder
    from lazyapply_core.cli._shared import run_for, settings_for
    from lazyapply_core.domain import JobState, Mode
    from lazyapply_core.ingest.loader import load_evidence_if_any
    from lazyapply_core.ingest.profile import load_profile
    from lazyapply_core.jobs.store import JobStore
    from lazyapply_core.service import build_deps
    from lazyapply_core.tui.app import LazyApplyApp
    from lazyapply_core.tui.session import Session

    settings = settings_for(None, "dana-levi", None)
    profile = load_profile(settings.profile_path)
    jobs = JobStore(settings.jobs_dir)
    for minute, (name, mode, state, (title, company), extra) in enumerate(ROWS):
        added = jobs.add(
            (ROLES / name).read_text(),
            profile_id=profile.profile_id,
            mode=Mode(mode),
            now=datetime(2026, 12, 16, 20, 50 + minute),
        )
        jobs.save(
            added.model_copy(
                update={"state": JobState(state), "title": title, "company": company, **extra}
            )
        )
    evidence = load_evidence_if_any(settings.evidence_dir)
    session = Session(
        settings=settings,
        profile=profile,
        evidence=evidence,
        deps=build_deps(
            settings, fake=True, run=run_for("tui", settings, no_telemetry=True), search=True
        ),
        jobs=jobs,
        out_dir=profile_folder(settings, profile.profile_id),
        top_k=5,
        opener=_NoOpen(),
    )
    app = LazyApplyApp(session)
    dashboard, facts = folder / "tui-dashboard.svg", folder / "tui-hard-facts.svg"
    small = folder / "hero-dashboard.svg"
    evidence_shot, polish_shot = folder / "tui-evidence.svg", folder / "tui-polish.svg"
    info_shot = folder / "tui-info.svg"
    async with app.run_test(size=SIZE) as pilot:
        await pilot.pause(1)
        app.save_screenshot(str(dashboard))
        await pilot.resize_terminal(*HERO_DASHBOARD)
        await pilot.pause(1)
        app.save_screenshot(str(small))
        await pilot.resize_terminal(*SIZE)
        await pilot.pause(1)
        await pilot.press("2")
        await pilot.pause(1)
        app.save_screenshot(str(facts))
        await pilot.press("3")
        await pilot.pause(1)
        await pilot.press("down", "enter")  # a story open, as the tab is used
        await pilot.pause(1)
        app.save_screenshot(str(evidence_shot))
        await pilot.press("p")
        await pilot.pause(1)
        app.save_screenshot(str(polish_shot))
        app.set_focus(None)  # in an answer's box a digit is text
        await pilot.press("0")
        await pilot.pause(1)
        app.save_screenshot(str(info_shot))

    return dashboard, facts, small, evidence_shot, polish_shot, info_shot


def _to_png(svg: Path, png: Path) -> None:
    """Draw ``svg`` at its own size in headless Chrome and keep the pixels."""
    view = re.search(r'viewBox="0 0 ([\d.]+) ([\d.]+)"', svg.read_text())
    if view is None:
        raise SystemExit(f"{svg.name} has no viewBox")
    width, height = (int(float(each) + 0.99) for each in view.groups())
    page = svg.with_suffix(".html")
    page.write_text(f'<body style="margin:0"><img src="{svg.name}" style="display:block"></body>')
    subprocess.run(
        [
            os.environ.get("CHROME", CHROME),
            "--headless=new",
            "--disable-gpu",
            "--hide-scrollbars",
            "--force-device-scale-factor=1",
            f"--window-size={width},{height}",
            f"--screenshot={png}",
            page.as_uri(),
        ],
        check=True,
        capture_output=True,
    )


def _framed(image: Image.Image, canvas: Image.Image, width: int, at: tuple[int, int]) -> None:
    """Paste ``image`` scaled to ``width``, with rounded corners and a soft shadow."""
    shown = image.convert("RGB").resize((width, image.height * width // image.width), Image.LANCZOS)
    pad = 40
    shadow = Image.new("RGBA", (shown.width + 2 * pad, shown.height + 2 * pad), (0, 0, 0, 0))
    ImageDraw.Draw(shadow).rounded_rectangle(
        [pad, pad, pad + shown.width, pad + shown.height], 18, fill=(0, 0, 0, 170)
    )
    shadow = shadow.filter(ImageFilter.GaussianBlur(22))
    canvas.paste(shadow, (at[0] - pad, at[1] - pad // 2), shadow)
    corners = Image.new("L", shown.size, 0)
    ImageDraw.Draw(corners).rounded_rectangle([0, 0, shown.width, shown.height], 14, fill=255)
    canvas.paste(shown, at, corners)


def _hero(facts: Path, dashboard: Path, cv: Path, out: Path) -> None:
    """The hard-facts screen, the dashboard small at its right, and the CV they make laid over
    both, on a dark gradient: what you type, what you queue, what you get."""
    width, height = 2400, 1250
    canvas = Image.new("RGB", (width, height))
    draw = ImageDraw.Draw(canvas)
    top, bottom = (17, 24, 39), (49, 30, 80)
    for y in range(height):
        share = y / height
        draw.line(
            [(0, y), (width, y)],
            fill=tuple(int(a + (b - a) * share) for a, b in zip(top, bottom, strict=True)),
        )
    _framed(Image.open(facts), canvas, 1450, (80, 170))
    _framed(Image.open(dashboard), canvas, 860, (1460, 70))
    _framed(Image.open(cv), canvas, 800, (1540, 560))
    canvas.save(out, optimize=True)


def main() -> None:
    with tempfile.TemporaryDirectory() as scratch:
        folder = Path(scratch)
        os.environ["LAZYAPPLY_HOME"] = str(folder / "home")
        subprocess.run(
            [
                str(Path(sys.executable).with_name("lazyapply")),
                "init",
                "--profile",
                "screenshots",
                "--full-name",
                "Screen Shot",
                "--email",
                "shots@example.com",
                "--headline",
                "Engineer",
            ],
            check=True,
            capture_output=True,
        )
        dashboard, facts, small, evidence_shot, polish_shot, info_shot = asyncio.run(_shoot(folder))
        for svg in (dashboard, facts, evidence_shot, polish_shot, info_shot):
            _to_png(svg, HERE / svg.with_suffix(".png").name)
        _to_png(small, small.with_suffix(".png"))  # only a part of the header, never committed
        _hero(
            HERE / "tui-hard-facts.png",
            small.with_suffix(".png"),
            HERE / "cv-example-top.png",
            HERE / "hero.png",
        )
    print("wrote the dashboard, hard-facts, evidence, polish, info and hero images in docs/images")


if __name__ == "__main__":
    main()
