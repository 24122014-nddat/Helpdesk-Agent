"""[TV3] F5-skill: Nạp nội dung SKILL.md (tham khảo s3_01_skill_loader.py)."""

from src.contracts import SKILLS_DIR


def load_return_skill() -> str:
    """Đọc nội dung hướng dẫn quy trình đổi trả từ skills/return-exchange/SKILL.md."""
    skill_path = SKILLS_DIR / "return-exchange" / "SKILL.md"
    return skill_path.read_text(encoding="utf-8") if skill_path.exists() else ""
