"""The graph's nodes. One per step of the pipeline.

Separated from ``graph.py`` so that module stays wiring. The shape of the
pipeline is the thing a reader opens it to find out, and it was buried under
two hundred lines of node bodies.

Every node is thin on purpose. Each delegates to a function that is already
unit-tested without LangGraph -- ``build_plan``, ``build_content``,
``render_to_fit``, ``verify_content`` -- so the suite never needs a graph to
test the work, and this module never becomes the place the work lives.

``ComposeState`` and ``REPAIR_LIMIT`` live here rather than next to the wiring
for one reason: the import has to run one way. The nodes need the state type
and the graph needs the nodes, so the state type travels with the nodes and
``graph.py`` re-exports both for the call sites that already import them from
there.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime
from typing import TypedDict

from lazyapply_core.compose.base import Composer
from lazyapply_core.compose.cache import BulletCache
from lazyapply_core.compose.content import build_content
from lazyapply_core.compose.cutoff import apply_cutoff
from lazyapply_core.compose.experience import join_summary
from lazyapply_core.compose.keys import TEMPLATE_VERSION, position_key
from lazyapply_core.compose.plan import build_plan
from lazyapply_core.compose.quota import apply_quota
from lazyapply_core.compose.render.measured import RenderedCv
from lazyapply_core.compose.savings import position_tokens, summary_tokens
from lazyapply_core.compose.schema import PositionBullets
from lazyapply_core.compose.store import CvStore
from lazyapply_core.compose.verify.content import must_haves_by_line, verify_content
from lazyapply_core.compose.vocab import build_vocabulary
from lazyapply_core.domain import (
    CvContent,
    CvManifest,
    Evidence,
    FitReport,
    ManifestBullet,
    PositionPlan,
    Profile,
    Role,
    SelectionPlan,
    Violation,
)
from lazyapply_core.telemetry import Run

REPAIR_LIMIT = 1
"""How many times a failing position may be re-composed.

A bound, not a retry budget. A model that could not ground its claim when
told exactly which claim was wrong will not ground it on the third ask, and
spending a call to find that out costs money and hides the failure behind a
CV that happens to pass on a later round for a different reason.
"""


class ComposeState(TypedDict, total=False):
    """Everything the graph reads and writes.

    ``total=False`` because the input keys are set by the caller and the rest
    are filled by nodes as they run. A node that reads a key an earlier node
    sets uses ``state["key"]`` -- a KeyError there is a missing edge, which is
    exactly the failure worth crashing on.
    """

    # --- set by the caller --------------------------------------------------
    report: FitReport
    role: Role
    profile: Profile
    evidence: dict[str, Evidence]

    now: str
    """The current month, ``YYYY-MM``. Read only by ``select``, and only when it
    has to build the plan: the cutoff takes it as a parameter rather than
    reading the clock, so the graph and ``pipeline`` agree on one plan."""

    cache: BulletCache | None
    """Where composed bullets are read from and written to. ``None`` disables
    reuse, which is what the offline tests of the uncached path pass."""

    store: CvStore | None
    """Where the finished CV is written. Read only by ``persist``.

    The matching *read* is not here: ``pipeline`` checks the store before it
    prices the run, because a stored CV costs nothing and a node cannot get
    in front of an estimate computed before ``invoke``.
    """

    plan_key: str
    """Identifies the whole CV. Computed by ``pipeline``, which needs it for
    the store lookup, and carried here so ``persist`` stores under the very
    key that was looked up."""

    model_id: str
    """The composer's own model id, folded into every cache key.

    In state rather than read from settings, and seeded by ``pipeline`` from
    ``composer.model_id``, so there is exactly one place the value comes
    from. Two sources would disagree the moment they could: a ``--fake`` run
    takes its composer from ``build_composer`` and its model name from
    settings, so keying on settings would file the fake's quoted-evidence
    bullets under the real model's id and serve them to a paying run.
    """

    run: Run | None
    """Where cache hits are logged. ``None`` logs nothing."""

    # --- filled by nodes ----------------------------------------------------
    plan: SelectionPlan
    bullets: dict[str, PositionBullets]
    summary: str
    content: CvContent
    rendered: RenderedCv
    violations: tuple[Violation, ...]
    repairs: int
    trims: int

    render_profile: Profile
    """The profile as the page was rendered, which differs from ``profile`` when
    the loop dropped the hobbies line. ``fill`` renders against this one."""

    html: str
    """The markup ``rendered`` was produced from, kept so ``persist`` can
    store the pair without re-assembling one half of it."""


def select(state: ComposeState) -> ComposeState:
    """Decide what will be written, before anything is.

    Returns ``{}`` when the state already carries a plan. ``pipeline`` builds
    and quotas one in order to price the run before spending anything, and
    rebuilding it here would compose against a different object than the one
    that was priced -- the same skip-what-is-already-written rule
    ``compose_node`` has had since slice 5.

    Three stages otherwise, deliberately separate. ``build_plan`` groups the
    matched requirements by employer and sources each heading's hard facts;
    ``apply_cutoff`` removes jobs that are too many or too old; ``apply_quota``
    then cuts each remaining position to what the page holds. The cuts
    belong here rather than inside ``build_plan`` so that grouping can be
    tested without a page budget quietly deciding the answer -- and it
    belongs *before* ``compose_node`` so the model is never paid to write a
    bullet the trim loop would discard.
    """
    if state.get("plan") is not None:
        return {}

    plan = build_plan(
        report=state["report"],
        role=state["role"],
        profile=state["profile"],
        evidence=tuple(state["evidence"].values()),
    )
    recent = apply_cutoff(plan, profile=state["profile"], role=state["role"], now=state["now"])

    return {"plan": recent.model_copy(update={"positions": apply_quota(recent.positions)})}


def compose_node(composer: Composer) -> Callable[[ComposeState], ComposeState]:
    """One model call per position -- skipping any already written or cached.

    Three sources fill ``bullets``, in order of cost: what an earlier round
    left in state, what the cache holds, and the model. One skip rule covers
    all three, which is what keeps "how many model calls did this cost"
    answerable in one place -- and what let slice 7's repair cycle land
    without touching this node: ``repair`` clears only the failing positions
    and routes back here.

    Reads the cache but never writes it. ``persist`` does the writing, so that
    only bullets from a finished page are ever stored.
    """

    def compose(state: ComposeState) -> ComposeState:
        cache = state.get("cache")
        written = dict(state.get("bullets") or {})

        for position in state["plan"].positions:
            if position.position_id in written:
                continue

            stored = cache.get(_key(state, position)) if cache is not None else None
            if stored is not None:
                written[position.position_id] = stored
                _record_reuse(state, position, stored)
                continue

            written[position.position_id] = composer.write_position(
                position,
                evidence=state["evidence"],
                profile=state["profile"],
                role=state["role"],
            )

        return {"bullets": written}

    return compose


def summarize_node(composer: Composer) -> Callable[[ComposeState], ComposeState]:
    """One call, last, seeing the bullets that were actually written."""

    def summarize(state: ComposeState) -> ComposeState:
        bullets = tuple(
            bullet for written in state["bullets"].values() for bullet in written.bullets
        )
        opening = state["plan"].summary_opening
        written = composer.write_summary(
            bullets, role=state["role"], profile=state["profile"], opening=opening
        )
        return {"summary": join_summary(opening, written.text)}

    return summarize


def assemble(state: ComposeState) -> ComposeState:
    """Join the plan's facts with the model's prose."""
    return {
        "content": build_content(state["plan"], bullets=state["bullets"], summary=state["summary"])
    }


def render(state: ComposeState) -> ComposeState:
    """Lay the page out, trimming the weakest bullet until it fits.

    ``render_to_fit`` is imported here rather than at module scope because it
    reaches WeasyPrint, whose native libraries are off the loader's default
    search path on Apple Silicon -- so a module-level import would load them
    (and on failure relaunch the whole process) for every command, since
    ``cli/__init__`` imports ``cv.py`` to register it and ``cv.py`` reaches
    this module. Same reason the CLI defers its own WeasyPrint import; there
    is a test asserting the import stays out.
    """
    from lazyapply_core.compose.link_line import link_entries, reserve_link_line
    from lazyapply_core.compose.render.loop import render_to_fit

    covers = must_haves_by_line(state["bullets"], plan=state["plan"], role=state["role"])
    shown = {entry.label for entry in state["content"].projects}
    candidates = link_entries(
        state["plan"],
        shown=shown,
        profile=state["profile"],
        evidence=tuple(state["evidence"].values()),
    )
    content = reserve_link_line(state["profile"], state["content"], candidates)
    result = render_to_fit(state["profile"], content, covers=covers)
    return {
        "rendered": result.rendered,
        "content": result.content,
        "html": result.html,
        "render_profile": result.profile,
        "trims": result.trims,
        "violations": result.violations,
    }


def fill_node(composer: Composer) -> Callable[[ComposeState], ComposeState]:
    """Add ranked projects to a page that has room, then the link line.

    Skips a page that did not fit: filling a failed layout would only bury the
    violation the caller has to report. Imports lazily, as ``render`` does.
    """

    def fill(state: ComposeState) -> ComposeState:
        if state.get("violations"):
            return {}

        from lazyapply_core.compose.fill import fill_projects
        from lazyapply_core.compose.render.loop import FitResult

        previous = FitResult(
            state["rendered"],
            state["content"],
            state.get("trims", 0),
            (),
            state["render_profile"],
            state["html"],
        )
        result = fill_projects(
            previous=previous,
            plan=state["plan"],
            bullets=state["bullets"],
            summary=state["summary"],
            role=state["role"],
            profile=state["profile"],
            evidence=state["evidence"],
            composer=composer,
            cache=state.get("cache"),
            model_id=state.get("model_id", ""),
        )

        return {
            "plan": result.plan,
            "bullets": result.bullets,
            "content": result.fit.content,
            "rendered": result.fit.rendered,
            "html": result.fit.html,
            "render_profile": result.fit.profile,
        }

    return fill


def verify(state: ComposeState) -> ComposeState:
    """Every content check, before anything is rendered.

    Before, because a CV that fails fact-checking should not cost a render,
    and because an early repair is cheaper than a late one.
    """
    vocabulary = build_vocabulary(
        evidence=state["evidence"].values(),
        profile=state["profile"],
        role=state["role"],
    )
    violations = verify_content(
        state["bullets"],
        role=state["role"],
        plan=state["plan"],
        profile=state["profile"],
        evidence=state["evidence"],
        vocabulary=vocabulary,
        content=state["content"],
        summary=state["summary"],
    )

    return {"violations": violations}


def repair(state: ComposeState) -> ComposeState:
    """Forget the failing positions so ``compose`` writes them again.

    Clearing the entries rather than calling the composer here is what keeps
    ``compose`` the only node that talks to a model: one place to count calls,
    one place the cache hooks into. ``compose``'s skip-what-is-written rule
    does the rest.

    Only the failing positions are cleared. That is the saving the
    per-position granularity exists for, and the reason ``Violation`` carries
    a ``position_id``.
    """
    failing = {v.position_id for v in state["violations"] if v.position_id}
    kept = {pid: written for pid, written in state["bullets"].items() if pid not in failing}
    return {"bullets": kept, "repairs": state.get("repairs", 0) + 1}


def recheck_coverage(state: ComposeState) -> ComposeState:
    """Coverage again, after trimming.

    Content verification runs before render; ``trim`` drops bullets after it.
    Rank makes losing the last line behind a met must-have unlikely -- that
    line is rank 0 and dropped last -- but unlikely is not impossible, and a
    page whose verdict it no longer justifies must not ship.
    """
    return {
        "violations": (
            *state.get("violations", ()),
            *verify_content(
                _bullets_of(state["content"], state["bullets"]),
                role=state["role"],
                plan=state["plan"],
                profile=state["profile"],
                evidence=state["evidence"],
                vocabulary=frozenset(),
                trimmed=True,
            ),
        )
    }


def persist(state: ComposeState) -> ComposeState:
    """Cache the bullets, then store the finished CV and its manifest.

    Reached only when ``graph.after_coverage`` finds no violation left. Both
    caches are read back without asking the model again, so a failure written
    to either repeats forever -- and nothing would ever pay the call that
    noticed.

    The bullets were once cached as soon as their facts passed. A line too
    long for the page was then reread on every run, and the posting could not
    produce a CV until the cache was deleted by hand.

    The HTML stored is the markup that was measured, carried through state
    from the render loop rather than rebuilt here. Rebuilding would only
    probably match: the loop trims between renders. The content is stored
    beside it for the same reason: it is the one the loop and the project fill
    ended on, which is the page a later revision has to start from.
    """
    cache = state.get("cache")
    if cache is not None:
        for position in state["plan"].positions:
            written = state["bullets"].get(position.position_id)
            if written is not None:
                cache.put(_key(state, position), written)

    store = state.get("store")
    if store is None:
        return {}

    store.put(
        state["plan_key"],
        pdf=state["rendered"].pdf,
        html=state["html"],
        content=state["content"],
        manifest=_manifest(state),
    )

    return {}


def _manifest(state: ComposeState) -> CvManifest:
    """Provenance for the stored CV, from the state that produced it."""
    keys = {position.position_id: _key(state, position) for position in state["plan"].positions}
    bullets = tuple(
        ManifestBullet(
            requirement_id=bullet.requirement_id,
            evidence_id=evidence_id,
            position_key=keys[position_id],
        )
        for position_id, written in state["bullets"].items()
        for bullet in written.bullets
        for evidence_id in bullet.evidence_ids
    )
    role = state["role"]
    created = datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")

    spent = [
        position_tokens(
            position, state["bullets"][position.position_id], evidence=state["evidence"], role=role
        )
        for position in state["plan"].positions
    ]
    spent.append(
        summary_tokens(
            state["bullets"],
            state["summary"],
            role=role,
            profile=state["profile"],
            opening=state["plan"].summary_opening,
        )
    )

    return CvManifest(
        plan_key=state["plan_key"],
        role_id=role.role_id,
        role_title=role.title,
        role=role,
        company=role.company or "",
        profile_id=state["profile"].profile_id,
        profile_version=state["report"].profile_version,
        template_version=TEMPLATE_VERSION,
        created_at=created,
        bullets=bullets,
        input_tokens=sum(tokens.input for tokens in spent),
        output_tokens=sum(tokens.output for tokens in spent),
    )


def _record_reuse(state: ComposeState, position: PositionPlan, stored: PositionBullets) -> None:
    run = state.get("run")
    if run is None:
        return

    tokens = position_tokens(position, stored, evidence=state["evidence"], role=state["role"])
    run.record_hit(state["model_id"], input_tokens=tokens.input, output_tokens=tokens.output)


def _key(state: ComposeState, position: PositionPlan) -> str:
    """One position's cache key.

    ``model_id`` defaults to empty rather than raising, so a graph invoked
    without it still runs -- with every key filed under the same blank model.
    Only ``pipeline`` builds the real state, and it always sets it.
    """
    return position_key(position, by_id=state["evidence"], model_id=state.get("model_id", ""))


def _bullets_of(
    content: CvContent, written: dict[str, PositionBullets]
) -> dict[str, PositionBullets]:
    """The written bullets, narrowed to the lines still on the page.

    Trimming removes ``CvBullet``s and the coverage check needs
    ``ComposedBullet``s. They are joined on requirement and text together: text
    alone kept a trimmed line alive whenever another requirement was answered by
    the same sentence, and trim never rewrites a line, so both halves survive
    untouched.
    """
    surviving = {(bullet.requirement_id, bullet.text) for bullet in content.all_bullets}
    return {
        position_id: PositionBullets(
            bullets=[b for b in bullets.bullets if (b.requirement_id, b.text) in surviving]
        )
        for position_id, bullets in written.items()
    }
