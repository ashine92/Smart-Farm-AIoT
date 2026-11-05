import os

config_path = "backend/app/core/config.py"
with open(config_path, "r", encoding="utf-8") as f:
    text = f.read()

target = """    # Google Workspace (Drive MCP & Gmail REST API)
    google_client_id: Optional[str] = None
    google_client_secret: Optional[str] = None"""

replacement = """    # Google Workspace (Drive MCP & Gmail REST API)
    google_client_id: Optional[str] = None
    google_client_secret: Optional[str] = None

    # AI Platform Upgrade Settings (NextFarm & Microsoft Foundry Inspired)
    dynamic_tool_search_enabled: bool = True
    tool_search_mode: str = "pre_routed"  # 'pre_routed', 'model_initiated', 'full_catalog'
    tool_search_top_k: int = 5

    ai_speech_enabled: bool = True
    ai_speech_provider: str = "browser"  # 'browser', 'local', 'azure'
    azure_speech_key: Optional[str] = None
    azure_speech_region: str = "southeastasia"

    azure_document_layout_enabled: bool = False
    document_parser_provider: str = "local"  # 'local', 'azure'
    azure_document_intelligence_endpoint: Optional[str] = None
    azure_document_intelligence_key: Optional[str] = None

    chat_summary_enabled: bool = True
    user_profile_memory_enabled: bool = True
    procedural_memory_enabled: bool = True

    ai_guardrails_enabled: bool = True
    ai_observability_enabled: bool = True
    ai_evaluation_enabled: bool = True"""

text = text.replace("\r\n", "\n")
assert target in text, "Target not found in config.py"
text = text.replace(target, replacement)
with open(config_path, "w", encoding="utf-8", newline="\n") as f:
    f.write(text)

print("SUCCESS: Updated backend/app/core/config.py")

