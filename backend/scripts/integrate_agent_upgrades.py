import os

agent_path = "backend/app/agents/farm_agent.py"
with open(agent_path, "r", encoding="utf-8") as f:
    text = f.read().replace("\r\n", "\n")

# 1. Add Guardrail input check at the beginning of chat()
target1 = """        start_time = time.time()

            # Retrieve memory context
            memory_context = \"\""""

replace1 = """        start_time = time.time()

            # ── GUARDRAILS INPUT VALIDATION ──
            from app.guardrails.guardrails_engine import guardrails_engine
            user_role = getattr(tool_context, "user_role", "VIEWER") if tool_context else "VIEWER"
            input_guard_res = guardrails_engine.validate_input(user_message, user_role)
            if not input_guard_res.passed:
                yield f"🛡️ **[CẢNH BÁO AN TOÀN - GUARDRAILS]**: {input_guard_res.reason}\\n\\n"
                return

            # Retrieve memory context
            memory_context = \"\""""

if target1 in text:
    text = text.replace(target1, replace1)
    print("Injected Input Guardrail into chat()")

# 2. Add Dynamic Tool Search in _azure_agentic_chat
target2 = """        # 1. Prepare active tools and update native MCP plugin on kernel
        active_tools = await tool_registry.get_active_tools()
        if selected_tools:
            active_tools = [t for t in active_tools if t.name in selected_tools or t.name == "knowledge.search"]"""

replace2 = """        # 1. Prepare active tools and update native MCP plugin on kernel
        active_tools = await tool_registry.get_active_tools()
        if selected_tools:
            active_tools = [t for t in active_tools if t.name in selected_tools or t.name == "knowledge.search"]
        elif getattr(self.settings, "dynamic_tool_search_enabled", True) and tool_context:
            from app.mcp.search import tool_shortlist_builder, ToolSearchMode
            search_mode = ToolSearchMode(getattr(self.settings, "tool_search_mode", "pre_routed"))
            active_tools, search_meta = tool_shortlist_builder.get_shortlist(
                query=user_message,
                context=tool_context,
                mode=search_mode,
                top_k=getattr(self.settings, "tool_search_top_k", 5),
                all_tools=active_tools,
            )
            logger.info(f"[Dynamic Tool Search] {search_mode.value}: shortlisted {len(active_tools)} tools ({search_meta.get('token_savings_pct')}%% tokens saved in schema)")"""

if target2 in text:
    text = text.replace(target2, replace2)
    print("Injected Dynamic Tool Search into _azure_agentic_chat()")

# 3. Add Dynamic Tool Catalog into _qwen_model_guided_tool_selection
target3 = """        tool_prompt = (
            "Bạn là Bộ điều phối công cụ Farm AI Agent (Farm AI Tool Orchestrator).\\n"
            "Dựa trên câu hỏi của người dùng, hãy xác định xem có cần gọi công cụ để lấy dữ liệu thực tế hay không.\\n\\n"
            "Danh sách công cụ khả dụng:\\n"
            "1. `database.query_sensors`: Truy vấn cảm biến đất, ẩm độ, nhiệt độ, pH, EC, NPK (tham số: {\\\"hours\\\": 1..24, \\\"sensor_type\\\": \\\"soil_moisture\\\"|\\\"all\\\"}).\\n"
            "2. `database.get_devices`: Tra cứu danh sách, trạng thái thiết bị trong trang trại (tham số: {\\\"status\\\": \\\"ONLINE\\\"|\\\"OFFLINE\\\"|\\\"all\\\"}).\\n"
            "3. `database.get_alarms`: Tra cứu cảnh báo kỹ thuật và vượt ngưỡng an toàn (tham số: {\\\"severity\\\": \\\"HIGH\\\"|\\\"WARNING\\\"|\\\"all\\\"}).\\n"
            "4. `knowledge.search`: Tra cứu tài liệu kỹ thuật nông học dứa MD2, sâu bệnh, TCVN VietGAP (tham số: {\\\"query\\\": \\\"từ khóa\\\"}).\\n"
            "5. `weather.get_current`: Tra cứu thời tiết hiện tại (tham số: {}).\\n"
            "6. `weather.get_forecast`: Tra cứu dự báo thời tiết (tham số: {\\\"days\\\": 1..7}).\\n"
            "7. `irrigation.analyze_need`: Tính toán cân bằng ẩm và nhu cầu tưới FAO-56 (tham số: {}).\\n"
            "8. `vietgap.get_form`: Tra cứu hồ sơ biểu mẫu VietGAP C1, C2, C3, C4 (tham số: {\\\"form_code\\\": \\\"C1\\\"|\\\"C2\\\"|\\\"C3\\\"|\\\"C4\\\"}).\\n\\n" """

replace3 = """        # Dynamically discover candidate tools for Qwen
        from app.mcp.search import tool_shortlist_builder, ToolSearchMode
        from app.mcp.core.context import current_tool_context
        ctx = current_tool_context.get()
        candidate_tools, _ = tool_shortlist_builder.get_shortlist(
            query=user_message,
            context=ctx,
            mode=ToolSearchMode.PRE_ROUTED,
            top_k=getattr(self.settings, "tool_search_top_k", 5),
        )
        catalog_lines = [f"{idx+1}. `{t.name}`: {t.description}" for idx, t in enumerate(candidate_tools)]
        tool_catalog_text = "\\n".join(catalog_lines) if catalog_lines else "1. `database.query_sensors`: Truy vấn cảm biến"

        tool_prompt = (
            "Bạn là Bộ điều phối công cụ Farm AI Agent (Farm AI Tool Orchestrator).\\n"
            "Dựa trên câu hỏi của người dùng, hãy xác định xem có cần gọi công cụ để lấy dữ liệu thực tế hay không.\\n\\n"
            f"Danh sách công cụ khả dụng:\\n{tool_catalog_text}\\n\\n" """

if target3 in text:
    text = text.replace(target3, replace3)
    print("Injected Dynamic Tool Candidate Discovery into _qwen_model_guided_tool_selection()")

with open(agent_path, "w", encoding="utf-8", newline="\n") as f:
    f.write(text)
print("Updated backend/app/agents/farm_agent.py successfully!")

