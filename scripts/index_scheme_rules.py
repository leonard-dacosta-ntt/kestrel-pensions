"""Load the scheme-rules PDF into the vector database.

  poetry run python scripts/index_scheme_rules.py            index it if the collection is empty
  poetry run python scripts/index_scheme_rules.py --force    rebuild it (use after editing the rules)
  poetry run python scripts/index_scheme_rules.py --show     print what is stored, chunk by chunk

Edit the rules in scripts/make_scheme_pdf.py (the text) and src/ai_chat_2026_12/pension/rules.py (the numbers the code
enforces), then:  make_scheme_pdf.py  ->  index_scheme_rules.py --force
"""

from __future__ import annotations

import sys

from ai_chat_2026_12.pension.knowledge import COLLECTION, PDF_PATH, ensure_indexed, get_scheme_rag

rag = get_scheme_rag()
if "--force" in sys.argv:
    count = rag.index_pdf(PDF_PATH.read_bytes())  # embeds first, then replaces the collection
    print(f"rebuilt '{COLLECTION}' from {PDF_PATH.name}: {count} chunks")
else:
    print(f"'{COLLECTION}' holds {ensure_indexed(rag)} chunks")
if "--show" in sys.argv:
    for e in rag.sample(50):
        print(f"\n[page {e['page']}] ({len(e['vector'])} dims) {e['text'][:140]!r}")
