"""Static site generator and validator for dattskoushik.github.io.

Builds all pages and static assets into a clean `dist/` directory using
Python 3.12+, Jinja2, and Markdown.
"""

from __future__ import annotations

import argparse
import json
import posixpath
import shutil
import sys
from datetime import datetime
from html.parser import HTMLParser
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlparse

import jinja2
import markdown

ROOT_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT_DIR / "data"
EXPERIENCE_JSON = DATA_DIR / "experience.json"
PROJECTS_JSON = DATA_DIR / "projects.json"
ARTICLES_DIR = ROOT_DIR / "blog" / "articles"
ARTICLES_JSON = ROOT_DIR / "blog" / "articles.json"
PHOTOS_JSON = ROOT_DIR / "assets" / "images" / "gallery" / "photos.json"
POEMS_JSON = ROOT_DIR / "assets" / "poetry" / "poems.json"
PROFILE_WEBP = ROOT_DIR / "assets" / "images" / "profile.webp"
TEMPLATES_DIR = ROOT_DIR / "templates"
DIST_DIR = ROOT_DIR / "dist"

STATIC_FILES = [
    Path("assets/css/site.css"),
    Path("assets/vendor/oat.min.css"),
    Path("assets/vendor/oat.min.js"),
    Path("assets/js/theme.js"),
    Path("assets/resume/resume_.pdf"),
    Path(".nojekyll"),
]

REQUIRED_EXPERIENCE_KEYS = [
    "name",
    "full_name",
    "initials",
    "headline",
    "role_label",
    "location",
    "email",
    "github",
    "linkedin",
    "resume_pdf",
    "summary",
    "about_paragraphs",
    "hero_tags",
    "principles",
    "roles",
    "core_stack",
    "education",
]

REQUIRED_PROJECT_KEYS = [
    "slug",
    "title",
    "stack",
    "problem",
    "architecture",
    "failure_mode_handled",
    "benchmark",
    "repo_url",
    "diagram_ascii",
]


def load_json(filepath: Path) -> Any:
    """Load and parse a UTF-8 JSON file, raising a clear error on failure."""
    if not filepath.is_file():
        raise FileNotFoundError(f"Required JSON file not found: {filepath}")
    try:
        return json.loads(filepath.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"Invalid JSON in {filepath}: {exc}") from exc


def parse_markdown_metadata(content: str) -> dict[str, str]:
    """Parse title, date, category, summary, and body from inline blog metadata."""
    lines = content.splitlines()
    title = ""
    date = ""
    category = ""
    has_separator = False
    body_start_idx = 0

    if lines and lines[0].startswith("# "):
        title = lines[0][2:].strip()
        body_start_idx = 1

    for idx, line in enumerate(lines[1:], start=1):
        stripped = line.strip()
        if stripped == "---":
            has_separator = True
            body_start_idx = idx + 1
            break
        if stripped.startswith("**Date:**"):
            date = stripped.removeprefix("**Date:**").strip()
        elif stripped.startswith("**Category:**"):
            category = stripped.removeprefix("**Category:**").strip()

    body = "\n".join(lines[body_start_idx:]).strip() if has_separator else ""

    summary = ""
    for line in body.splitlines():
        stripped = line.strip()
        if stripped and not stripped.startswith(("#", "```", "|")):
            summary = stripped[:157] + "..." if len(stripped) > 160 else stripped
            break

    return {
        "title": title,
        "date": date,
        "category": category,
        "has_separator": "true" if has_separator else "",
        "body": body,
        "summary": summary,
    }


def _copy_static_assets(dist_dir: Path) -> None:
    """Copy required vendored frontend assets, resume PDF, and optional profile photo."""
    for rel_path in STATIC_FILES:
        src = ROOT_DIR / rel_path
        if not src.is_file():
            raise FileNotFoundError(f"Required static asset missing: {src}")
        dst = dist_dir / rel_path
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)

    if PROFILE_WEBP.is_file():
        dst = dist_dir / "assets" / "images" / "profile.webp"
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(PROFILE_WEBP, dst)


def _load_optional_json_list(filepath: Path, key: str) -> list[dict[str, Any]]:
    if not filepath.is_file():
        return []
    data = load_json(filepath)
    items = data.get(key, [])
    return items if isinstance(items, list) else []


def build_site(dist_dir: Path = DIST_DIR) -> dict[str, Any]:
    """Build the complete static site into a clean `dist_dir`."""
    print("=" * 60)
    print(f"Building static site into {dist_dir} ...")
    print("=" * 60)

    if dist_dir.exists():
        shutil.rmtree(dist_dir)
    dist_dir.mkdir(parents=True, exist_ok=True)
    blog_dist = dist_dir / "blog"
    blog_dist.mkdir(parents=True, exist_ok=True)

    env = jinja2.Environment(
        loader=jinja2.FileSystemLoader(str(TEMPLATES_DIR)),
        autoescape=jinja2.select_autoescape(["html", "xml"]),
    )
    current_year = datetime.now().year
    has_profile_image = PROFILE_WEBP.is_file()

    # Load canonical data files
    experience = load_json(EXPERIENCE_JSON)
    projects = load_json(PROJECTS_JSON).get("projects", [])
    articles_raw = load_json(ARTICLES_JSON).get("articles", [])
    photos_data = _load_optional_json_list(PHOTOS_JSON, "photos")
    poems_data = _load_optional_json_list(POEMS_JSON, "poems")

    real_photos = [
        p for p in photos_data if "via.placeholder.com" not in str(p.get("path", ""))
    ]

    # Collect unique sorted tags for Cmd+K filter
    all_tags = sorted(
        {
            tag.lower()
            for project in projects
            for tag in project.get("tags", [])
            if isinstance(tag, str) and tag.strip()
        }
    )

    tab_label_overrides = {
        "contract-first-etl": "Local Lakehouse",
        "streaming-data-platform": "Streaming Platform",
        "healthcare-lakehouse": "Healthcare Ingestion",
    }
    callout_label_overrides = {
        "contract-first-etl": "LOCAL SANDBOX NOTES",
        "streaming-data-platform": "ARCHITECTURE FOCUS",
        "healthcare-lakehouse": "SCHEMA BOUNDARIES",
    }
    pipeline_flow_overrides = {
        "contract-first-etl": "NDJSON → Pydantic v2 Gate → Parquet / Quarantine → DuckDB + dbt MERGE",
        "cdc-silent-corruption": "Debezium CDC → Kafka → Spark Schema Gate → Delta Silver / DLQ",
        "spark-oom-skew": "Fact (10B+) + Dim → Salt Key (0..9) → Hinted SortMergeJoin → Agg",
        "airflow-n-plus-1-rate-limit": "Airflow (5-slot Pool) → Bulk Export + Tenacity Backoff → Staging",
        "streaming-data-platform": "Producers → Kafka → Flink (K8s Checkpoints) → Snowflake Sink",
        "healthcare-lakehouse": "JSON / HL7 / EDI → Airflow + PySpark → Snowflake → dbt Marts",
    }
    enriched_projects: list[dict[str, Any]] = []
    for project in projects:
        slug = project.get("slug", "")
        category = str(project.get("category", "")).strip()
        kind = "postmortem" if "post-mortem" in category.lower() else "system"
        first_line = str(project.get("diagram_ascii", "")).splitlines()[0].strip() if project.get("diagram_ascii") else ""
        pipeline_flow = (
            project.get("pipeline_flow")
            or pipeline_flow_overrides.get(slug)
            or (first_line.replace("->", "→") if first_line else " → ".join(project.get("stack", [])[:4]))
        )
        enriched_projects.append(
            {
                **project,
                "kind": kind,
                "pipeline_flow": pipeline_flow,
                "tab_label": project.get("tab_label") or tab_label_overrides.get(slug, project.get("title", slug)[:20]),
                "callout_label": project.get("callout_label") or callout_label_overrides.get(slug, "ARCHITECTURE NOTES"),
            }
        )

    featured_projects = [p for p in enriched_projects if p.get("featured")] or enriched_projects[:2]
    system_projects = [p for p in enriched_projects if p["kind"] == "system"]
    flagship_projects = system_projects[:2] if len(system_projects) >= 2 else enriched_projects[:2]
    flagship_slugs = {p["slug"] for p in flagship_projects}
    secondary_projects = [p for p in enriched_projects if p["slug"] not in flagship_slugs]
    systems_count = len(system_projects)
    postmortem_count = sum(1 for p in enriched_projects if p["kind"] == "postmortem")

    common_ctx = {
        "site": experience,
        "experience": experience,
        "current_year": current_year,
        "has_profile_image": has_profile_image,
    }

    # --- Blog Articles ---
    articles_sorted = sorted(articles_raw, key=lambda x: x.get("date", ""), reverse=True)
    processed_articles: list[dict[str, Any]] = []
    article_template = env.get_template("article.html")

    for article in articles_sorted:
        slug = article["slug"]
        md_file = ARTICLES_DIR / f"{slug}.md"
        if not md_file.is_file():
            raise FileNotFoundError(f"Markdown file missing for article '{slug}': {md_file}")

        parsed = parse_markdown_metadata(md_file.read_text(encoding="utf-8"))
        html_body = markdown.markdown(
            parsed["body"], extensions=["fenced_code", "tables", "nl2br"]
        )
        final_article = {
            "slug": slug,
            "title": article.get("title") or parsed["title"],
            "short_label": article.get("short_label") or (article.get("title") or parsed["title"]).split()[0],
            "topic_label": article.get("topic_label") or (article.get("category") or parsed["category"]),
            "date": article.get("date") or parsed["date"],
            "category": article.get("category") or parsed["category"],
            "excerpt": article.get("excerpt") or parsed["summary"],
            "pull_quote": article.get("pull_quote", ""),
            "readTime": article.get("readTime", "5 min"),
            "tags": article.get("tags", []),
            "url": f"{slug}.html",
            "body_html": html_body,
        }

        article_html = article_template.render(
            **common_ctx,
            root="..",
            active_page="blog",
            title=final_article["title"],
            description=final_article["excerpt"],
            category=final_article["category"],
            topic_label=final_article["topic_label"],
            pull_quote=final_article["pull_quote"],
            date=final_article["date"],
            read_time=final_article["readTime"],
            content=html_body,
        )
        (blog_dist / f"{slug}.html").write_text(article_html, encoding="utf-8")
        print(f"  ✓ blog/{slug}.html")
        processed_articles.append(final_article)

    # --- Blog Index ---
    blog_index_html = env.get_template("blog_index.html").render(
        **common_ctx,
        root="..",
        active_page="blog",
        title="Writing",
        description="Technical articles on data pipelines, PostgreSQL query planning, and Python performance.",
        articles=processed_articles,
    )
    (blog_dist / "index.html").write_text(blog_index_html, encoding="utf-8")
    print("  ✓ blog/index.html")

    # --- Blog JSON Artifacts ---
    shutil.copy2(ARTICLES_JSON, blog_dist / "articles.json")
    print("  ✓ blog/articles.json")

    search_data = [
        {
            "slug": a["slug"],
            "title": a["title"],
            "date": a["date"],
            "category": a["category"],
            "summary": a["excerpt"],
            "tags": a["tags"],
            "readTime": a["readTime"],
            "url": a["url"],
        }
        for a in processed_articles
    ]
    (blog_dist / "search.json").write_text(
        json.dumps(search_data, indent=2) + "\n", encoding="utf-8"
    )
    print("  ✓ blog/search.json")

    # --- Root Pages ---
    index_html = env.get_template("index.html").render(
        **common_ctx,
        root=".",
        active_page="home",
        title=experience["role_label"],
        description=experience["summary"],
        featured_projects=featured_projects,
        total_projects=len(enriched_projects),
        recent_articles=processed_articles[:2],
    )
    (dist_dir / "index.html").write_text(index_html, encoding="utf-8")
    print("  ✓ index.html")

    about_html = env.get_template("about.html").render(
        **common_ctx,
        root=".",
        active_page="about",
        title="About",
        description=f"About {experience['full_name']} — {experience['headline']}",
    )
    (dist_dir / "about.html").write_text(about_html, encoding="utf-8")
    print("  ✓ about.html")

    projects_html = env.get_template("projects.html").render(
        **common_ctx,
        root=".",
        active_page="projects",
        title="Projects & Systems",
        description="Data pipelines, failure modes, benchmarks, and architectural diagrams.",
        projects=enriched_projects,
        flagship_projects=flagship_projects,
        secondary_projects=secondary_projects,
        total_projects=len(enriched_projects),
        systems_count=systems_count,
        postmortem_count=postmortem_count,
        all_tags=all_tags,
    )
    (dist_dir / "projects.html").write_text(projects_html, encoding="utf-8")
    print("  ✓ projects.html")

    resume_html = env.get_template("resume.html").render(
        **common_ctx,
        root=".",
        active_page="resume",
        title="Experience",
        description=f"Resume and engineering experience for {experience['full_name']}.",
    )
    (dist_dir / "resume.html").write_text(resume_html, encoding="utf-8")
    print("  ✓ resume.html")

    personal_html = env.get_template("personal.html").render(
        **common_ctx,
        root=".",
        active_page="personal",
        title="Personal",
        description="Photography and poetry.",
        poems=poems_data,
        real_photos=real_photos,
    )
    (dist_dir / "personal.html").write_text(personal_html, encoding="utf-8")
    print("  ✓ personal.html")

    # --- Static Assets ---
    _copy_static_assets(dist_dir)
    print("  ✓ copied static assets (site.css, oat.min.css, oat.min.js, theme.js, resume_.pdf, .nojekyll)")

    print("=" * 60)
    print("✓ Build complete!")
    print("=" * 60)

    return {
        "articles": processed_articles,
        "projects": projects,
        "experience": experience,
    }


class _LinkExtractor(HTMLParser):
    """Collect href and src attribute values from HTML documents."""

    def __init__(self) -> None:
        super().__init__()
        self.refs: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        for attr_name, attr_val in attrs:
            if attr_name in {"href", "src"} and attr_val:
                self.refs.append(attr_val.strip())


def _is_non_empty_string(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def validate_data_contracts(root_dir: Path = ROOT_DIR) -> list[str]:
    """Validate canonical JSON schemas and non-empty string requirements."""
    errors: list[str] = []

    exp_path = root_dir / "data" / "experience.json"
    try:
        exp = load_json(exp_path)
    except (FileNotFoundError, ValueError) as exc:
        errors.append(str(exc))
        exp = None

    if isinstance(exp, dict):
        for key in REQUIRED_EXPERIENCE_KEYS:
            if key not in exp:
                errors.append(f"experience.json missing required key: '{key}'")
            elif isinstance(exp[key], str) and not exp[key].strip():
                errors.append(f"experience.json has empty string for key: '{key}'")
            elif isinstance(exp[key], list) and len(exp[key]) == 0:
                errors.append(f"experience.json has empty list for key: '{key}'")

        for idx, role in enumerate(exp.get("roles", [])):
            for field in ("title", "company", "period"):
                if not _is_non_empty_string(role.get(field)):
                    errors.append(f"experience.json roles[{idx}] missing/empty '{field}'")
            highlights = role.get("highlights")
            if not isinstance(highlights, list) or not highlights:
                errors.append(f"experience.json roles[{idx}] has empty 'highlights'")
            else:
                for b_idx, bullet in enumerate(highlights):
                    if not _is_non_empty_string(bullet):
                        errors.append(
                            f"experience.json roles[{idx}].highlights[{b_idx}] is empty"
                        )

        for idx, group in enumerate(exp.get("core_stack", [])):
            if not _is_non_empty_string(group.get("category")):
                errors.append(f"experience.json core_stack[{idx}] missing/empty 'category'")
            items = group.get("items")
            if not isinstance(items, list) or not items or not all(_is_non_empty_string(i) for i in items):
                errors.append(f"experience.json core_stack[{idx}].items invalid or contains empty string")

        for idx, edu in enumerate(exp.get("education", [])):
            for field in ("degree", "institution", "period"):
                if not _is_non_empty_string(edu.get(field)):
                    errors.append(f"experience.json education[{idx}] missing/empty '{field}'")

    proj_path = root_dir / "data" / "projects.json"
    try:
        proj_doc = load_json(proj_path)
    except (FileNotFoundError, ValueError) as exc:
        errors.append(str(exc))
        proj_doc = None

    if isinstance(proj_doc, dict):
        projects = proj_doc.get("projects")
        if not isinstance(projects, list) or not projects:
            errors.append("projects.json must contain a non-empty 'projects' list")
        else:
            seen_slugs: set[str] = set()
            for idx, project in enumerate(projects):
                for key in REQUIRED_PROJECT_KEYS:
                    if key not in project:
                        errors.append(f"projects.json projects[{idx}] missing key: '{key}'")
                    elif key == "stack":
                        stack = project[key]
                        if (
                            not isinstance(stack, list)
                            or not stack
                            or not all(_is_non_empty_string(s) for s in stack)
                        ):
                            errors.append(
                                f"projects.json projects[{idx}].stack must be a non-empty list of strings"
                            )
                    elif not _is_non_empty_string(project[key]):
                        errors.append(
                            f"projects.json projects[{idx}].{key} must be a non-empty string"
                        )
                slug = project.get("slug")
                if isinstance(slug, str) and slug:
                    if slug in seen_slugs:
                        errors.append(f"projects.json duplicate slug: '{slug}'")
                    seen_slugs.add(slug)

    return errors


def validate_resume_pdf(root_dir: Path = ROOT_DIR) -> list[str]:
    """Ensure the resume PDF exists and is non-empty."""
    pdf_path = root_dir / "assets" / "resume" / "resume_.pdf"
    if not pdf_path.is_file():
        return [f"Missing resume PDF: {pdf_path}"]
    if pdf_path.stat().st_size == 0:
        return [f"Resume PDF is 0 bytes: {pdf_path}"]
    return []


def validate_blog_and_search(
    root_dir: Path = ROOT_DIR, dist_dir: Path = DIST_DIR
) -> list[str]:
    """Validate Markdown frontmatter and confirm every article appears in dist/blog/search.json."""
    errors: list[str] = []
    articles_dir = root_dir / "blog" / "articles"
    search_json_path = dist_dir / "blog" / "search.json"

    md_files = sorted(articles_dir.glob("*.md"))
    if not md_files:
        errors.append(f"No markdown articles found in {articles_dir}")
        return errors

    if not search_json_path.is_file():
        errors.append(f"Missing generated search index: {search_json_path}")
        return errors

    search_entries = load_json(search_json_path)
    search_urls = {entry.get("url") for entry in search_entries if isinstance(entry, dict)}

    for md_file in md_files:
        parsed = parse_markdown_metadata(md_file.read_text(encoding="utf-8"))
        for field in ("title", "date", "category", "has_separator"):
            if not parsed[field]:
                errors.append(
                    f"Article {md_file.name} missing required metadata field: '{field}'"
                )
        expected_url = f"{md_file.stem}.html"
        if expected_url not in search_urls:
            errors.append(
                f"Article {md_file.name} missing from dist/blog/search.json (expected url '{expected_url}')"
            )

    return errors


def validate_internal_links(dist_dir: Path = DIST_DIR) -> list[str]:
    """Verify every internal href/src across all generated HTML files exists in dist/."""
    errors: list[str] = []
    html_files = sorted(dist_dir.rglob("*.html"))
    if not html_files:
        return [f"No HTML files found in {dist_dir}"]

    dist_resolved = dist_dir.resolve()
    for html_file in html_files:
        parser = _LinkExtractor()
        parser.feed(html_file.read_text(encoding="utf-8"))
        rel_dir = html_file.parent.relative_to(dist_dir).as_posix()

        for ref in parser.refs:
            if not ref or ref.startswith(("#", "http://", "https://", "mailto:", "tel:", "data:", "javascript:")):
                continue
            parsed = urlparse(ref)
            clean_path = unquote(parsed.path)
            if not clean_path:
                continue

            if clean_path.startswith("/"):
                target_rel = clean_path.lstrip("/")
            else:
                target_rel = posixpath.normpath(posixpath.join(rel_dir, clean_path))

            target_path = (dist_dir / target_rel).resolve()
            if not target_path.is_relative_to(dist_resolved) or not target_path.exists():
                errors.append(
                    f"Broken internal link in {html_file.relative_to(dist_dir)}: '{ref}' -> '{target_rel}'"
                )

    return errors


def validate_site(root_dir: Path = ROOT_DIR, dist_dir: Path = DIST_DIR) -> list[str]:
    """Run all build and content contract checks and return a list of errors."""
    errors: list[str] = []
    errors.extend(validate_data_contracts(root_dir))
    errors.extend(validate_resume_pdf(root_dir))
    errors.extend(validate_blog_and_search(root_dir, dist_dir))
    errors.extend(validate_internal_links(dist_dir))
    return errors


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Build and validate the static Data & Backend Engineering portfolio."
    )
    parser.add_argument(
        "--validate",
        action="store_true",
        help="Run contract checks against data files, blog metadata, resume PDF, and dist/ links.",
    )
    parser.add_argument(
        "--dist",
        type=Path,
        default=DIST_DIR,
        help="Output directory (default: dist/).",
    )
    args = parser.parse_args()

    if not args.validate:
        build_site(args.dist)
        return 0

    if not args.dist.exists():
        print(f"ERROR: Output directory does not exist: {args.dist}. Run build first.")
        return 1

    errors = validate_site(ROOT_DIR, args.dist)
    if errors:
        print("VALIDATION FAILED:")
        for err in errors:
            print(f"  ✗ {err}")
        return 1

    print("✓ All validation gates passed (JSON contracts, resume PDF, blog/search.json, internal links).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
