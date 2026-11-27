"""
Unit Tests for Agent Skill System:
- Skill Registry discovery
- YAML frontmatter parsing and agentskills.io specification validation
- Duplicate detection and error handling
- Path traversal security
- Progressive disclosure via SkillLoader
- SkillRouter deterministic mapping and rationale
"""

from pathlib import Path
import pytest

from app.agents.skill_loader import SkillLoader
from app.agents.skill_registry import SkillMetadata, SkillRegistry, skill_registry
from app.agents.skill_router import SkillRouter


class TestSkillRegistry:
    """Tests for Skill discovery and validation."""

    def test_discover_skills_registers_all_7_skills(self):
        """Verify all 7 canonical farm skills (S01-S07) are discovered and legacy _archive is skipped."""
        skill_registry.discover_skills()
        assert skill_registry.count == 7, f"Expected exactly 7 canonical skills (S01-S07), found {skill_registry.count}"

        expected_skills = [
            "farm-research",               # S01
            "farm-data-acquisition",       # S02
            "farm-scientific-advisor",     # S03
            "pineapple-disease-diagnosis", # S04
            "farm-report-automation",      # S05
            "farm-controlled-actions",     # S06
            "vietgap-traceability",        # S07
        ]
        for name in expected_skills:
            skill = skill_registry.get_skill(name)
            assert skill is not None, f"Skill '{name}' was not discovered"
            assert skill.name == name
            assert skill.description, f"Skill '{name}' has empty description"
            assert isinstance(skill.tools_required, list)

        # Ensure archived duplicate folders are not scanned into SkillRegistry
        for archived in [
            "disease-advisor",
            "irrigation-advisor",
            "iot-control-safety",
            "sensor-validation",
            "weather-analysis",
            "pineapple-md2-expert",
            "rag-evidence",
        ]:
            assert skill_registry.get_skill(archived) is None, f"Archived skill '{archived}' should not be registered"

    def test_skill_frontmatter_and_tools_required_validation(self):
        """Verify agentskills.io format compliance and updated tools_required across S01-S07."""
        skill_registry.discover_skills()

        s01 = skill_registry.get_skill("farm-research")
        assert s01 is not None
        assert "document.get" in s01.tools_required
        assert "toc.query" in s01.tools_required

        s02 = skill_registry.get_skill("farm-data-acquisition")
        assert s02 is not None
        assert "device.get_detail" in s02.tools_required
        assert "forecast.predict_environment" in s02.tools_required

        s03 = skill_registry.get_skill("farm-scientific-advisor")
        assert s03 is not None
        assert "FAO-56" in s03.description or "fao-56" in s03.description.lower()
        assert "irrigation.analyze_need" in s03.tools_required
        assert "pump.get_history" in s03.tools_required
        assert "forecast.predict_environment" in s03.tools_required
        assert "irrigation" in s03.tags

        s05 = skill_registry.get_skill("farm-report-automation")
        assert s05 is not None
        assert "report.generate" in s05.tools_required
        assert "report.write" not in s05.tools_required

        s06 = skill_registry.get_skill("farm-controlled-actions")
        assert s06 is not None
        assert "device.control" in s06.tools_required
        assert "device.get_detail" in s06.tools_required
        assert "pump.get_history" in s06.tools_required

        s07 = skill_registry.get_skill("vietgap-traceability")
        assert s07 is not None
        assert "TCVN 11892-1:2026" in s07.description
        for tool_name in [
            "vietgap.get_form",
            "vietgap.create_draft",
            "vietgap.confirm_record",
            "vietgap.check_completeness",
            "qr.generate",
        ]:
            assert tool_name in s07.tools_required

    def test_invalid_skill_name_rejected(self, tmp_path):
        """Names must be kebab-case lowercase."""
        custom_registry = SkillRegistry(skills_dir=tmp_path)
        bad_dir = tmp_path / "Invalid_Name_123"
        bad_dir.mkdir()
        bad_file = bad_dir / "SKILL.md"
        bad_file.write_text("---\nname: Invalid_Name_123\ndescription: Test\n---\nBody", encoding="utf-8")

        custom_registry.discover_skills()
        assert custom_registry.count == 0
        assert len(custom_registry.discovery_errors) > 0

    def test_duplicate_skill_detected(self, tmp_path):
        """Duplicate skill names must be detected and logged without crashing."""
        custom_registry = SkillRegistry(skills_dir=tmp_path)
        dir1 = tmp_path / "skill-a"
        dir1.mkdir()
        (dir1 / "SKILL.md").write_text("---\nname: my-skill\ndescription: First\n---\nBody", encoding="utf-8")

        dir2 = tmp_path / "skill-b"
        dir2.mkdir()
        (dir2 / "SKILL.md").write_text("---\nname: my-skill\ndescription: Duplicate\n---\nBody", encoding="utf-8")

        custom_registry.discover_skills()
        assert custom_registry.count == 1
        assert any("Duplicate" in err for err in custom_registry.discovery_errors)


class TestSkillLoader:
    """Tests for Progressive Disclosure."""

    def test_progressive_loading_body(self):
        """SkillLoader loads full instructions on demand."""
        loaded = SkillLoader.load_skill("farm-scientific-advisor", load_references=True)
        assert loaded is not None
        assert loaded.name == "farm-scientific-advisor"
        assert "Kỹ Năng Cố Vấn Nông Học Khoa Học" in loaded.instructions
        # Frontmatter should be stripped
        assert not loaded.instructions.startswith("---")

    def test_load_references_on_demand(self):
        """References are loaded on-demand when requested."""
        loaded = SkillLoader.load_skill("farm-scientific-advisor", load_references=True)
        assert loaded is not None
        assert len(loaded.references) > 0
        assert "md2_fao56_parameters.md" in loaded.references
        ref_text = loaded.references["md2_fao56_parameters.md"]
        assert "Crassulacean Acid Metabolism" in ref_text or "CAM" in ref_text

    def test_load_vietgap_traceability_skill(self):
        """SkillLoader loads S07 vietgap-traceability 4-step instructions."""
        loaded = SkillLoader.load_skill("vietgap-traceability", load_references=False)
        assert loaded is not None
        assert loaded.name == "vietgap-traceability"
        assert "TCVN 11892-1:2026" in loaded.instructions
        assert "Bước 1" in loaded.instructions and "Bước 4" in loaded.instructions

    def test_nonexistent_skill_returns_none(self):
        loaded = SkillLoader.load_skill("nonexistent-skill")
        assert loaded is None


class TestSkillRouter:
    """Tests for deterministic routing."""

    def test_route_irrigation_queries(self):
        decision = SkillRouter.route_query("Cây dứa ở lô 1 ngày mai có cần tưới nước không?")
        assert decision.selected_skill == "farm-scientific-advisor"
        assert decision.confidence == "high"
        assert "farm-data-acquisition" in decision.auxiliary_skills

    def test_route_device_control_queries(self):
        decision = SkillRouter.route_query("Bật máy bơm số 1 cho khu dứa MD2")
        assert decision.selected_skill == "farm-controlled-actions"
        assert decision.confidence == "high"

    def test_route_weather_queries(self):
        decision = SkillRouter.route_query("Dự báo thời tiết 3 ngày tới ở nông trại thế nào?")
        assert decision.selected_skill == "farm-data-acquisition"
        assert decision.confidence == "high"

    def test_route_sensor_queries(self):
        decision = SkillRouter.route_query("Xem độ ẩm đất và nhiệt độ đất hiện tại")
        assert decision.selected_skill == "farm-data-acquisition"
        assert decision.confidence == "high"

    def test_route_disease_queries(self):
        decision = SkillRouter.route_query("Lá dứa bị vàng và đầu ngọn bị thối là bệnh gì?")
        assert decision.selected_skill == "pineapple-disease-diagnosis"
        assert decision.confidence == "high"

    def test_route_pineapple_md2_queries(self):
        decision = SkillRouter.route_query("Kỹ thuật xử lý ra hoa cho giống dứa MD2 bằng khí đá")
        assert decision.selected_skill == "farm-research"
        assert decision.confidence == "high"

    def test_route_vietgap_traceability_queries(self):
        for q in [
            "Kiểm tra hồ sơ tuân thủ VietGAP của trang trại",
            "Ghi nhật ký canh tác hôm nay bón 150kg Kali Sunfat",
            "Tạo mã QR cho lô hàng xuất khẩu hôm nay",
            "Tra cứu thông tin truy xuất nguồn gốc nông sản",
            "Kiểm tra thông tin lô dứa B2 trước khi thu hoạch",
        ]:
            decision = SkillRouter.route_query(q)
            assert decision.selected_skill == "vietgap-traceability", f"Failed for query: {q}"
            assert decision.confidence == "high"
