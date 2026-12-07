"""Build Foundry IQ index documents from the synthetic knowledge corpus.

--scope engineering-all  keeps only documents every repo writer may read
                         (the recommended pattern when a cloud agent calls the
                         knowledge base with a shared repository secret).
--scope all              uploads everything, including restricted docs, to
                         show what an untrimmed service credential exposes.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from control_tower.knowledge import load_corpus  # noqa: E402


def build(scope: str) -> list[dict]:
    docs = []
    for doc in load_corpus():
        if scope != "all" and scope not in doc.allowed_groups:
            continue
        docs.append({
            "@search.action": "mergeOrUpload",
            "id": doc.doc_id.replace(".", "-"),
            "doc_id": doc.doc_id,
            "title": doc.title,
            "content": doc.body,
            "source": doc.source,
            "path": doc.path,
            "allowed_groups": doc.allowed_groups,
            "updated": doc.updated,
        })
    return docs


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--scope", default="engineering-all")
    args = parser.parse_args()
    print(json.dumps({"value": build(args.scope)}, indent=1))
