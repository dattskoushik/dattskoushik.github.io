"""Build and content-contract tests for dattskoushik.github.io."""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR / "scripts"))

import build_static  # noqa: E402

BANNED_WORDS = [
    "delve",
    "tapestry",
    "landscape",
    "testament",
    "beacon",
    "pivotal",
    "multifaceted",
    "vibrant",
    "harness",
    "comprehensive",
    "foster",
    "demystify",
    "paradigm",
    "holistic",
    "utilize",
    "leverage",
    "passionate",
    "results-driven",
]


def test_build_and_validate_outputs(tmp_path: Path) -> None:
    """Building into a clean directory produces all required outputs and passes validation."""
    dist_dir = tmp_path / "dist"
    build_static.build_site(dist_dir)

    expected_files = [
        "index.html",
        "about.html",
        "projects.html",
        "resume.html",
        "personal.html",
        "blog/index.html",
        "blog/articles.json",
        "blog/search.json",
        "assets/vendor/oat.min.css",
        "assets/vendor/oat.min.js",
        "assets/js/theme.js",
        "assets/resume/resume_.pdf",
        ".nojekyll",
    ]
    for rel in expected_files:
        assert (dist_dir / rel).is_file(), f"Missing built artifact: {rel}"

    assert build_static.validate_site(ROOT_DIR, dist_dir) == []


def test_data_contracts() -> None:
    assert build_static.validate_data_contracts(ROOT_DIR) == []


def test_resume_pdf_present_and_non_empty() -> None:
    assert build_static.validate_resume_pdf(ROOT_DIR) == []


def test_no_banned_words_in_canonical_json() -> None:
    """Ensure calibrated JSON copy avoids banned buzzwords."""
    pattern = re.compile(
        r"\b(" + "|".join(re.escape(w) for w in BANNED_WORDS) + r")\b",
        re.IGNORECASE,
    )
    for rel in ("data/experience.json", "data/projects.json"):
        raw_text = (ROOT_DIR / rel).read_text(encoding="utf-8")
        # Ensure valid JSON
        json.loads(raw_text)
        matches = sorted({m.group(0).lower() for m in pattern.finditer(raw_text)})
        assert not matches, f"Banned words found in {rel}: {matches}"


def test_no_obsolete_assets_or_committed_html() -> None:
    assert not (ROOT_DIR / "assets" / "vendor" / "oat.css").exists()
    assert not (ROOT_DIR / "assets" / "images" / "profile_placeholder.png").exists()
    for mini in (
        "api-optimization",
        "async-worker",
        "ingestion-api",
        "log-parser",
        "rate-limiter",
    ):
        assert not (ROOT_DIR / "assets" / "code_reference" / mini).exists()
