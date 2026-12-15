"""Names for the per-application folder and its PDF."""

from lazyapply_core.config import REPO_ROOT, load_settings
from lazyapply_core.domain import Role
from lazyapply_core.service.application import folder_name, pdf_file_name, slugify


def make_role(title: str, company: str | None) -> Role:
    return Role(role_id="r", title=title, company=company, raw_text="posting")


def test_slugify_folds_accents_and_collapses_punctuation() -> None:
    """Catches a slug that keeps accents or slashes: ``Back/End`` must not
    become two path segments, and ``Sénior`` must not leave a non-ASCII
    folder name behind."""
    assert slugify("Sénior Back/End  Engineer!") == "senior-back-end-engineer"


def test_slugify_of_a_script_with_no_ascii_form_is_empty() -> None:
    """Catches a slug that invents a name (``-`` or ``unknown``) instead of
    saying it found nothing, which would stop the caller falling back."""
    assert slugify("工程师") == ""


def test_folder_name_joins_company_and_title() -> None:
    """Catches a folder named for the title alone: two companies hiring a
    "Senior Engineer" would share one."""
    role = make_role("Senior Engineer", "Meridian Systems")

    assert folder_name(role, "x") == "meridian-systems-senior-engineer"


def test_folder_name_without_a_company_uses_the_title() -> None:
    """Catches a name built from the string "None"."""
    assert folder_name(make_role("Senior Engineer", None), "strong-match") == "senior-engineer"


def test_folder_name_falls_back_to_the_file_stem_when_the_title_has_no_slug() -> None:
    """Catches an empty folder name, which would write the PDF straight
    into ``out/``."""
    assert folder_name(make_role("工程师", None), "Strong Match") == "strong-match"


def test_folder_name_with_nothing_usable_is_still_a_name() -> None:
    """Catches a last resort that returns "": every source empty must still
    give a folder."""
    assert folder_name(make_role("工程师", None), "工程师") == "role"


def test_pdf_file_name_keeps_the_name_as_written() -> None:
    """Catches slugifying the file name: the point is that it reads as the
    candidate's name when a recruiter opens it."""
    assert pdf_file_name("Dana Levi") == "Dana Levi.pdf"


def test_pdf_file_name_cannot_leave_its_folder() -> None:
    """Catches a profile name with a separator in it writing outside the
    application folder."""
    name = pdf_file_name("../Dana/Levi")

    assert "/" not in name
    assert "\\" not in name
    assert name == "..DanaLevi.pdf"


def test_out_dir_defaults_to_out_in_the_repo() -> None:
    """Catches a default relative to the working directory, which would
    scatter ``out/`` wherever the command happened to run."""
    assert load_settings().out_dir == REPO_ROOT / "out"
