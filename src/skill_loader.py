"""[TV3] F5-skill: Nạp nội dung SKILL.md và gọi script kiểm chứng đổi trả (tham khảo s3_01_skill_loader.py)."""

from __future__ import annotations

import importlib.util
from pathlib import Path
from typing import Any, Optional

from src.contracts import SKILLS_DIR


def parse_skill_frontmatter(raw_text: str) -> tuple[dict[str, Any], str]:
    """Tách YAML frontmatter tối giản (--- ... ---) và phần thân Markdown của SKILL.md."""
    text = raw_text.lstrip("\ufeff")
    if not text.startswith("---"):
        return {}, text.strip()

    lines = text.splitlines()
    end_idx: Optional[int] = None
    for idx in range(1, len(lines)):
        if lines[idx].strip() == "---":
            end_idx = idx
            break

    if end_idx is None:
        return {}, text.strip()

    meta: dict[str, Any] = {}
    current_list_key: Optional[str] = None
    for line in lines[1:end_idx]:
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if stripped.startswith("- ") and current_list_key is not None:
            meta[current_list_key].append(stripped[2:].strip().strip('"').strip("'"))
            continue
        if ":" in stripped:
            key, val = stripped.split(":", 1)
            key = key.strip()
            val = val.strip().strip('"').strip("'")
            if val:
                meta[key] = val
                current_list_key = None
            else:
                meta[key] = []
                current_list_key = key

    body = "\n".join(lines[end_idx + 1 :]).strip()
    return meta, body


def load_skill(skill_name: str, *, include_frontmatter: bool = False, skills_dir: Optional[Path] = None) -> str:
    """Đọc nội dung SKILL.md theo tên thư mục skill."""
    base_dir = Path(skills_dir) if skills_dir is not None else SKILLS_DIR
    skill_path = base_dir / skill_name / "SKILL.md"
    if not skill_path.is_file():
        return ""
    raw = skill_path.read_text(encoding="utf-8")
    if include_frontmatter:
        return raw.strip()
    _, body = parse_skill_frontmatter(raw)
    return body


def list_available_skills(skills_dir: Optional[Path] = None) -> list[dict[str, Any]]:
    """Liệt kê metadata của tất cả các skill hợp lệ trong thư mục skills/."""
    base_dir = Path(skills_dir) if skills_dir is not None else SKILLS_DIR
    if not base_dir.is_dir():
        return []
    skills: list[dict[str, Any]] = []
    for skill_md in sorted(base_dir.glob("*/SKILL.md")):
        raw = skill_md.read_text(encoding="utf-8")
        meta, _ = parse_skill_frontmatter(raw)
        skills.append(
            {
                "name": meta.get("name", skill_md.parent.name),
                "description": meta.get("description", ""),
                "path": str(skill_md),
                "meta": meta,
            }
        )
    return skills


def load_return_skill() -> str:
    """Đọc nội dung hướng dẫn quy trình đổi trả từ skills/return-exchange/SKILL.md."""
    return load_skill("return-exchange", include_frontmatter=False)


def run_return_verification(
    order: dict[str, Any],
    days_limit: int = 7,
    *,
    action: str = "exchange",
    reason: str = "",
    has_tags: bool = True,
    is_washed_or_used: bool = False,
    reference_date: Optional[str] = None,
) -> dict[str, Any]:
    """Tải động và gọi verify_return_eligibility từ skills/return-exchange/scripts/verify_return.py."""
    script_path = SKILLS_DIR / "return-exchange" / "scripts" / "verify_return.py"
    spec = importlib.util.spec_from_file_location("verify_return_script", script_path)
    if spec is None or spec.loader is None:
        return {
            "eligible": False,
            "reason": f"Không thể nạp script kiểm chứng tại {script_path}.",
        }
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.verify_return_eligibility(
        order,
        days_limit=days_limit,
        action=action,
        reason=reason,
        has_tags=has_tags,
        is_washed_or_used=is_washed_or_used,
        reference_date=reference_date,
    )
