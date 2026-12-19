"""[TV2] Hiểu cách khách gọi tên hàng: tách size, màu, nhóm hàng rồi tìm sản phẩm khớp nhất.

So từ có xét dấu: gõ không dấu thì khớp mọi dấu ("quan jean"), còn đã gõ dấu thì phải đúng dấu.
Nhờ vậy "mưa" không bị hiểu là "mua", "quần đùi" không lẫn với "quần đũi". Chỉ khi không tìm thấy gì
mới bỏ qua dấu, để vẫn hiểu được chữ đặt sai dấu như "áo khóac".
"""

import re
import unicodedata
from dataclasses import dataclass, field
from typing import Any, Callable, Iterable, Optional

from src.tools._contract import fold

# Từ đứng đầu tên gọi cho biết nhóm hàng. Khách hỏi "mũ" thì không trả về "áo nỉ có mũ".
_KINDS = ("áo", "quần", "váy", "đầm", "mũ", "nón", "túi", "phụ")
_STOPWORDS = ("shop", "còn", "hàng", "không", "sản", "phẩm", "cái", "chiếc", "loại", "kiểu", "mẫu", "size", "màu",
              "cho", "xem", "mua", "bán", "giá", "có", "nào", "nam", "nữ", "mới", "đẹp", "sợi", "việt")
_COLORS = ("trắng", "ngà", "đen", "xanh", "navy", "nhạt", "đậm", "be", "nâu", "xám", "hồng",
           "đỏ", "vàng", "tím", "cam", "kem")     # dòng dưới shop không bán, nhận ra để báo đúng là không có màu đó
_SHADES = {"nga", "navy", "nhat", "dam"}     # bổ nghĩa cho màu đứng trước, vd "xanh đậm"
# Cụm nhiều từ phải đi liền nhau: "quần dài" không được khớp với "tay dài".
_PHRASES = ((r"\b(?:s[ơo] mi|s[ơo]mi)\b", "sơmi"),
            (r"\b(?:tay d[àa]i|d[àa]i tay)\b", "taydài"))
_SIZE = re.compile(r"\bsize\s*(freesize|free|\d{1,2}|x*[sml])\b|\b(freesize|x+l|[sml])\b")


def _words(text: str) -> list[str]:
    text = unicodedata.normalize("NFC", text).lower()
    for pattern, joined in _PHRASES:
        text = re.sub(pattern, joined, text)
    return re.findall(r"[^\W_]+", text)


def _same(typed: str, known: str) -> bool:
    return typed in (known, fold(known), known + "s")       # "jeans", "shorts"


def _pick(typed: str, known: tuple[str, ...]) -> Optional[str]:
    return next((k for k in known if _same(typed, k)), None)


def normalize_size(value: str) -> str:
    """'size m' -> 'M', 'free size' -> 'FREESIZE'."""
    value = re.sub(r"^SIZE|\s", "", value.upper())
    return "FREESIZE" if value in {"FREE", "F", ""} else value


@dataclass
class ProductName:
    """Một tên gọi (khách gõ hoặc trong danh mục) sau khi tách phần."""

    kind: Optional[str] = None
    words: list[str] = field(default_factory=list)      # phần riêng của mẫu, vd ["jean", "ống", "suông"]
    colors: list[str] = field(default_factory=list)
    sizes: list[str] = field(default_factory=list)


def parse_name(text: str, *, with_options: bool = False) -> ProductName:
    """Tách tên gọi; `with_options` thì nhận cả size và màu lẫn trong câu khách hỏi."""
    name = ProductName()
    if with_options:
        text = unicodedata.normalize("NFC", text).lower()
        name.sizes = [normalize_size(a or b) for a, b in _SIZE.findall(text)]
        text = _SIZE.sub(" ", text)
    for word in _words(text):
        if name.kind is None and _pick(word, _KINDS):
            name.kind = _pick(word, _KINDS)
        elif with_options and _pick(word, _COLORS):
            name.colors.append(_pick(word, _COLORS))
        elif not _pick(word, _STOPWORDS):
            name.words.append(word)
    return name


def match_products(query: str, products: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Các sản phẩm khớp tốt nhất; rỗng nếu không có sản phẩm nào đúng ý."""
    by_sku = [p for p in products if fold(p["sku"]) == fold(query)]
    if by_sku:
        return by_sku
    wanted = parse_name(query, with_options=True)
    if not wanted.kind and not wanted.words:
        return []
    return _best(wanted, products, _same) or _best(wanted, products, lambda a, b: fold(a) == fold(b))


def _best(wanted: ProductName, products: list[dict[str, Any]],
          same: Callable[[str, str], bool]) -> list[dict[str, Any]]:
    def hits(known: Iterable[str]) -> int:
        return sum(any(same(w, k) for k in known) for w in wanted.words)

    scored = []
    for p in products:
        names = [parse_name(n) for n in (p["name"], *p["aliases"], p["category"])]
        kinds = [n.kind for n in names if n.kind]
        if wanted.kind and wanted.kind not in kinds:
            continue
        scores = [hits(n.words + kinds) for n in names]     # kinds: "váy đầm" gọi hai nhóm cùng lúc
        if wanted.words and not max(scores):
            continue
        exact = any(s == len(wanted.words) == len(n.words) for s, n in zip(scores, names))
        # Đúng nguyên một tên gọi > khớp nhiều từ hơn > khớp ở tên chính thay vì tên gọi khác.
        scored.append(((bool(wanted.words) and exact, max(scores), scores[0]), p))
    best = max((s for s, _ in scored), default=None)
    return [p for s, p in scored if s == best]


def color_matches(wanted: str, color: str) -> bool:
    """'xanh', 'màu xanh navy' và 'đen hoặc xanh' đều khớp với 'Xanh navy'."""
    bases = {fold(c) for c in _COLORS} - _SHADES
    options: list[set[str]] = [set()]
    for word in re.findall(r"\w+", fold(wanted)):
        if word in bases and options[-1]:
            options.append(set())       # gặp màu gốc thứ hai: khách đưa ra lựa chọn khác
        if word not in {"mau", "va", "hoac", "hay"}:
            options[-1].add(word)
    have = set(fold(color).split())
    return any(option <= have for option in options)
