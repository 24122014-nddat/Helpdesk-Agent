"""[TV3] F6: Đánh giá Recall@3 cho hệ thống RAG trên eval/golden_set.json (8 câu)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Optional

from src.contracts import DOCS_DIR, EVAL_DIR
from src.rag.retriever import search_policy


def evaluate_retrieval_detailed(
    k: int = 3,
    *,
    golden_path: Optional[Path] = None,
    docs_dir: Optional[Path] = None,
) -> dict[str, Any]:
    """Đánh giá chi tiết Recall@k (theo doc_id và theo source_file) và MRR trên golden_set.json."""
    target_golden = Path(golden_path) if golden_path is not None else (EVAL_DIR / "golden_set.json")
    target_docs = Path(docs_dir) if docs_dir is not None else DOCS_DIR

    cases = json.loads(target_golden.read_text(encoding="utf-8"))
    if not cases:
        return {
            "k": k,
            "total": 0,
            "hits_doc_id": 0,
            "hits_source_file": 0,
            "recall_at_k": 0.0,
            "source_recall_at_k": 0.0,
            "mrr": 0.0,
            "details": [],
        }

    hits_doc_id = 0
    hits_source_file = 0
    rr_sum = 0.0
    details: list[dict[str, Any]] = []

    for case in cases:
        question = case["question"]
        expected_ids = set(case.get("expected_doc_ids", []))
        expected_files = set(case.get("expected_source_files", []))

        retrieved = search_policy(question, top_k=k, docs_dir=target_docs)
        got_ids = [chunk["doc_id"] for chunk in retrieved]
        got_files = [chunk["source_file"] for chunk in retrieved]

        hit_doc = bool(expected_ids.intersection(got_ids)) if expected_ids else False
        hit_file = bool(expected_files.intersection(got_files)) if expected_files else hit_doc

        if hit_doc:
            hits_doc_id += 1
        if hit_file:
            hits_source_file += 1

        # Tính Reciprocal Rank theo expected_doc_ids
        rr = 0.0
        for rank, doc_id in enumerate(got_ids, start=1):
            if doc_id in expected_ids:
                rr = 1.0 / rank
                break
        rr_sum += rr

        details.append(
            {
                "id": case.get("id", ""),
                "question": question,
                "expected_doc_ids": sorted(expected_ids),
                "retrieved_doc_ids": got_ids,
                "retrieved_source_files": got_files,
                "hit_doc_id": hit_doc,
                "hit_source_file": hit_file,
                "reciprocal_rank": round(rr, 4),
            }
        )

    total = len(cases)
    return {
        "k": k,
        "total": total,
        "hits_doc_id": hits_doc_id,
        "hits_source_file": hits_source_file,
        "recall_at_k": round(hits_doc_id / total, 4),
        "source_recall_at_k": round(hits_source_file / total, 4),
        "mrr": round(rr_sum / total, 4),
        "details": details,
    }


def evaluate_recall_at_k(
    k: int = 3,
    *,
    golden_path: Optional[Path] = None,
    docs_dir: Optional[Path] = None,
) -> float:
    """Tính chỉ số Recall@k trên tập golden_set.json."""
    report = evaluate_retrieval_detailed(k=k, golden_path=golden_path, docs_dir=docs_dir)
    return float(report["recall_at_k"])


if __name__ == "__main__":
    report = evaluate_retrieval_detailed(k=3)
    print(f"=== RAG Retrieval Evaluation (k={report['k']}, n={report['total']}) ===")
    for item in report["details"]:
        status = "HIT " if item["hit_doc_id"] else "MISS"
        print(
            f"[{status}] {item['id']}: expected={item['expected_doc_ids']} | "
            f"got={item['retrieved_doc_ids']} (RR={item['reciprocal_rank']})"
        )
    print(f"Recall@3 (doc_id):      {report['recall_at_k']:.4f} ({report['hits_doc_id']}/{report['total']})")
    print(f"Recall@3 (source_file): {report['source_recall_at_k']:.4f} ({report['hits_source_file']}/{report['total']})")
    print(f"MRR@3:                  {report['mrr']:.4f}")
