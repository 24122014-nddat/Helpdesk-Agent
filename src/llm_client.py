"""Wrapper kết nối FIT-AI LLM API (tương thích OpenAI SDK), tự đọc .env."""

import json
import os
import re
import time
from pathlib import Path
from typing import Any, Optional

from openai import (
    APIConnectionError,
    APITimeoutError,
    InternalServerError,
    OpenAI,
    RateLimitError,
)

DEFAULT_BASE_URL = "https://api-fit.hcmus.edu.vn/v1"
DEFAULT_MODEL = "Qwen-27B"
DEFAULT_TIMEOUT_SECONDS = 45.0
_TRANSIENT_ERRORS = (
    APIConnectionError,
    APITimeoutError,
    RateLimitError,
    InternalServerError,
)
_SK_TOKEN_RE = re.compile(r"sk-[A-Za-z0-9_\-]{8,}")


def _load_env(path: Optional[Path] = None) -> None:
    """Đọc biến môi trường từ .env ở thư mục gốc dự án."""
    env_path = path or (Path(__file__).resolve().parents[1] / ".env")
    if not env_path.exists():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


_load_env()


def get_model_name() -> str:
    """Trả về tên model đang cấu hình trong .env hoặc mặc định Qwen-27B."""
    return os.environ.get("FITAI_MODEL", DEFAULT_MODEL)


def get_client(timeout: float = DEFAULT_TIMEOUT_SECONDS) -> OpenAI:
    """Khởi tạo OpenAI client từ FITAI_API_KEY trong biến môi trường."""
    api_key = os.environ.get("FITAI_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError(
            "Thiếu FITAI_API_KEY. Hãy copy .env.example thành .env và điền key."
        )
    base_url = os.environ.get("FITAI_BASE_URL", DEFAULT_BASE_URL).strip() or DEFAULT_BASE_URL
    return OpenAI(base_url=base_url, api_key=api_key, timeout=timeout)


def estimate_tokens(text: str) -> int:
    """Ước lượng thô số token (khoảng 4 ký tự / token)."""
    if not text:
        return 0
    return max(1, len(text) // 4)


def redact_secrets(data: Any) -> Any:
    """Ẩn API key / chuỗi nhạy cảm trước khi ghi vào log hoặc trace JSONL."""
    active_key = os.environ.get("FITAI_API_KEY", "").strip()
    if isinstance(data, str):
        masked = _SK_TOKEN_RE.sub("***REDACTED***", data)
        if active_key and len(active_key) >= 6:
            masked = masked.replace(active_key, "***REDACTED***")
        return masked
    if isinstance(data, dict):
        return {k: redact_secrets(v) for k, v in data.items()}
    if isinstance(data, list):
        return [redact_secrets(item) for item in data]
    if isinstance(data, tuple):
        return tuple(redact_secrets(item) for item in data)
    return data


def tool_schema(
    name: str,
    description: str,
    properties: dict[str, Any],
    required: Optional[list[str]] = None,
) -> dict[str, Any]:
    """Tạo định nghĩa tool theo chuẩn OpenAI function calling."""
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": description,
            "parameters": {
                "type": "object",
                "properties": properties,
                "required": required if required is not None else list(properties),
            },
        },
    }


def _parse_tool_arguments(raw_args: Optional[str]) -> dict[str, Any]:
    """Parse JSON arguments từ tool call, không làm sập agent khi model trả JSON lỗi."""
    text = raw_args or "{}"
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError as exc:
        return {"_raw": text, "_parse_error": str(exc)}
    if not isinstance(parsed, dict):
        return {"_raw": text, "_parse_error": "tool arguments must be a JSON object"}
    return parsed


def chat(
    messages: list[dict[str, Any]],
    tools: Optional[list[dict[str, Any]]] = None,
    json_schema: Optional[dict[str, Any]] = None,
    schema_name: str = "response",
    temperature: float = 0,
    timeout: float = DEFAULT_TIMEOUT_SECONDS,
    max_api_retries: int = 2,
) -> dict[str, Any]:
    """Gửi messages tới LLM (có retry lỗi mạng tạm thời) và chuẩn hóa {content, tool_calls}."""
    kwargs: dict[str, Any] = {
        "model": get_model_name(),
        "messages": messages,
        "temperature": temperature,
    }
    if tools:
        kwargs["tools"] = tools
    if json_schema:
        kwargs["response_format"] = {
            "type": "json_schema",
            "json_schema": {"name": schema_name, "schema": json_schema},
        }

    client = get_client(timeout=timeout)
    last_exc: Optional[Exception] = None
    msg = None
    for attempt in range(max_api_retries + 1):
        try:
            msg = client.chat.completions.create(**kwargs).choices[0].message
            break
        except _TRANSIENT_ERRORS as exc:
            last_exc = exc
            if attempt >= max_api_retries:
                raise
            time.sleep(0.5 * (attempt + 1))

    if msg is None:
        raise RuntimeError(f"Gọi LLM thất bại: {last_exc}")

    calls = [
        {
            "id": c.id,
            "name": c.function.name,
            "args": _parse_tool_arguments(c.function.arguments),
        }
        for c in (msg.tool_calls or [])
    ]
    return {"content": msg.content, "tool_calls": calls}


def assistant_msg(reply: dict[str, Any]) -> dict[str, Any]:
    """Chuyển phản hồi model thành dict message để nối vào lịch sử hội thoại."""
    message: dict[str, Any] = {"role": "assistant", "content": reply["content"]}
    if reply["tool_calls"]:
        message["tool_calls"] = [
            {
                "id": c["id"],
                "type": "function",
                "function": {
                    "name": c["name"],
                    "arguments": json.dumps(c["args"], ensure_ascii=False),
                },
            }
            for c in reply["tool_calls"]
        ]
    return message


def tool_msg(call_id: str, result: Any) -> dict[str, Any]:
    """Đóng gói kết quả thực thi tool thành message gửi lại model."""
    return {
        "role": "tool",
        "tool_call_id": call_id,
        "content": json.dumps(result, ensure_ascii=False),
    }
