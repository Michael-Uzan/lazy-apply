"""What a stored CV records about itself.

A PDF on disk is not reusable on its own. Nothing in the bytes says which
posting it was aimed at, which profile's facts it carries, or which template
laid it out -- so nothing can tell a current CV from one built before the user
corrected a date. The manifest is what makes reuse a decision rather than a
guess.

``profile_version`` and ``template_version`` are the two fields that do the
invalidating, and both are already folded into ``plan_key`` -- so a changed
profile produces a different key and never reaches a stale directory. They
are recorded here as well because a key explains nothing to a human reading
``.cache/cvs/`` by hand.

``created_at`` is a string, not a ``datetime``: the manifest's whole purpose
is to survive a round trip through a JSON file, and a string that is exactly
what was written is one fewer serialisation convention to get wrong.

The design's ``requirement_vector`` field is deliberately absent. Its only
consumer is the "94% similar to Meridian Systems. Reuse? [y/N]" prompt, which
appears in no slice of the design's own build order and needs a threshold
tuned from labelled role pairs the golden set does not yet carry. Exact
``plan_key`` equality is the reuse gate; the vector was only ever display.
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict

from lazyapply_core.domain.role import Role


class ManifestBullet(BaseModel):
    """One line's provenance: what it answered, from what, written when."""

    model_config = ConfigDict(frozen=True)

    requirement_id: str
    evidence_id: str
    position_key: str
    """Which bullet-cache entry this line belongs to.

    Recorded rather than the text, which the PDF already carries -- a
    manifest that duplicated the prose would double the storage and add no
    provenance.
    """


class CvManifest(BaseModel):
    """Why a stored CV was built, and what would invalidate it."""

    model_config = ConfigDict(frozen=True)

    plan_key: str
    role_id: str

    role_title: str
    role: Role
    """The posting's decomposition, kept with the CV. A revision needs the
    requirements to keep coverage honest, and reading them from the roles cache
    would make a stored CV depend on a directory the user is free to clear."""

    company: str
    """The posting in words as well as by hash. "Reuse the CV you made for
    Meridian Systems?" cannot be asked from a role_id."""

    profile_id: str | None = None
    """Whose CV this is. A key is typed by hand into ``moves`` and ``revise``,
    and the wrong profile's evidence would rewrite it. None on a CV stored
    before this was recorded, which is then not checked: refusing it would mean
    composing it, and paying for it, again."""

    profile_version: str
    template_version: int
    created_at: str
    bullets: tuple[ManifestBullet, ...] = ()

    parent: int | None = None
    """The version this one was revised from, or None for a CV as generated.

    Undo goes here rather than to the version number below this one. After
    v1 -> v2 -> undo -> v3, "one lower" is v2, the revision the user had
    already taken back; the version a revision came from is the one undo means.
    """

    input_tokens: int = 0
    output_tokens: int = 0
    """Roughly what composing this CV took, so a reuse can say what it saved.
    Zero on a CV stored before these were recorded."""
