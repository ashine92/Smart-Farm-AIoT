"""
Unit and Integration Tests for Edge Impulse Docker Inference Integration.
Covers:
- Edge Impulse Linux Runner HTTP API Contract (GET /api/info, POST /api/image)
- EdgeImpulseInferenceClient adapter (validation, score preservation, latency, uncertainty)
- Error and timeout handling (ConnectError, TimeoutException, InvalidImage)
- MCP Tool registration & execution (classify_pineapple_disease, vision.detect_disease)
- Concurrency & race condition safety
- End-to-end Agent Image Analysis with RAG integration, citations, and clinical disclaimer
- Live Container Contract (runs when container is reachable)
"""

import asyncio
import base64
import json
import pytest
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch
import httpx

from app.services.edge_impulse_client import (
    EdgeImpulseInferenceClient,
    EdgeImpulseInferenceError,
    InvalidImageInputError,
    ModelUnavailableError,
    InferenceTimeoutError,
    EXPECTED_CLASSES,
    UNCERTAINTY_CONFIDENCE_THRESHOLD,
    UNCERTAINTY_MARGIN_THRESHOLD,
)
from app.mcp.tools.vision_tool import classify_pineapple_disease
from app.mcp.core.tool_registry import tool_registry
from app.agents.handlers import handle_image_analysis
from app.agents.intent_router import RouteResult


# Minimal 1x1 valid JPEG bytes for testing
MOCK_JPEG_BYTES = (
    b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01\x01\x00`\x00`\x00\x00\xff\xdb\x00C\x00"
    b"\x08\x06\x06\x07\x06\x05\x08\x07\x07\x07\t\t\x08\n\x0c\x14\r\x0c\x0b\x0b\x0c\x19\x12\x13\x0f"
    b"\x14\x1d\x1a\x1f\x1e\x1d\x1a\x1c\x1c $.' \",#\x1c\x1c(7),01444\x1f'9=82<.342\xff\xc0"
    b"\x00\x0b\x08\x00\x01\x00\x01\x01\x01\x11\x00\xff\xc4\x00\x1f\x00\x00\x01\x05\x01\x01\x01\x01"
    b"\x01\x01\x00\x00\x00\x00\x00\x00\x00\x00\x01\x02\x03\x04\x05\x06\x07\x08\t\n\x0b\xff\xda"
    b"\x00\x08\x01\x01\x00\x00?\x00\xbf\x00\xff\xd9"
)

MOCK_BASE64_JPEG = f"data:image/jpeg;base64,{base64.b64encode(MOCK_JPEG_BYTES).decode('utf-8')}"

SAMPLE_INFERENCE_RESPONSE = {
    "success": True,
    "result": {
        "classification": {
            "Fusarium": 0.0512,
            "Healthy": 0.0245,
            "Leaf Blight": 0.0431,
            "Mealybug Wilt": 0.8812,
        },
        "timing": {
            "dsp": 2,
            "classification": 16,
            "anomaly": 0,
        },
        "resizeMode": "squash",
        "resized": {"width": 160, "height": 160, "channels": 3},
    },
}

SAMPLE_MODEL_INFO_RESPONSE = {
    "project": {"id": 12345, "name": "MD2-Pineapple-Disease-Classification"},
    "modelParameters": {
        "model_type": "classification",
        "image_input_width": 160,
        "image_input_height": 160,
        "image_channel_count": 3,
        "image_resize_mode": "squash",
        "labels": ["Fusarium", "Healthy", "Leaf Blight", "Mealybug Wilt"],
        "has_visual_anomaly_detection": False,
        "sensorType": "camera",
    },
}


# ============================================================================
# 1. CLIENT UNIT TESTS
# ============================================================================

class TestEdgeImpulseClient:
    """Test suite for EdgeImpulseInferenceClient adapter."""

    def test_image_validation_valid_formats(self):
        client = EdgeImpulseInferenceClient()
        # JPEG magic bytes
        assert client.validate_image(MOCK_JPEG_BYTES) == "image/jpeg"
        # PNG magic bytes
        png_bytes = b"\x89PNG\r\n\x1a\n" + b"\x00" * 60
        assert client.validate_image(png_bytes) == "image/png"
        # WebP magic bytes
        webp_bytes = b"RIFF\x00\x00\x00\x00WEBP" + b"\x00" * 60
        assert client.validate_image(webp_bytes) == "image/webp"

    def test_image_validation_rejects_empty_or_tiny_bytes(self):
        client = EdgeImpulseInferenceClient()
        with pytest.raises(InvalidImageInputError, match="quá nhỏ"):
            client.validate_image(b"too_small")

    def test_image_validation_rejects_unsupported_format(self):
        client = EdgeImpulseInferenceClient()
        fake_bytes = b"GIF89a" + b"\x00" * 60
        with pytest.raises(InvalidImageInputError, match="không được hỗ trợ"):
            client.validate_image(fake_bytes, filename="anim.gif")

    @pytest.mark.asyncio
    async def test_get_model_info_success(self):
        client = EdgeImpulseInferenceClient(base_url="http://mock-inference:1337")
        mock_resp = SimpleNamespace(status_code=200, json=lambda: SAMPLE_MODEL_INFO_RESPONSE)

        with patch("httpx.AsyncClient.get", new_callable=AsyncMock) as mock_get:
            mock_get.return_value = mock_resp
            info = await client.get_model_info()

            assert info.project.get("name") == "MD2-Pineapple-Disease-Classification"
            assert info.modelParameters.labels == EXPECTED_CLASSES
            assert info.modelParameters.image_input_width == 160

    @pytest.mark.asyncio
    async def test_get_model_info_connection_failure(self):
        client = EdgeImpulseInferenceClient(base_url="http://unreachable:1337")
        with patch("httpx.AsyncClient.get", side_effect=httpx.ConnectError("Connection refused")):
            with pytest.raises(ModelUnavailableError, match="Không thể kết nối"):
                await client.get_model_info()

    @pytest.mark.asyncio
    async def test_get_model_info_timeout(self):
        client = EdgeImpulseInferenceClient(base_url="http://slow-inference:1337", timeout=1.0)
        with patch("httpx.AsyncClient.get", side_effect=httpx.TimeoutException("Read timeout")):
            with pytest.raises(InferenceTimeoutError, match="Hết thời gian chờ"):
                await client.get_model_info()

    @pytest.mark.asyncio
    async def test_classify_image_success_preserves_scores(self):
        """Verify scores are preserved exactly without alteration."""
        client = EdgeImpulseInferenceClient(base_url="http://mock-inference:1337")
        mock_resp = SimpleNamespace(status_code=200, json=lambda: SAMPLE_INFERENCE_RESPONSE)

        with patch("httpx.AsyncClient.post", new_callable=AsyncMock) as mock_post:
            mock_post.return_value = mock_resp
            result = await client.classify_image(MOCK_JPEG_BYTES)

            assert result.predicted_class == "Mealybug Wilt"
            assert result.confidence == 0.8812
            assert result.scores["Mealybug Wilt"] == 0.8812
            assert result.scores["Fusarium"] == 0.0512
            assert result.scores["Healthy"] == 0.0245
            assert result.scores["Leaf Blight"] == 0.0431
            # Check all 4 classes present
            assert set(result.scores.keys()) == set(EXPECTED_CLASSES)
            # Check not uncertain since 0.8812 > 0.60 and margin = 0.8812 - 0.0512 > 0.15
            assert result.is_uncertain is False
            assert "network_latency_ms" in result.timing
            assert "total_latency_ms" in result.timing

    @pytest.mark.asyncio
    async def test_classify_image_flags_low_confidence_uncertainty(self):
        """When top confidence < 0.60, uncertainty is flagged."""
        low_conf_response = {
            "success": True,
            "result": {
                "classification": {
                    "Fusarium": 0.52,
                    "Healthy": 0.18,
                    "Leaf Blight": 0.15,
                    "Mealybug Wilt": 0.15,
                },
                "timing": {"dsp": 1, "classification": 12},
            },
        }
        client = EdgeImpulseInferenceClient(base_url="http://mock-inference:1337")
        mock_resp = SimpleNamespace(status_code=200, json=lambda: low_conf_response)

        with patch("httpx.AsyncClient.post", new_callable=AsyncMock) as mock_post:
            mock_post.return_value = mock_resp
            result = await client.classify_image(MOCK_JPEG_BYTES)

            assert result.predicted_class == "Fusarium"
            assert result.is_uncertain is True
            assert "Độ tin cậy thấp" in (result.uncertainty_reason or "")
            assert len(result.warnings) > 0

    @pytest.mark.asyncio
    async def test_classify_image_flags_narrow_margin_uncertainty(self):
        """When top 2 classes have delta < 0.15, uncertainty is flagged."""
        narrow_margin_response = {
            "success": True,
            "result": {
                "classification": {
                    "Fusarium": 0.65,
                    "Leaf Blight": 0.58,
                    "Healthy": 0.10,
                    "Mealybug Wilt": 0.05,
                },
                "timing": {"dsp": 1, "classification": 12},
            },
        }
        client = EdgeImpulseInferenceClient(base_url="http://mock-inference:1337")
        mock_resp = SimpleNamespace(status_code=200, json=lambda: narrow_margin_response)

        with patch("httpx.AsyncClient.post", new_callable=AsyncMock) as mock_post:
            mock_post.return_value = mock_resp
            result = await client.classify_image(MOCK_JPEG_BYTES)

            assert result.predicted_class == "Fusarium"
            assert result.is_uncertain is True
            assert "quá hẹp" in (result.uncertainty_reason or "")

    @pytest.mark.asyncio
    async def test_classify_image_concurrency(self):
        """Verify client handles multiple concurrent classification calls safely."""
        client = EdgeImpulseInferenceClient(base_url="http://mock-inference:1337")
        mock_resp = SimpleNamespace(status_code=200, json=lambda: SAMPLE_INFERENCE_RESPONSE)

        with patch("httpx.AsyncClient.post", new_callable=AsyncMock) as mock_post:
            mock_post.return_value = mock_resp
            tasks = [client.classify_image(MOCK_JPEG_BYTES) for _ in range(5)]
            results = await asyncio.gather(*tasks)

            assert len(results) == 5
            for r in results:
                assert r.predicted_class == "Mealybug Wilt"
                assert r.confidence == 0.8812


# ============================================================================
# 2. MCP TOOL TESTS
# ============================================================================

class TestMCPVisionTool:
    """Test suite for classify_pineapple_disease and vision.detect_disease."""

    @pytest.fixture(autouse=True)
    def setup_tools(self):
        from app.mcp.tools.vision_tool import register_vision_tools
        register_vision_tools()

    @pytest.mark.asyncio
    async def test_mcp_tool_execution_success(self):
        mock_resp = SimpleNamespace(status_code=200, json=lambda: SAMPLE_INFERENCE_RESPONSE)
        with patch("httpx.AsyncClient.post", new_callable=AsyncMock) as mock_post:
            mock_post.return_value = mock_resp
            result = await classify_pineapple_disease(image_data=MOCK_BASE64_JPEG, farm_id="farm-test")

            assert result.isError is False
            content_dict = result.content[0]
            raw_text = content_dict.get("text") if isinstance(content_dict, dict) else getattr(content_dict, "text", "")
            payload = json.loads(raw_text)
            assert payload["status"] == "success"
            assert payload["predicted_class"] == "Mealybug Wilt"
            assert "Pineapple Mealybug Wilt" in payload["predicted_class_vietnamese"]
            assert payload["scores"]["Mealybug Wilt"] == 0.8812
            assert "disclaimer" in payload

    @pytest.mark.asyncio
    async def test_mcp_tool_rejects_missing_image(self):
        result = await classify_pineapple_disease()
        assert result.isError is True
        content_dict = result.content[0]
        raw_text = content_dict.get("text") if isinstance(content_dict, dict) else getattr(content_dict, "text", "")
        assert "Vui lòng cung cấp" in raw_text

    @pytest.mark.asyncio
    async def test_tool_registry_contains_both_primary_and_legacy_names(self):
        primary_tool = tool_registry.get_tool("classify_pineapple_disease")
        assert primary_tool is not None
        assert "Edge Impulse" in primary_tool.description

        legacy_tool = tool_registry.get_tool("vision.detect_disease")
        assert legacy_tool is not None
        assert "Edge Impulse" in legacy_tool.description


# ============================================================================
# 3. AGENT HANDLER END-TO-END FLOW TESTS
# ============================================================================

class TestAgentImageAnalysis:
    """Test end-to-end flow from user image to structured response with RAG."""

    @pytest.mark.asyncio
    async def test_handler_missing_image_returns_error(self):
        from app.agents.intent_router import Intent, Lane
        route = RouteResult(intent=Intent.IMAGE_ANALYSIS, lane=Lane.SIMPLE)
        res = await handle_image_analysis(route, farm_id="farm-1", image_data=None)
        assert res.status == "error"
        assert "Không nhận được hình ảnh" in res.response

    @pytest.mark.asyncio
    async def test_handler_end_to_end_disease_synthesis(self):
        from app.agents.intent_router import Intent, Lane
        route = RouteResult(intent=Intent.IMAGE_ANALYSIS, lane=Lane.SIMPLE)

        # Mock inference return
        mock_inference = SimpleNamespace(status_code=200, json=lambda: SAMPLE_INFERENCE_RESPONSE)
        # Mock RAG return
        mock_rag_result = {
            "documents": [
                {
                    "content": "Bệnh héo đỏ dứa (Mealybug Wilt of Pineapple - MWP) do phức hợp virus PMWaV truyền bởi rệp sáp bông Dysmicoccus brevipes.",
                    "metadata": {"filename": "md2_pest_and_disease_manual.md", "title": "Sổ tay Sâu bệnh Dứa MD2"},
                }
            ]
        }

        with patch("httpx.AsyncClient.post", new_callable=AsyncMock) as mock_post:
            mock_post.return_value = mock_inference
            with patch("app.agents.handlers._execute_tool") as mock_tool:
                # First call: classify_pineapple_disease
                # Second call: knowledge.search
                async def mock_exec(tool_name, args, **kwargs):
                    if tool_name == "classify_pineapple_disease":
                        return (
                            "success",
                            False,
                            0.05,
                            {
                                "status": "success",
                                "predicted_class": "Mealybug Wilt",
                                "predicted_class_vietnamese": "Bệnh héo đỏ đầu lá dứa do rệp sáp (PMWaV)",
                                "confidence": 0.8812,
                                "scores": {
                                    "Fusarium": 0.0512,
                                    "Healthy": 0.0245,
                                    "Leaf Blight": 0.0431,
                                    "Mealybug Wilt": 0.8812,
                                },
                                "is_uncertain": False,
                                "timing": {"dsp": 2, "classification": 16, "total_latency_ms": 28.5},
                            },
                        )
                    elif tool_name == "knowledge.search":
                        return ("success", False, 0.03, mock_rag_result)
                    return ("none", False, 0.01, {})

                mock_tool.side_effect = mock_exec

                result = await handle_image_analysis(route, farm_id="farm-1", image_data=MOCK_BASE64_JPEG)

                assert result.status == "success"
                # 1. Prediction must match
                assert "Mealybug Wilt" in result.response
                # 2. Exact score must be in response
                assert "88.1%" in result.response
                assert "0.8812" in result.response
                # 3. 4-class distribution table present
                assert "Fusarium" in result.response
                assert "Healthy" in result.response
                assert "Leaf Blight" in result.response
                # 4. RAG citations present
                assert "md2_pest_and_disease_manual.md" in result.response
                # 5. Next inspection steps present
                assert "Các bước kiểm tra thực địa tiếp theo" in result.response
                # 6. Clinical disclaimer present
                assert "Khuyến cáo trách nhiệm" in result.response or "Clinical Disclaimer" in result.response


# ============================================================================
# 4. LIVE CONTAINER INTEGRATION TEST (Executed when container is healthy)
# ============================================================================

class TestLiveEdgeImpulseDeployment:
    """Integration check directly hitting running inference container."""

    @pytest.mark.asyncio
    async def test_live_container_info_and_labels(self):
        client = EdgeImpulseInferenceClient()
        try:
            info = await client.get_model_info(force_refresh=True)
            labels = info.modelParameters.labels
            assert len(labels) == 4, f"Expected 4 labels, got {labels}"
            for expected in EXPECTED_CLASSES:
                assert any(expected.lower() in lbl.lower() for lbl in labels), f"Label {expected} not found in {labels}"
        except ModelUnavailableError:
            pytest.skip("Edge Impulse container is not reachable in this test environment.")

    @pytest.mark.asyncio
    async def test_live_container_inference_roundtrip(self):
        client = EdgeImpulseInferenceClient()
        try:
            result = await client.classify_image(MOCK_JPEG_BYTES)
            assert result.predicted_class in EXPECTED_CLASSES
            assert result.confidence > 0.0
            assert set(result.scores.keys()) == set(EXPECTED_CLASSES)
            assert result.timing.get("total_latency_ms", 0) > 0
        except ModelUnavailableError:
            pytest.skip("Edge Impulse container is not reachable in this test environment.")
