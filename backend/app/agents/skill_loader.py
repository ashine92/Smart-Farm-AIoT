"""
Skill Loader implementing Progressive Disclosure for Agent Skills.
Loads full instructions and references on-demand while enforcing token/size budgets
and path traversal protection.
"""

import logging
from pathlib import Path
import re
from typing import Dict, List, Optional

from app.agents.skill_registry import SkillMetadata, skill_registry

logger = logging.getLogger(__name__)

DEFAULT_MAX_BODY_CHARS = 10000
DEFAULT_MAX_REF_CHARS = 5000


class LoadedSkill:
    """A fully loaded skill instance ready for execution context injection."""

    def __init__(
        self,
        metadata: SkillMetadata,
        instructions: str,
        references: Optional[Dict[str, str]] = None,
    ):
        self.metadata = metadata
        self.instructions = instructions
        self.references = references or {}

    @property
    def name(self) -> str:
        return self.metadata.name

    @property
    def tools_required(self) -> List[str]:
        return self.metadata.tools_required

    def get_prompt_context(self, include_references: bool = False) -> str:
        """Render instructions into system/user prompt format."""
        header = f"=== CHUYÊN MÔN / KỸ NĂNG: {self.name} (v{self.metadata.version}) ==="
        body = self.instructions.strip()
        parts = [header, body]

        if include_references and self.references:
            parts.append("\n--- TÀI LIỆU THAM KHẢO KÈM THEO ---")
            for ref_name, ref_content in self.references.items():
                parts.append(f"[{ref_name}]:\n{ref_content.strip()}")

        return "\n\n".join(parts)


class SkillLoader:
    """Manages on-demand loading of skill instructions and references."""

    @staticmethod
    def load_skill(
        name: str,
        load_references: bool = False,
        max_chars: int = DEFAULT_MAX_BODY_CHARS,
    ) -> Optional[LoadedSkill]:
        """Load full SKILL.md body and optionally references."""
        meta = skill_registry.get_skill(name)
        if not meta or not meta.skill_file:
            logger.warning(f"Skill '{name}' not found in registry.")
            return None

        try:
            content = meta.skill_file.read_text(encoding="utf-8")
            # Strip YAML frontmatter
            body = re.sub(r'^---\s*\n[\s\S]*?\n---\s*(?:\n|$)', '', content).strip()

            if len(body) > max_chars:
                logger.warning(
                    f"Skill '{name}' body truncated from {len(body)} to {max_chars} chars."
                )
                try:
                    from app.memory.token_budget import TokenBudgetManager
                    max_skill_tokens = max(64, max_chars // 3)
                    body = TokenBudgetManager.truncate_to_token_limit(body, max_skill_tokens)
                except Exception:
                    body = body[:max_chars] + "\n...(nội dung đã được cắt gọn theo ngân sách token)..."

            references: Dict[str, str] = {}
            if load_references and meta.skill_dir:
                ref_dir = meta.skill_dir / "references"
                if ref_dir.exists() and ref_dir.is_dir():
                    for ref_file in ref_dir.iterdir():
                        if ref_file.is_file() and ref_file.suffix.lower() in (".md", ".txt", ".json", ".csv"):
                            # Path traversal security
                            if not str(ref_file.resolve()).startswith(str(ref_dir.resolve())):
                                logger.error(f"Security: Reference path traversal blocked: {ref_file}")
                                continue
                            try:
                                ref_text = ref_file.read_text(encoding="utf-8")
                                if len(ref_text) > DEFAULT_MAX_REF_CHARS:
                                    ref_text = ref_text[:DEFAULT_MAX_REF_CHARS] + "..."
                                references[ref_file.name] = ref_text
                            except Exception as re_err:
                                logger.warning(f"Could not read reference {ref_file.name}: {re_err}")

                # Check for referenced files in markdown links and record missing ones (AUDIT-017)
                ref_links = re.findall(r'\[.*?\]\((?:references/)?([a-zA-Z0-9_\-\.]+\.(?:md|txt|json|csv))\)', content)
                for ref_name in ref_links:
                    if ref_name not in references:
                        ref_path = (meta.skill_dir / "references" / ref_name) if meta.skill_dir else None
                        if not ref_path or not ref_path.exists():
                            references[ref_name] = "[MISSING_REFERENCE_FILE]"

            return LoadedSkill(metadata=meta, instructions=body, references=references)

        except Exception as e:
            logger.error(f"Error loading skill '{name}': {e}", exc_info=True)
            return None
