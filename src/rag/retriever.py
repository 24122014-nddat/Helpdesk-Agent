"""[TV3] F6: Chunking & Retrieval tài liệu chính sách từ docs/ kèm mã [doc#n]."""

from __future__ import annotations

import math
import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from src.contracts import DOCS_DIR, RetrievalChunk

_TOKEN_RE = re.compile(r"[0-9a-zA-ZÀ-ỹđĐ]+", re.UNICODE)

# Danh sách từ dừng tiếng Việt phổ biến (dạng không dấu) để giảm nhiễu khi tính BM25
_VI_STOPWORDS = {
    "a", "ai", "anh", "ba", "ban", "bao", "bi", "bo", "cac", "cai", "can",
    "chi", "cho", "chu", "chua", "co", "cua", "cung", "da", "dang", "de",
    "den", "di", "do", "duoc", "em", "gi", "hay", "ho", "hoac", "hoi",
    "khi", "khong", "la", "lai", "lam", "len", "ma", "minh", "mot", "muon",
    "nay", "neu", "nha", "nhe", "nhieu", "nhu", "nhung", "noi", "o", "oi",
    "phai", "qua", "ra", "rat", "roi", "sao", "se", "shop", "so", "studio",
    "tai", "the", "theo", "thi", "toi", "trong", "tu", "va", "vao", "ve",
    "vi", "viec", "viet", "voi", "vua", "xin", "soi",
}


def strip_accents(text: str) -> str:
    """Chuyển tiếng Việt có dấu sang không dấu chữ thường (hỗ trợ đ/Đ -> d)."""
    normalized = text.replace("đ", "d").replace("Đ", "d")
    decomposed = unicodedata.normalize("NFD", normalized)
    stripped = "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")
    return stripped.lower()


def tokenize(text: str, *, remove_stopwords: bool = True) -> list[str]:
    """Tách từ không dấu và lọc từ dừng cơ bản."""
    folded = strip_accents(text)
    raw_tokens = _TOKEN_RE.findall(folded)
    if not remove_stopwords:
        return raw_tokens
    filtered = [tok for tok in raw_tokens if tok not in _VI_STOPWORDS and len(tok) >= 2]
    return filtered or raw_tokens


def make_bigrams(tokens: list[str]) -> list[str]:
    """Tạo cụm 2 từ liên tiếp (bigram) để phân biệt cụm ngữ nghĩa như 'doi_size' vs 'bang_size'."""
    if len(tokens) < 2:
        return []
    return [f"{tokens[i]}_{tokens[i + 1]}" for i in range(len(tokens) - 1)]


# Mở rộng từ đồng nghĩa phổ biến trong CSKH thời trang Việt Nam (dạng không dấu)
_QUERY_SYNONYMS: dict[str, tuple[str, ...]] = {
    "freeship": ("mien_phi", "van_chuyen", "giao_hang"),
    "ship": ("giao_hang", "van_chuyen", "phi"),
    "shipper": ("giao_hang", "dong_kiem"),
    "vat": ("hoa_don", "dien_tu"),
    "voucher": ("ma_giam", "giam_gia"),
    "sale": ("giam_gia", "thanh_ly"),
    "cod": ("thanh_toan", "nhan_hang"),
}


def _expand_query_terms(tokens: list[str]) -> tuple[list[str], list[str]]:
    """Mở rộng nhẹ các từ khóa viết tắt/tiếng Anh sang cụm từ chính sách tiếng Việt."""
    extra_unigrams: list[str] = []
    extra_bigrams: list[str] = []
    for tok in tokens:
        for syn in _QUERY_SYNONYMS.get(tok, ()):
            if "_" in syn:
                extra_bigrams.append(syn)
                extra_unigrams.extend(syn.split("_"))
            else:
                extra_unigrams.append(syn)
    return extra_unigrams, extra_bigrams


@dataclass(frozen=True)
class _IndexedChunk:
    doc_id: str
    source_file: str
    heading: str
    content: str
    body_tokens: tuple[str, ...]
    heading_tokens: tuple[str, ...]
    bigrams: tuple[str, ...]


class _PolicyIndex:
    """Chỉ mục BM25 thuần Python kết hợp unigram, bigram và trọng số tiêu đề."""

    def __init__(self, chunks: list[_IndexedChunk]) -> None:
        self.chunks = chunks
        self.n_docs = len(chunks)
        self.avg_body_len = (
            sum(len(c.body_tokens) for c in chunks) / self.n_docs if self.n_docs else 1.0
        )
        self.avg_bigram_len = (
            sum(len(c.bigrams) for c in chunks) / self.n_docs if self.n_docs else 1.0
        )
        self.df_unigram: dict[str, int] = {}
        self.df_bigram: dict[str, int] = {}
        self.tf_body: list[dict[str, int]] = []
        self.tf_heading: list[dict[str, int]] = []
        self.tf_bigram: list[dict[str, int]] = []

        for chunk in chunks:
            body_counts: dict[str, int] = {}
            for tok in chunk.body_tokens:
                body_counts[tok] = body_counts.get(tok, 0) + 1
            for tok in body_counts:
                self.df_unigram[tok] = self.df_unigram.get(tok, 0) + 1
            self.tf_body.append(body_counts)

            heading_counts: dict[str, int] = {}
            for tok in chunk.heading_tokens:
                heading_counts[tok] = heading_counts.get(tok, 0) + 1
            self.tf_heading.append(heading_counts)

            bigram_counts: dict[str, int] = {}
            for bg in chunk.bigrams:
                bigram_counts[bg] = bigram_counts.get(bg, 0) + 1
            for bg in bigram_counts:
                self.df_bigram[bg] = self.df_bigram.get(bg, 0) + 1
            self.tf_bigram.append(bigram_counts)

    def _idf(self, df: int) -> float:
        return math.log((self.n_docs - df + 0.5) / (df + 0.5) + 1.0)

    def search(self, query: str, top_k: int = 3) -> list[RetrievalChunk]:
        if not query or not query.strip() or self.n_docs == 0 or top_k <= 0:
            return []

        q_tokens = tokenize(query, remove_stopwords=True)
        q_raw_tokens = tokenize(query, remove_stopwords=False)
        extra_unigrams, extra_bigrams = _expand_query_terms(q_tokens)
        q_bigrams = make_bigrams(q_raw_tokens) + make_bigrams(q_tokens) + extra_bigrams
        q_unique_tokens = list(dict.fromkeys(q_tokens + extra_unigrams))
        q_unique_bigrams = list(dict.fromkeys(q_bigrams))

        k1 = 1.5
        b = 0.75
        scored: list[tuple[float, int]] = []

        for idx, chunk in enumerate(self.chunks):
            score = 0.0
            body_len = len(chunk.body_tokens) or 1
            tf_b = self.tf_body[idx]
            tf_h = self.tf_heading[idx]
            tf_bg = self.tf_bigram[idx]

            # 1) BM25 unigram trên nội dung chunk
            for tok in q_unique_tokens:
                freq = tf_b.get(tok, 0)
                if freq > 0:
                    idf = self._idf(self.df_unigram.get(tok, 0))
                    denom = freq + k1 * (1.0 - b + b * body_len / self.avg_body_len)
                    score += idf * (freq * (k1 + 1.0) / denom)
                # 2) Thưởng thêm nếu khớp trực tiếp trên tiêu đề tài liệu / mục
                if tok in tf_h:
                    idf = self._idf(self.df_unigram.get(tok, 0))
                    score += 0.85 * idf

            # 3) BM25 bigram tăng độ chính xác cho cụm từ tiếng Việt
            bg_len = len(chunk.bigrams) or 1
            for bg in q_unique_bigrams:
                freq = tf_bg.get(bg, 0)
                if freq > 0:
                    idf = self._idf(self.df_bigram.get(bg, 0))
                    denom = freq + k1 * (1.0 - b + b * bg_len / self.avg_bigram_len)
                    score += 1.35 * idf * (freq * (k1 + 1.0) / denom)

            if score > 0.0:
                scored.append((score, idx))

        scored.sort(key=lambda item: (-item[0], item[1]))
        results: list[RetrievalChunk] = []
        for raw_score, idx in scored[:top_k]:
            chunk = self.chunks[idx]
            results.append(
                {
                    "doc_id": chunk.doc_id,
                    "source_file": chunk.source_file,
                    "content": chunk.content,
                    "score": round(raw_score, 4),
                }
            )
        return results


def _split_markdown_into_sections(text: str, source_file: str) -> list[tuple[str, str]]:
    """Cắt tài liệu Markdown theo từng mục ## (kèm giữ tiêu đề tài liệu # ở đầu mỗi chunk)."""
    lines = text.strip().splitlines()
    if not lines:
        return []

    doc_title = ""
    sections: list[tuple[str, list[str]]] = []
    current_heading = ""
    current_body: list[str] = []

    for line in lines:
        stripped = line.strip()
        if stripped.startswith("# ") and not doc_title:
            doc_title = stripped.lstrip("# ").strip()
            continue
        if stripped.startswith("## "):
            if current_heading or current_body:
                sections.append((current_heading, current_body))
            current_heading = stripped.lstrip("# ").strip()
            current_body = []
        else:
            current_body.append(line)

    if current_heading or current_body:
        sections.append((current_heading, current_body))

    chunks: list[tuple[str, str]] = []
    for heading, body_lines in sections:
        body_text = "\n".join(body_lines).strip()
        if not body_text and not heading:
            continue
        full_heading = f"{doc_title} - {heading}".strip(" -") if doc_title else heading
        header_block = f"[{full_heading}]" if full_heading else f"[{source_file}]"
        content = f"{header_block}\n{body_text}".strip()
        chunks.append((full_heading, content))

    if not chunks:
        chunks.append((doc_title or source_file, text.strip()))
    return chunks


_INDEX_CACHE: dict[tuple[str, tuple[tuple[str, float], ...]], _PolicyIndex] = {}


def _get_index(docs_dir: Optional[Path] = None) -> _PolicyIndex:
    """Xây dựng (hoặc lấy từ cache) chỉ mục tài liệu chính sách trong docs/."""
    target_dir = Path(docs_dir) if docs_dir is not None else DOCS_DIR
    if not target_dir.is_dir():
        return _PolicyIndex([])

    md_files = sorted(
        p for p in target_dir.glob("*.md")
        if p.is_file() and p.name.lower() != "readme.md"
    )
    signature = tuple((p.name, p.stat().st_mtime) for p in md_files)
    cache_key = (str(target_dir.resolve()), signature)
    if cache_key in _INDEX_CACHE:
        return _INDEX_CACHE[cache_key]

    indexed_chunks: list[_IndexedChunk] = []
    counter = 1
    for path in md_files:
        raw_text = path.read_text(encoding="utf-8")
        for heading, content in _split_markdown_into_sections(raw_text, path.name):
            body_tokens = tuple(tokenize(content, remove_stopwords=True))
            raw_tokens = tokenize(content, remove_stopwords=False)
            heading_tokens = tuple(tokenize(heading, remove_stopwords=True))
            bigrams = tuple(make_bigrams(raw_tokens) + make_bigrams(list(body_tokens)))
            indexed_chunks.append(
                _IndexedChunk(
                    doc_id=f"doc#{counter}",
                    source_file=path.name,
                    heading=heading,
                    content=content,
                    body_tokens=body_tokens,
                    heading_tokens=heading_tokens,
                    bigrams=bigrams,
                )
            )
            counter += 1

    index = _PolicyIndex(indexed_chunks)
    _INDEX_CACHE[cache_key] = index
    return index


def load_policy_chunks(docs_dir: Optional[Path] = None) -> list[RetrievalChunk]:
    """Trả về toàn bộ các chunk chính sách đã đánh mã doc#1..doc#n."""
    index = _get_index(docs_dir)
    return [
        {
            "doc_id": c.doc_id,
            "source_file": c.source_file,
            "content": c.content,
            "score": 1.0,
        }
        for c in index.chunks
    ]


def get_chunk_by_id(doc_id: str, docs_dir: Optional[Path] = None) -> Optional[RetrievalChunk]:
    """Tra cứu trực tiếp một chunk theo mã doc#n."""
    clean_id = doc_id.strip().strip("[]")
    for chunk in load_policy_chunks(docs_dir):
        if chunk["doc_id"] == clean_id:
            return chunk
    return None


def search_policy(
    query: str,
    top_k: int = 3,
    *,
    docs_dir: Optional[Path] = None,
) -> list[RetrievalChunk]:
    """Truy xuất top_k đoạn chính sách liên quan từ docs/ kèm doc_id dạng doc#n."""
    index = _get_index(docs_dir)
    return index.search(query, top_k=top_k)
