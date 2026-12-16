"""No real company, vendor or customer names may appear in the project's own files (demo must stay generic)."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# The forbidden names are assembled from reversed fragments so that this file does not itself contain them.
_FRAGMENTS = ("lagel", "lareneg", "buhyenom")  # reversed
_legal, _general, _vendor = (f[::-1] for f in _FRAGMENTS)
FORBIDDEN = re.compile(rf"{_legal}\s*(&|and)\s*{_general}|\bL{'&'}G\b|{_vendor}", re.IGNORECASE)
SKIP_DIRS = {".git", ".venv", ".weaviate_data", ".run", "__pycache__", ".pytest_cache", ".ruff_cache", "node_modules"}
SUFFIXES = {".py", ".md", ".toml", ".sh", ".txt", ".yaml", ".yml", ".json", ".example"}


def test_no_forbidden_names_in_project_files():
    offenders = []
    for path in ROOT.rglob("*"):
        if not path.is_file() or any(part in SKIP_DIRS for part in path.parts) or path.name == "test_neutrality.py":
            continue
        if path.suffix in SUFFIXES or path.name.startswith(".env"):
            if path.name == ".env":
                continue
            text = path.read_text(errors="ignore")
            if FORBIDDEN.search(text):
                offenders.append(str(path.relative_to(ROOT)))
    assert offenders == []
