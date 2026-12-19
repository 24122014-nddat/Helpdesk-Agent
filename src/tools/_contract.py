"""[TV2] Khung Tool Contract dùng chung: validate đầu vào, chuẩn hoá lỗi, sinh schema cho model.

Mỗi tool khai báo một Pydantic model cho đầu vào. Model đó vừa dùng để validate lúc chạy,
vừa sinh JSON Schema gửi cho LLM, nên hai bên không thể lệch nhau.
"""

import functools
import inspect
import re
import unicodedata
from typing import Annotated, Any, Callable, Optional

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, ValidationError

from src.contracts import ToolResult


def fail(error: str, hint: str) -> ToolResult:
    return {"ok": False, "error": error, "hint": hint}


def fold(text: Any) -> str:
    """'Áo Sơ mi Đen' -> 'ao so mi den': bỏ dấu, chữ thường, gộp khoảng trắng."""
    text = str(text).replace("đ", "d").replace("Đ", "D")
    plain = "".join(c for c in unicodedata.normalize("NFD", text) if unicodedata.category(c) != "Mn")
    return " ".join(plain.lower().split())


def _blank_to_none(value: Any) -> Any:
    """LLM hay điền "" hoặc "null" cho tham số tuỳ chọn."""
    if isinstance(value, str):
        value = value.strip()
        return None if value.lower() in {"", "null", "none", "n/a"} else value
    return value


def clean_code(value: Any) -> Any:
    """'Khiếu nại', 'KHIEU-NAI' -> 'khieu_nai': LLM hay đổi cách viết của giá trị enum."""
    return re.sub(r"[\s\-]+", "_", fold(value)) if isinstance(value, str) else value


def _clean_order_id(value: Any) -> Any:
    value = _blank_to_none(value)
    return re.sub(r"[\s#\-]", "", value).upper() if isinstance(value, str) else value


def _clean_phone(value: Any) -> Any:
    value = _blank_to_none(value)
    if isinstance(value, str):
        return re.sub(r"^(\+84|84(?=\d{9}$))0?", "0", re.sub(r"[\s.()\-]", "", value))
    return value


OrderId = Annotated[str, BeforeValidator(_clean_order_id), Field(pattern=r"^SV[0-9]{4}$")]
OptionalOrderId = Annotated[Optional[OrderId], BeforeValidator(_blank_to_none)]
Phone = Annotated[str, BeforeValidator(_clean_phone), Field(pattern=r"^0[0-9]{9}$")]
OptionalPhone = Annotated[Optional[Phone], BeforeValidator(_blank_to_none)]
OptionalText = Annotated[Optional[str], BeforeValidator(_blank_to_none)]


class ToolInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


def _input_error(model: type[ToolInput], exc: ValidationError) -> ToolResult:
    missing, invalid, hints = [], [], []
    for err in exc.errors():
        name = str(err["loc"][0]) if err["loc"] else "tham số"
        if err["type"] == "missing" or err.get("input") in (None, ""):
            missing.append(name)
        else:
            shown = repr(err.get("input"))      # cắt ngắn, kẻo đầu vào dài bị lặp lại vào context
            invalid.append(f"{name}={shown if len(shown) <= 80 else shown[:80] + '...'}")
        field = model.model_fields.get(name)
        hints.append(f"{name}: {field.description}" if field and field.description else f"bỏ tham số {name}")
    parts = []
    if missing:
        parts.append("Thiếu trường bắt buộc: " + ", ".join(dict.fromkeys(missing)))
    if invalid:
        parts.append("Giá trị không hợp lệ: " + ", ".join(dict.fromkeys(invalid)))
    return fail("; ".join(parts) + ".", "Sửa rồi gọi lại. " + " | ".join(dict.fromkeys(hints)))


def tool_contract(model: type[ToolInput]) -> Callable[[Callable[..., ToolResult]], Callable[..., ToolResult]]:
    """Bọc một tool để mọi lỗi đầu vào và lỗi đọc/ghi đều về dạng {"ok", "error", "hint"}."""

    def decorate(fn: Callable[..., ToolResult]) -> Callable[..., ToolResult]:
        signature = inspect.signature(fn)

        @functools.wraps(fn)
        def wrapper(*args: Any, **kwargs: Any) -> ToolResult:
            allowed = ", ".join(signature.parameters)
            try:
                given = signature.bind_partial(*args, **kwargs).arguments
            except TypeError as exc:
                return fail(f"Sai tham số: {exc}.", f"Chỉ dùng các tham số: {allowed}.")
            try:
                params = model.model_validate(given)
            except ValidationError as exc:
                return _input_error(model, exc)
            try:
                return fn(**{name: getattr(params, name) for name in model.model_fields})
            except (OSError, ValueError, KeyError) as exc:
                return fail(f"Hệ thống dữ liệu đang lỗi ({type(exc).__name__}).",
                            "Đừng gọi lại. Báo khách hệ thống tạm gián đoạn và chuyển nhân viên CSKH.")

        wrapper.input_model = model
        return wrapper

    return decorate


def _simplify(schema: Any) -> Any:
    """Bỏ title và rút gọn anyOf[X, null] thành X để schema ngắn, dễ đọc với model."""
    if isinstance(schema, list):
        return [_simplify(item) for item in schema]
    if not isinstance(schema, dict):
        return schema
    out = {k: _simplify(v) for k, v in schema.items() if not (k == "title" and isinstance(v, str))}
    options = out.get("anyOf")
    if options and {"type": "null"} in options:
        rest = [o for o in options if o != {"type": "null"}]
        if len(rest) == 1:
            del out["anyOf"]
            out.pop("default", None)
            out = {**rest[0], **out}
    return out


def openai_schema(fn: Callable[..., ToolResult], description: str) -> dict[str, Any]:
    """Định nghĩa tool kiểu OpenAI, sinh từ chính model dùng để validate."""
    parameters = _simplify(fn.input_model.model_json_schema())
    parameters.pop("description", None)
    parameters.setdefault("required", [])
    return {"type": "function",
            "function": {"name": fn.__name__, "description": description, "parameters": parameters}}
