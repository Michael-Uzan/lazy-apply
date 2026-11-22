"""Placeholder content, so the template can be judged before it costs anything.

Everything here is obviously fake. The point of ``lazyapply cv --preview`` is
to look at the layout -- margins, fonts, section spacing, whether it fits on
one page -- using the real profile's hard facts and stand-in prose. No model,
no network, no spend.
"""

from __future__ import annotations

from lazyapply_core.domain import CvBullet, CvContent, CvEntry, Position, Profile

_PLACEHOLDER_BULLET = "Placeholder bullet showing how a tailored line occupies the page."


def _period(position: Position) -> str:
    """Format a position's dates the way the template expects: "2022-present"."""
    return f"{position.start[:4]}–{'present' if position.end == 'present' else position.end[:4]}"


def placeholder_content(profile: Profile) -> CvContent:
    """A CvContent built from the profile's real positions and fake prose."""
    experience = tuple(
        CvEntry(
            label=position.company,
            url=position.url,
            period=_period(position),
            detail=position.title,
            bullets=(
                CvBullet(text=_PLACEHOLDER_BULLET, rank=0),
                CvBullet(text=_PLACEHOLDER_BULLET, rank=1),
            ),
        )
        for position in profile.positions
    )
    return CvContent(
        summary=(
            "Placeholder summary standing in for the tailored opening. It runs to "
            "roughly the length the template allows so the page budget can be "
            "judged by eye before any model is called."
        ),
        experience=experience,
        projects=(),
        hobbies="Placeholder hobbies line.",
    )
