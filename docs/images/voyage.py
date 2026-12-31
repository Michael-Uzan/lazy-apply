#!/usr/bin/env python3
"""Take the two pictures of the Voyage key guide (``docs/voyage-key.md``) that need no account.

    cd core && uv run --with playwright python ../docs/images/voyage.py

- ``voyage-1.png``: Voyage's login page
- ``voyage-5.png``: ``.env`` in a scratch home, as ``init`` writes it, with a made-up key

``voyage-2.png`` to ``voyage-4.png`` are behind a sign-in. They were taken by hand on
2026-12-29, cropped to the part that matters, and the key in the last one is under a solid box.
"""

from __future__ import annotations

import html
import os
import sys
import tempfile
from pathlib import Path

from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent
LOGIN = "https://dashboard.voyageai.com"
MADE_UP = "pa-this-is-a-made-up-key"

SCALE = 2
"""Pixels per point, so the text stays sharp on a dense screen."""


def env_page() -> str:
    """The ``.env`` that ``init`` writes, with a made-up key, as a page to photograph."""
    with tempfile.TemporaryDirectory() as folder:
        os.environ["LAZYAPPLY_HOME"] = str(Path(folder) / "LazyApply")
        from lazyapply_core.home import env_file
        from lazyapply_core.scaffold import create_missing

        create_missing(None)
        text = env_file().read_text()
    line = "VOYAGE_API_KEY="
    if line not in text:
        sys.exit(f"init no longer writes {line} to .env")
    body = html.escape(text).replace(line, f"<b>{line}{MADE_UP}</b>", 1)

    return (
        "<style>body{margin:0;background:#0c0f13;color:#dfe7ef;font:15px/1.6 Menlo,monospace}"
        "p{margin:0;padding:10px 20px;background:#1a2029;color:#5f6b7a}"
        "pre{margin:0;padding:20px;font:inherit;white-space:pre-wrap}b{color:#a6e05a}</style>"
        f"<div id=file><p>~/LazyApply/.env</p><pre>{body}</pre></div>"
    )


def main() -> None:
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel="chrome")
        page = browser.new_page(viewport={"width": 1200, "height": 720}, device_scale_factor=SCALE)
        page.set_content(env_page())
        page.locator("#file").screenshot(path=HERE / "voyage-5.png")
        page.goto(LOGIN)
        page.wait_for_load_state("networkidle")
        page.screenshot(path=HERE / "voyage-1.png", animations="disabled")
        browser.close()


if __name__ == "__main__":
    main()
