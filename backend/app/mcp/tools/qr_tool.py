"""
QR Code Tool - Generate QR codes for devices, logs, and reports.
"""

import base64
import io
import logging

try:
    import qrcode
    QRCODE_AVAILABLE = True
except ImportError:
    QRCODE_AVAILABLE = False

from app.mcp.core.tool_registry import tool_registry
from app.mcp.core.types import MCPToolResult, ToolInputSchema

logger = logging.getLogger(__name__)


async def generate_qr(
    data: str,
    fill_color: str = "black",
    back_color: str = "white",
) -> MCPToolResult:
    """Generate a QR code from text data and return as Base64."""
    if not QRCODE_AVAILABLE:
        return MCPToolResult.error("Library 'qrcode' is not installed. Please add qrcode[pil] to requirements.")
        
    try:
        qr = qrcode.QRCode(
            version=1,
            error_correction=qrcode.constants.ERROR_CORRECT_L,
            box_size=10,
            border=4,
        )
        qr.add_data(data)
        qr.make(fit=True)

        img = qr.make_image(fill_color=fill_color, back_color=back_color)
        
        # Convert to Base64
        buffered = io.BytesIO()
        img.save(buffered, format="PNG")
        img_str = base64.b64encode(buffered.getvalue()).decode('utf-8')
        
        result = {
            "status": "success",
            "data_encoded": data,
            "format": "png",
            "base64_image": f"data:image/png;base64,{img_str}"
        }
        return MCPToolResult.json_result(result)
        
    except Exception as e:
        logger.error(f"QR Code generation error: {e}")
        return MCPToolResult.error(f"QR generation failed: {str(e)}")


def register_qr_tools() -> None:
    """Register QR tools with the MCP tool registry."""
    tool_registry.register(
        name="qr.generate",
        description="Tạo mã QR (QR Code) từ dữ liệu văn bản, link URL hoặc ID thiết bị",
        handler=generate_qr,
        input_schema=ToolInputSchema(
            properties={
                "data": {"type": "string", "description": "Nội dung cần mã hóa thành QR Code"},
                "fill_color": {"type": "string", "description": "Màu của mã QR (mặc định: black)", "default": "black"},
                "back_color": {"type": "string", "description": "Màu nền (mặc định: white)", "default": "white"},
            },
            required=["data"],
        ),
    )
