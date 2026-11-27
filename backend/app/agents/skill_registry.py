"""
Skill Registry according to the Agent Skills Specification (https://agentskills.io/specification).
Discovers, validates YAML frontmatter, prevents path traversal, and catalogs Skills.
"""

from dataclasses import dataclass, field
import logging
import os
from pathlib import Path
import re
from typing import Any, Dict, List, Optional
import yaml

logger = logging.getLogger(__name__)

# Spec validation patterns
SKILL_NAME_PATTERN = re.compile(r'^[a-z0-9]+(?:-[a-z0-9]+)*$')
MAX_NAME_LENGTH = 64
MAX_DESCRIPTION_LENGTH = 1024


@dataclass
class SkillMetadata:
    """Metadata parsed from SKILL.md frontmatter."""
    name: str
    description: str
    version: str = "1.0.0"
    tools_required: List[str] = field(default_factory=list)
    tags: List[str] = field(default_factory=list)
    author: Optional[str] = None
    skill_dir: Optional[Path] = None
    skill_file: Optional[Path] = None
    extra_metadata: Dict[str, Any] = field(default_factory=dict)


class SkillRegistry:
    """Registry discovering and managing Agent Skills with progressive disclosure."""

    def __init__(self, skills_dir: Optional[Path] = None):
        if skills_dir is None:
            # Default to backend/app/skills
            current_dir = Path(__file__).resolve().parent.parent
            skills_dir = current_dir / "skills"
        self.skills_dir = skills_dir.resolve()
        self._skills: Dict[str, SkillMetadata] = {}
        self._errors: List[str] = []

    @property
    def skills(self) -> Dict[str, SkillMetadata]:
        return dict(self._skills)

    @property
    def count(self) -> int:
        return len(self._skills)

    @property
    def discovery_errors(self) -> List[str]:
        return list(self._errors)

    def discover_skills(self) -> None:
        """Scan skills directory and parse SKILL.md frontmatters."""
        self._skills.clear()
        self._errors.clear()

        if not self.skills_dir.exists() or not self.skills_dir.is_dir():
            msg = f"Skills directory not found: {self.skills_dir}"
            logger.warning(msg)
            self._errors.append(msg)
            return

        for item in self.skills_dir.iterdir():
            if not item.is_dir():
                continue
            if item.name.startswith("_") or item.name.startswith("."):
                logger.debug(f"Skipping archive/hidden directory {item.name}")
                continue

            # Path Traversal Protection using safe path containment
            try:
                resolved_item = item.resolve()
                if not resolved_item.is_relative_to(self.skills_dir) or resolved_item == self.skills_dir:
                    err = f"Security Error: Path containment violation detected for {item}"
                    logger.error(err)
                    self._errors.append(err)
                    continue
            except (ValueError, Exception) as e:
                self._errors.append(f"Error resolving path {item}: {e}")
                continue

            skill_file = item / "SKILL.md"
            if not skill_file.exists():
                logger.debug(f"Skipping directory {item.name}: No SKILL.md found.")
                continue

            try:
                metadata = self._parse_skill_file(skill_file)
                if metadata:
                    if metadata.name in self._skills:
                        err = f"Duplicate skill name '{metadata.name}' in {skill_file}"
                        logger.error(err)
                        self._errors.append(err)
                        continue
                    self._skills[metadata.name] = metadata
                    logger.info(f"Registered Agent Skill: {metadata.name} (v{metadata.version})")
            except Exception as e:
                err = f"Failed to parse skill at {skill_file}: {e}"
                logger.error(err, exc_info=True)
                self._errors.append(err)

    def _parse_skill_file(self, skill_file: Path) -> Optional[SkillMetadata]:
        """Parse YAML frontmatter from a SKILL.md file."""
        content = skill_file.read_text(encoding="utf-8")

        # Expect frontmatter between lines starting with ---
        frontmatter_match = re.match(r'^---\s*\n([\s\S]*?)\n---\s*(?:\n|$)', content)
        if not frontmatter_match:
            raise ValueError(f"SKILL.md in {skill_file.parent.name} missing '---' YAML frontmatter")

        yaml_text = frontmatter_match.group(1)
        try:
            data = yaml.safe_load(yaml_text)
        except Exception as e:
            raise ValueError(f"Invalid YAML frontmatter: {e}")

        if not isinstance(data, dict):
            raise ValueError("YAML frontmatter must be a key-value mapping")

        # Validation per agentskills.io spec
        raw_name = data.get("name")
        if not raw_name or not isinstance(raw_name, str):
            raise ValueError("Skill 'name' is required in frontmatter and must be a string")
        name = raw_name.strip()
        if not name:
            raise ValueError("Skill 'name' is required in frontmatter")
        if len(name) > MAX_NAME_LENGTH:
            raise ValueError(f"Skill name exceeds {MAX_NAME_LENGTH} chars: {name}")
        if not SKILL_NAME_PATTERN.match(name):
            raise ValueError(f"Skill name '{name}' must be lowercase alphanumeric with hyphens (kebab-case)")

        # Directory name consistency check
        parent_dir_name = skill_file.parent.name
        if name != parent_dir_name:
            logger.warning(f"Skill name '{name}' differs from directory name '{parent_dir_name}'")

        raw_desc = data.get("description")
        if raw_desc is None or not isinstance(raw_desc, str) or not raw_desc.strip():
            raise ValueError(f"Skill '{name}' missing required non-null 'description'")
        desc = raw_desc.strip()
        if len(desc) > MAX_DESCRIPTION_LENGTH:
            raise ValueError(f"Skill description exceeds {MAX_DESCRIPTION_LENGTH} chars in '{name}'")

        tools_req = data.get("tools_required", [])
        if isinstance(tools_req, str):
            tools_req = [tools_req]
        elif not isinstance(tools_req, list):
            tools_req = []

        tags = data.get("tags", [])
        if isinstance(tags, str):
            tags = [tags]
        elif not isinstance(tags, list):
            tags = []

        meta_dict = data.get("metadata", {})
        if not isinstance(meta_dict, dict):
            meta_dict = {}

        return SkillMetadata(
            name=name,
            description=desc,
            version=str(data.get("version", "1.0.0")),
            tools_required=[str(t) for t in tools_req],
            tags=[str(t) for t in tags],
            author=data.get("author"),
            skill_dir=skill_file.parent,
            skill_file=skill_file,
            extra_metadata=meta_dict,
        )

    def get_skill(self, name: str) -> Optional[SkillMetadata]:
        return self._skills.get(name)

    def list_skills(self) -> List[SkillMetadata]:
        return list(self._skills.values())

    def get_skill_catalog_prompt(self) -> str:
        """Returns condensed list of available skills for LLM routing / system prompt."""
        lines = ["DANH MỤC AGENT SKILLS KHẢ DỤNG:"]
        for s in self._skills.values():
            tools_str = f" [Tools: {', '.join(s.tools_required)}]" if s.tools_required else ""
            lines.append(f"- **{s.name}**: {s.description}{tools_str}")
        return "\n".join(lines)


# Singleton instance
skill_registry = SkillRegistry()
