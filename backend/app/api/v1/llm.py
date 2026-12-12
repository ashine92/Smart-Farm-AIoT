"""
LLM management API routes - switch provider, check status.
"""

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from app.core.dependencies import get_current_user
from app.core.permissions import require_permission
from app.models.user import User

router = APIRouter(prefix="/llm", tags=["LLM"])


class LLMStatusResponse(BaseModel):
    provider: str
    model: str
    available_providers: list


class LLMSwitchRequest(BaseModel):
    provider: str  # "azure" or "ollama"


class LLMSwitchResponse(BaseModel):
    provider: str
    model: str
    message: str


@router.get("/status", response_model=LLMStatusResponse)
async def get_llm_status(
    current_user: User = Depends(get_current_user),
) -> LLMStatusResponse:
    """Get current LLM provider and model info."""
    from app.api.v1.chat import agent
    status = agent.get_status()
    return LLMStatusResponse(**status)


@router.post("/switch", response_model=LLMSwitchResponse)
async def switch_llm_provider(
    request: LLMSwitchRequest,
    current_user: User = Depends(get_current_user),
) -> LLMSwitchResponse:
    """Switch the active LLM provider."""
    from app.api.v1.chat import agent
    try:
        result = agent.switch_provider(request.provider)
        return LLMSwitchResponse(
            provider=result["provider"],
            model=result["model"],
            message=f"Đã chuyển sang {result['provider']} ({result['model']})"
        )
    except ValueError as e:
        from fastapi import HTTPException
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/debug")
async def debug_env(current_user: User = Depends(require_permission("user.manage"))):
    """Debug environment variables inside FastAPI worker."""
    from app.core.config import get_settings
    settings = get_settings()
    
    return {
        "settings_azure_key": bool(settings.azure_openai_api_key),
        "settings_azure_endpoint": bool(settings.azure_openai_endpoint),
        "settings_default_provider": settings.default_llm_provider,
        "from_chat_agent": {
            "provider": __import__('app.api.v1.chat', fromlist=['agent']).agent.active_provider,
            "available": __import__('app.api.v1.chat', fromlist=['agent']).agent.get_status().get('available_providers')
        }
    }
