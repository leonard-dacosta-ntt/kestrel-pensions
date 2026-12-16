"""Documentation freshness. These tests fail when the docs drift away from the code, so they stay trustworthy:

* every document is listed in the docs index,
* every file path a document names really exists,
* the project-structure document names every source, script and test file.
"""

import re
from importlib.metadata import version
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
PACKAGE = ROOT / "src" / "ai_chat_2026_12"

# These two describe an alternative scenario that was planned but never built, so they name files that do not exist.
UNBUILT = {"hackathon-support-desk-plan.md", "hackathon-support-desk-requirements.md"}


def doc_files() -> list[Path]:
    return sorted(DOCS.glob("*.md")) + [ROOT / "README.md"]


def test_every_document_is_listed_in_the_docs_index():
    index = (DOCS / "README.md").read_text()
    missing = [p.name for p in sorted(DOCS.glob("*.md")) if p.name != "README.md" and p.name not in index]
    assert missing == [], f"add these to docs/README.md: {missing}"


def test_every_file_path_named_in_the_docs_exists():
    missing: dict[str, list[str]] = {}
    for doc in doc_files():
        if doc.name in UNBUILT:
            continue
        text = doc.read_text()
        named = set(re.findall(r"`((?:src/|scripts/|tests/|docs/)[\w/\.\-]*)`", text))
        named |= {
            f"src/ai_chat_2026_12/{p}"
            for p in re.findall(r"`((?:pension|services|rag|ui|chat)/[\w/\.\-]+\.(?:py|pdf))`", text)
        }
        for path in sorted(named):
            if "*" in path or "{" in path:
                continue
            if not (ROOT / path.rstrip("/")).exists():
                missing.setdefault(doc.name, []).append(path)
    assert missing == {}, f"paths named in docs that do not exist: {missing}"


def test_the_project_structure_document_names_every_source_script_and_test_file():
    structure = (DOCS / "project-structure.md").read_text()
    files = [
        p
        for folder in (PACKAGE, ROOT / "scripts", ROOT / "tests")
        for p in folder.rglob("*")
        if p.suffix in {".py", ".sh", ".pdf"}
    ]
    files += [ROOT / "app.py"]
    missing = sorted(
        p.name for p in files if p.name != "__init__.py" and "__pycache__" not in p.parts and p.name not in structure
    )
    assert missing == [], f"add these files to docs/project-structure.md: {missing}"


def test_the_versions_in_the_architecture_document_match_the_installed_packages():
    text = (DOCS / "architecture.md").read_text()
    block = text.split("<!-- versions -->")[1].split("<!-- /versions -->")[0]
    stated = dict(re.findall(r"\| `([\w\-]+)` \| ([\w\.]+) \|", block))
    assert stated, "the versions table is missing"
    wrong = {name: (said, version(name)) for name, said in stated.items() if version(name) != said}
    assert wrong == {}, f"update the table in docs/architecture.md (stated, installed): {wrong}"
