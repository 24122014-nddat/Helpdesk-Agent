"""[TV1] F1: Phân loại ý định khách hàng qua Pydantic + retry tối đa 2 lần."""

from src.schemas import IntentClassification


def classify_intent(user_message: str, max_retries: int = 2) -> IntentClassification:
    """Phân loại ý định, trích order_id và phone; sai schema thì retry tối đa 2 lần."""
    raise NotImplementedError(
        "TV1: Cần triển khai classify_intent với Structured Output & retry <= 2."
    )
