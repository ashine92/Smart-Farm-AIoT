with open('backend/app/agents/farm_agent.py', 'r', encoding='utf-8') as f:
    content = f.read()

target = """    def _setup_plugins(self) -> None:
        \"\"\"Bridge MCP Tools into Semantic Kernel Plugins with API-native function calling.\"\"\"
        from app.agents.mcp_plugin import build_native_mcp_plugin, MCPBridgePlugin"""

replacement = """    def _setup_plugins(self) -> None:
        \"\"\"Bridge MCP Tools into Semantic Kernel Plugins with API-native function calling.\"\"\"
        from app.mcp.tools import register_all_tools
        register_all_tools()
        from app.agents.mcp_plugin import build_native_mcp_plugin, MCPBridgePlugin"""

if target in content:
    content = content.replace(target, replacement, 1)
    print("Replaced LF")
elif target.replace("\n", "\r\n") in content:
    content = content.replace(target.replace("\n", "\r\n"), replacement.replace("\n", "\r\n"), 1)
    print("Replaced CRLF")
else:
    print("Target not found")

with open('backend/app/agents/farm_agent.py', 'w', encoding='utf-8', newline='') as f:
    f.write(content)

