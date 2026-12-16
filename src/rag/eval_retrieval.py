"""[TV3] F6: Đánh giá Recall@3 cho hệ thống RAG trên eval/golden_set.json (8 câu)."""


def evaluate_recall_at_k(k: int = 3) -> float:
    """Tính chỉ số Recall@k trên tập golden_set.json."""
    raise NotImplementedError(
        "TV3: Cần đọc eval/golden_set.json (8 câu) và tính Recall@3."
    )


if __name__ == "__main__":
    print("Recall@3:", evaluate_recall_at_k(3))
