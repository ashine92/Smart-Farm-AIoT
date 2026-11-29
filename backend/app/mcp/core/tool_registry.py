"""
MCP Tool registry for managing and executing tools.
"""

import asyncio
import logging
from typing import Any, Callable, Coroutine, Dict, List, Optional

import time
import uuid

from app.mcp.core.types import MCPTool, MCPToolResult, ToolInputSchema

logger = logging.getLogger(__name__)

ToolHandler = Callable[..., Coroutine[Any, Any, MCPToolResult]]
DEFAULT_TOOL_TIMEOUT_SECONDS = 15.0


class ToolRegistry:
    """Registry for MCP tools with execution support, guardrails, and timeouts."""

    def __init__(self) -> None:
        self._tools: Dict[str, MCPTool] = {}
        self._handlers: Dict[str, ToolHandler] = {}
        self._aliases: Dict[str, str] = {}

    def register(
        self,
        name: str,
        description: str,
        handler: ToolHandler,
        input_schema: Optional[ToolInputSchema] = None,
        required_permission: Optional[str] = None,
        side_effect: bool = False,
        requires_confirmation: bool = False,
        risk_level: Any = "L0",
        category: str = "general",
        aliases: Optional[List[str]] = None,
        additional_search_text: Optional[str] = None,
        tags: Optional[List[str]] = None,
        pin: bool = False,
        version: str = "1.0.0",
    ) -> None:
        """Register a new tool with optional canonical aliases, search metadata, and risk policy."""
        from app.mcp.core.types import RiskLevel
        parsed_risk = risk_level if isinstance(risk_level, RiskLevel) else RiskLevel(str(risk_level))
        tool = MCPTool(
            name=name,
            description=description,
            inputSchema=input_schema or ToolInputSchema(),
            required_permission=required_permission,
            side_effect=side_effect,
            requires_confirmation=requires_confirmation,
            risk_level=parsed_risk,
            category=category,
            aliases=aliases or [],
            additional_search_text=additional_search_text,
            tags=tags or [],
            pin=pin,
            version=version,
        )
        self._tools[name] = tool
        self._handlers[name] = handler
        if aliases:
            for alias in aliases:
                self._aliases[alias] = name
        logger.info(f"Registered MCP tool: {name} (risk={parsed_risk.value}, aliases={aliases})")

    DEPRECATED_NOTION_MAPPINGS = {
        "notion-query-database-view": "notion-query-data-sources",
        "notion_query_database_view": "notion_query_data_sources",
    }

    def resolve_name(self, name: str) -> str:
        """Resolve alias to canonical tool name."""
        resolved = self.DEPRECATED_NOTION_MAPPINGS.get(name, name)
        return self._aliases.get(resolved, resolved)

    def get_tool(self, name: str) -> Optional[MCPTool]:
        """Get a tool definition by name or alias."""
        canonical = self.resolve_name(name)
        return self._tools.get(canonical)

    def list_tools(self) -> List[MCPTool]:
        """List all registered tools."""
        return list(self._tools.values())

    async def get_active_tools(self) -> List[MCPTool]:
        """Get all tools that are enabled in the database."""
        from app.core.database import get_session_context
        from app.models.mcp_tool import McpTool
        from sqlalchemy import select
        
        try:
            import os
            if os.environ.get("SKIP_DB_LOGGING") == "1":
                return self.list_tools()
            async with asyncio.timeout(0.5):
                async with get_session_context() as db:
                    stmt = select(McpTool).where(McpTool.enabled == True)
                    result = await db.execute(stmt)
                    db_tools = result.scalars().all()
                    active_names = {t.name for t in db_tools}
                    return [t for t in self.list_tools() if t.name in active_names]
        except Exception as e:
            logger.error(f"Error fetching active tools from DB: {e}")
            # Fallback to returning all tools if DB fails
            return self.list_tools()

    def _validate_and_sanitize(self, tool: MCPTool, arguments: Dict[str, Any]) -> Dict[str, Any]:
        """Validate required arguments and sanitize types according to schema."""
        if not isinstance(arguments, dict):
            arguments = {}

        schema = tool.inputSchema
        required_fields = getattr(schema, "required", []) or []
        properties = getattr(schema, "properties", {}) or {}

        # Check required fields
        missing = [field for field in required_fields if field not in arguments or arguments[field] is None]
        if missing:
            raise ValueError(
                f"Thiếu tham số bắt buộc cho công cụ '{tool.name}': {', '.join(missing)}. "
                f"Các tham số khả dụng: {list(properties.keys())}"
            )

        # Basic type coercion
        sanitized = dict(arguments)
        for key, val in sanitized.items():
            prop_def = properties.get(key)
            if prop_def and isinstance(prop_def, dict):
                expected_type = prop_def.get("type")
                if expected_type == "integer" and isinstance(val, str) and val.isdigit():
                    sanitized[key] = int(val)
                elif expected_type == "number" and isinstance(val, str):
                    try:
                        sanitized[key] = float(val)
                    except ValueError:
                        pass
                elif expected_type == "boolean" and isinstance(val, str):
                    sanitized[key] = val.lower() in ("true", "1", "yes")

        return sanitized


    async def _execute_with_logging(self, name: str, arguments: Dict[str, Any], timeout: float, context: Optional[Dict[str, Any]]) -> MCPToolResult:
        from app.core.database import get_session_context
        from app.models.mcp_tool import McpTool, ToolExecution
        from sqlalchemy import select
        import traceback
        
        exec_id = str(uuid.uuid4())
        start_time = time.time()
        
        # Get context
        from app.mcp.core.context import current_tool_context
        exec_context = current_tool_context.get()
        c_user = str(exec_context.user_id) if exec_context else (str(context.get("user_id")) if (context and context.get("user_id")) else None)
        c_farm = str(exec_context.active_farm_id) if (exec_context and exec_context.active_farm_id) else (str(context.get("farm_id")) if (context and context.get("farm_id")) else None)
        
        try:
            import os
            if os.environ.get("SKIP_DB_LOGGING") == "1":
                return await self._execute_internal(name, arguments, timeout, context, exec_context)

            async with asyncio.timeout(0.5):
                async with get_session_context() as db:
                    # Check DB status
                    stmt = select(McpTool).where(McpTool.name == name)
                    db_tool = (await db.execute(stmt)).scalar_one_or_none()
                    if db_tool and not db_tool.enabled:
                        return MCPToolResult.error(f"Công cụ '{name}' đã bị vô hiệu hóa.")
                    
                    tool_id = str(db_tool.id) if db_tool else None
                    
                    # Redact sensitive arguments
                    safe_args = self._redact_sensitive(arguments)
                    
                    # Log pending execution
                    execution = ToolExecution(
                        execution_id=exec_id,
                        tool_id=tool_id,
                        tool_name=name,
                        status="RUNNING",
                        started_at=start_time,
                        input_data=safe_args,
                        user_id=c_user,
                        farm_id=c_farm
                    )
                    db.add(execution)
                    await db.commit()
                    
                    # Execute
                    try:
                        result = await self._execute_internal(name, arguments, timeout, context, exec_context)
                        
                        # Update success
                        execution.status = "SUCCESS" if not result.isError else "FAILED"
                        execution.completed_at = time.time()
                        execution.duration_ms = int((execution.completed_at - start_time) * 1000)
                        
                        # Extract text for logging output
                        out_text = "\n".join([item.get("text", "") for item in result.content if item.get("type") == "text"])
                        if len(out_text) > 2000:
                            out_text = out_text[:2000] + "...(truncated)"
                        execution.output_data = {"result": out_text}
                        
                        if result.isError:
                            execution.error_message = out_text
                            
                    except asyncio.TimeoutError:
                        execution.status = "TIMEOUT"
                        execution.completed_at = time.time()
                        execution.duration_ms = int((execution.completed_at - start_time) * 1000)
                        execution.error_message = f"Timeout ({timeout}s)"
                        result = MCPToolResult.error(f"Lỗi: Quá thời gian thực thi ({timeout}s) cho công cụ '{name}'.")
                        
                    except Exception as e:
                        execution.status = "FAILED"
                        execution.completed_at = time.time()
                        execution.duration_ms = int((execution.completed_at - start_time) * 1000)
                        execution.error_message = str(e)
                        logger.error(f"Execution error for {name}: {traceback.format_exc()}")
                        result = MCPToolResult.error(f"Lỗi thực thi công cụ '{name}': {str(e)}")
                        
                    finally:
                        db.add(execution)
                        await db.commit()
                        
                    return result
        except Exception as db_err:
            logger.warning(f"Database logging unavailable for tool '{name}' ({db_err}); executing directly.")
            try:
                return await self._execute_internal(name, arguments, timeout, context, exec_context)
            except Exception as inner_err:
                return MCPToolResult.error(f"Lỗi thực thi công cụ '{name}': {str(inner_err)}")

    def _redact_sensitive(self, args: Any) -> Any:
        """Redact sensitive keys from tool arguments."""
        sensitive = {"password", "token", "access_token", "refresh_token", "api_key", "apikey", "authorization", "secret", "client_secret"}
        
        if isinstance(args, dict):
            safe_args = {}
            for k, v in args.items():
                if str(k).lower() in sensitive:
                    safe_args[k] = "***REDACTED***"
                else:
                    safe_args[k] = self._redact_sensitive(v)
            return safe_args
        elif isinstance(args, list):
            return [self._redact_sensitive(item) for item in args]
        else:
            return args

    async def execute(
        self,
        name: str,
        arguments: Dict[str, Any],
        timeout: float = DEFAULT_TOOL_TIMEOUT_SECONDS,
        context: Optional[Dict[str, Any]] = None,
    ) -> MCPToolResult:
        """Wrapper for execute that calls _execute_with_logging."""
        return await self._execute_with_logging(name, arguments, timeout, context)

    async def _execute_internal(
        self,
        name: str,
        arguments: Dict[str, Any],
        timeout: float,
        context: Optional[Dict[str, Any]],
        exec_context: Any,
    ) -> MCPToolResult:
        original_name = name
        # Resolve alias to canonical name
        name = self.resolve_name(name)
        
        # We need the db_tool to know if it's INTERNAL or EXTERNAL
        from app.core.database import get_session_context
        from app.models.mcp_tool import McpTool
        from sqlalchemy import select
        
        db_tool = None
        try:
            async with asyncio.timeout(0.5):
                async with get_session_context() as db:
                    normalized_kebab = name.replace("_", "-") if name.startswith("notion_") else name
                    normalized_snake = name.replace("-", "_") if name.startswith("notion-") else name
                    stmt = select(McpTool).where(
                        (McpTool.name == name) |
                        (McpTool.name == normalized_snake) |
                        (McpTool.remote_tool_name == name) |
                        (McpTool.remote_tool_name == normalized_kebab)
                    )
                    db_tool = (await db.execute(stmt)).scalars().first()
        except Exception as e:
            logger.warning(f"Database lookup failed for tool '{name}': {e}; falling back to internal handler.")
            db_tool = None

        if db_tool and db_tool.source_type == "EXTERNAL":
            return await self._execute_external(db_tool, arguments, timeout, context, exec_context, requested_name=original_name)

        if not db_tool and (name.startswith("notion-") or name.startswith("notion_")):
            # Dynamically instantiate tool descriptor for Notion tools
            from app.models.mcp_tool import McpTool
            remote_name = name.replace("_", "-") if name.startswith("notion_") else name
            dynamic_tool = McpTool(name=name, remote_tool_name=remote_name, server_id="notion", source_type="EXTERNAL")
            return await self._execute_external(dynamic_tool, arguments, timeout, context, exec_context, requested_name=original_name)

        # Internal execution flow
        handler = self._handlers.get(name)
        tool = self._tools.get(name)

        if handler is None or tool is None:
            for k in self._tools.keys():
                if k.replace(".", "_").replace("-", "_") == name:
                    handler = self._handlers.get(k)
                    tool = self._tools.get(k)
                    name = k
                    break

        if handler is None or tool is None:
            # Fuzzy matching: suggest similar tool names
            suggestions = self._find_similar_tools(name)
            if suggestions:
                suggestion_text = ", ".join([f"'{s}'" for s in suggestions[:3]])
                return MCPToolResult.error(
                    f"Không tìm thấy công cụ '{name}'. "
                    f"Có phải bạn muốn dùng: {suggestion_text}?"
                )
            if not db_tool:
                available = list(self._tools.keys())
                return MCPToolResult.error(
                    f"Không tìm thấy công cụ '{name}'. Danh sách công cụ khả dụng: {', '.join(available)}"
                )
            return MCPToolResult.error(f"Không tìm thấy cấu hình công cụ '{name}' trong cơ sở dữ liệu.")

        # Validate Permissions and Identity Context
        if not exec_context:
            return MCPToolResult.error("Security Error: ToolExecutionContext is missing. Cannot execute tool.")
        if tool.required_permission and tool.required_permission not in exec_context.permissions:
            return MCPToolResult.error(f"Authorization Error: User lacks permission '{tool.required_permission}' to execute tool '{name}'.")

        # Validate and sanitize inputs
        try:
            sanitized_args = self._validate_and_sanitize(tool, arguments)
        except ValueError as ve:
            return MCPToolResult.error(str(ve))

        # Inject context if the handler expects it, and strip unexpected kwargs if handler lacks **kwargs
        import inspect
        sig = inspect.signature(handler)
        if "context" in sig.parameters and context is not None:
            sanitized_args["context"] = context

        has_var_kw = any(
            p.kind == inspect.Parameter.VAR_KEYWORD for p in sig.parameters.values()
        )
        if not has_var_kw:
            unexpected_keys = [k for k in sanitized_args if k not in sig.parameters]
            if unexpected_keys:
                logger.debug(
                    "Stripping unexpected arguments %s before invoking '%s'",
                    unexpected_keys,
                    name,
                )
                sanitized_args = {k: v for k, v in sanitized_args.items() if k in sig.parameters}

        # Pre-Confirmation Agronomic Safety Interlock check for hardware actuation (device.control)
        # Ensures unsafe commands (e.g. soil_moisture >= 38%, forecast_rain >= 15mm, duration > 60m)
        # are blocked IMMEDIATELY before generating a HITL confirmation dialog.
        if name == "device.control":
            from app.guardrails.iot_safety_interlock import IoTSafetyInterlock
            action_norm = str(sanitized_args.get("action") or "").strip().lower()
            is_turning_on = action_norm in ("on", "start", "bật", "mở", "turn_on", "turn-on", "activate", "open")
            dur_val = sanitized_args.get("duration_minutes")
            if dur_val is not None:
                try:
                    if float(dur_val) <= 0 or float(dur_val) > IoTSafetyInterlock.MAX_PUMP_RUNTIME_MINUTES:
                        return MCPToolResult.error(
                            f"KHÓA AN TOÀN NÔNG HỌC (MAX_DURATION_EXCEEDED): Thời lượng yêu cầu ({dur_val} phút) "
                            f"vượt quá giới hạn an toàn tối đa ({IoTSafetyInterlock.MAX_PUMP_RUNTIME_MINUTES} phút)."
                        )
                except (ValueError, TypeError):
                    return MCPToolResult.error(f"KHÓA AN TOÀN: Thời lượng tưới không hợp lệ ({dur_val}).")

            eval_pre = IoTSafetyInterlock.evaluate_control_request(
                device_id=str(sanitized_args.get("device_id") or "unknown"),
                device_type="pump",
                action="on" if is_turning_on else "off",
                soil_moisture_pct=sanitized_args.get("soil_moisture_pct"),
                forecast_rain_mm=sanitized_args.get("forecast_rain_mm"),
                user_role=str(exec_context.user_role) if exec_context else "VIEWER",
                is_confirmed=True,
            )
            if not eval_pre.get("allowed", False):
                return MCPToolResult.error(
                    f"{eval_pre.get('status', 'BLOCKED_INTERLOCK')}: {eval_pre.get('reason', 'Blocked by safety interlock')} "
                    f"[interlocks={eval_pre.get('interlocks_triggered', [])}]"
                )

        # Check confirmation if required (Interceptor Pattern)
        if tool.requires_confirmation:
            if not context or not context.get("is_confirmed"):
                from app.core.action_confirmation import (
                    create_pending_action,
                    get_pending_action,
                    classify_risk_level,
                    generate_action_explanation,
                )
                
                c_user = str(exec_context.user_id) if exec_context else None
                c_farm = str(exec_context.active_farm_id) if exec_context and exec_context.active_farm_id else None
                c_session = str(exec_context.conversation_id) if exec_context else None
                risk = classify_risk_level(name, sanitized_args)
                target_str = str(sanitized_args.get("device_id") or sanitized_args.get("target") or f"Thiết bị trạm nông nghiệp (Farm {c_farm or 'nội bộ'})")
                reason_str = f"Thao tác '{name}' có thể thay đổi trạng thái hoạt động của thiết bị/hệ thống."
                impact_str = f"Phát lệnh điều khiển tới {target_str}. Có thể tiêu thụ điện hoặc nguồn nước."
                explanation_obj = generate_action_explanation(name, sanitized_args, risk, target_str)
                
                action_id = create_pending_action(
                    tool_name=name,
                    arguments=sanitized_args,
                    user_id=c_user,
                    farm_id=c_farm,
                    session_id=c_session,
                    risk_level=risk,
                    target=target_str,
                    reason=reason_str,
                    impact=impact_str,
                    explanation=explanation_obj,
                )
                return MCPToolResult.json_result({
                    "status": "pending_confirmation",
                    "type": "action_confirmation",
                    "action_id": action_id,
                    "tool": name,
                    "arguments": sanitized_args,
                    "risk_level": risk,
                    "target": target_str,
                    "reason": reason_str,
                    "impact": impact_str,
                    "explanation": explanation_obj,
                    "message": "Hành động này cần được xác nhận trước khi thực hiện."
                })

        # Execute with timeout guardrail
        result = await asyncio.wait_for(
            handler(**sanitized_args),
            timeout=timeout,
        )

        if isinstance(result, MCPToolResult):
            return result
        return MCPToolResult.json_result(result)

    async def _execute_external(
        self,
        db_tool: Any, # McpTool
        arguments: Dict[str, Any],
        timeout: float,
        context: Optional[Dict[str, Any]],
        exec_context: Any,
        requested_name: Optional[str] = None,
    ) -> MCPToolResult:
        """Execute an external tool via McpClientManager or NotionMcpClient."""
        from app.mcp.core.client_manager import mcp_client_manager
        
        if not db_tool.server_id or not db_tool.remote_tool_name:
            return MCPToolResult.error(f"Công cụ ngoại vi '{db_tool.name}' thiếu cấu hình server_id hoặc remote_tool_name.")

        # Handle deprecated Notion tool migration
        if (
            (requested_name and requested_name in ("notion-query-database-view", "notion_query_database_view"))
            or db_tool.remote_tool_name in ("notion-query-database-view", "notion_query_database_view")
        ):
            logger.warning(
                f"Tool '{requested_name or db_tool.remote_tool_name}' is DEPRECATED by Notion. "
                "Migrating execution to 'notion-query-data-sources' with mode='view'."
            )
            db_tool.remote_tool_name = "notion-query-data-sources"
            if "mode" not in arguments:
                arguments["mode"] = "view"

        # Safety Interlock for Mutating & Destructive Notion Tools
        NOTION_DESTRUCTIVE_TOOLS = {
            "notion-delete-pages", "notion-delete-databases", "notion-delete-comment",
            "notion-calendar-cancel-events", "notion-stop-session",
            "notion-update-data-source", "notion-update-enabled-skills"
        }
        NOTION_MUTATING_TOOLS = {
            "notion-create-pages", "notion-update-page", "notion-create-comment",
            "notion-update-comment", "notion-create-database", "notion-create-view",
            "notion-update-view", "notion-move-pages", "notion-create-folder",
            "notion-update-folder", "notion-calendar-create-events",
            "notion-calendar-update-events", "notion-spawn-session",
            "notion-send-message-to-session", "notion-upload-skill",
            "notion-convert-page-to-skill", "notion-create-attachment",
            "notion-create-file-upload", "notion-restore-pages"
        }

        norm_remote = (db_tool.remote_tool_name or "").replace("_", "-")
        is_destructive = norm_remote in NOTION_DESTRUCTIVE_TOOLS
        is_mutating = is_destructive or (norm_remote in NOTION_MUTATING_TOOLS)

        if is_mutating:
            is_confirmed = bool(context and (context.get("is_confirmed") or context.get("confirmed")))
            if not is_confirmed:
                from app.core.action_confirmation import (
                    create_pending_action,
                    classify_risk_level,
                    generate_action_explanation,
                )
                c_user = str(exec_context.user_id) if exec_context else None
                c_farm = str(exec_context.active_farm_id) if exec_context and exec_context.active_farm_id else None
                c_session = str(exec_context.conversation_id) if exec_context else None
                risk = "L2" if is_destructive else classify_risk_level(db_tool.name, arguments)
                target_str = "Không gian làm việc Notion (Notion Workspace)"
                if is_destructive:
                    reason_str = f"Thao tác nguy hiểm Notion '{db_tool.remote_tool_name}' có thể xóa dữ liệu vĩnh viễn hoặc dừng tiến trình."
                    impact_str = "Dữ liệu hoặc lịch trình, cấu hình trên Notion có thể bị xóa hoặc thay đổi không thể hoàn tác trực tiếp."
                    confirm_msg = f"CẢNH BÁO: Thao tác xóa/hủy Notion '{db_tool.remote_tool_name}' có tính chất phá hủy dữ liệu. Bạn có chắc chắn muốn xác nhận thực thi không?"
                else:
                    reason_str = f"Thao tác ghi Notion '{db_tool.remote_tool_name}' có thể tạo mới hoặc sửa đổi tài liệu/trang."
                    impact_str = "Thay đổi cấu trúc hoặc nội dung trong cơ sở dữ liệu Notion của người dùng."
                    confirm_msg = f"Thao tác ghi Notion '{db_tool.remote_tool_name}' có thể thay đổi dữ liệu trang. Bạn có chắc chắn muốn xác nhận thực thi không?"

                tool_display_name = requested_name or db_tool.name
                explanation_obj = generate_action_explanation(tool_display_name, arguments, risk, target_str)
                action_id = create_pending_action(
                    tool_name=tool_display_name,
                    arguments=arguments,
                    user_id=c_user,
                    farm_id=c_farm,
                    session_id=c_session,
                    risk_level=risk,
                    target=target_str,
                    reason=reason_str,
                    impact=impact_str,
                    explanation=explanation_obj,
                )
                return MCPToolResult.json_result({
                    "status": "pending_confirmation",
                    "type": "action_confirmation",
                    "action_id": action_id,
                    "tool": tool_display_name,
                    "arguments": arguments,
                    "risk_level": risk,
                    "target": target_str,
                    "reason": reason_str,
                    "impact": impact_str,
                    "explanation": explanation_obj,
                    "message": confirm_msg,
                })

        # Validate schema requirements for external tools after passing safety confirmation
        schema = db_tool.input_schema or {}
        if isinstance(schema, dict):
            required_fields = schema.get("required", []) or []
            missing = [f for f in required_fields if f not in arguments or arguments[f] is None]
            if missing:
                return MCPToolResult.error(
                    f"Thiếu tham số bắt buộc cho công cụ '{db_tool.name}': {', '.join(missing)}. "
                    f"Các tham số khả dụng: {list((schema.get('properties') or {}).keys())}"
                )

        # Notion-specific per-user execution
        if db_tool.remote_tool_name.startswith("notion-") or db_tool.server_id == "notion":
            from app.core.database import get_session_context
            from app.services.notion_oauth_service import NotionOAuthService
            from app.mcp.client.notion_client import NotionMcpClient
            
            effective_user_id = exec_context.user_id if (exec_context and exec_context.user_id) else (context.get("user_id") if context else None)
            if not effective_user_id:
                return MCPToolResult.error("Yêu cầu ngữ cảnh người dùng (user_id) để truy xuất dữ liệu Notion Workspace cá nhân.")

            async with get_session_context() as db:
                oauth_svc = NotionOAuthService(db)
                token = await oauth_svc.get_valid_access_token(effective_user_id)
                if not token:
                    return MCPToolResult.error(
                        "Chưa kết nối tài khoản Notion hoặc token đã hết hạn. "
                        "Vui lòng vào Quản lý MCP > Kết nối Notion để cấp quyền truy cập."
                    )
                
                notion_client = NotionMcpClient(access_token=token, timeout=timeout)
                try:
                    res = await notion_client.call_tool(db_tool.remote_tool_name, arguments, timeout=timeout)
                    contents = []
                    for c in res.content:
                        if getattr(c, "type", "") == "text":
                            contents.append({"type": "text", "text": c.text})
                    return MCPToolResult(content=contents, isError=res.isError)
                except Exception as e:
                    logger.error(f"Notion tool execution failed for {db_tool.remote_tool_name}: {e}")
                    return MCPToolResult.error(f"Lỗi thực thi công cụ Notion: {str(e)}")
                finally:
                    await notion_client.disconnect()
        # Google Drive-specific per-user execution
        if (
            db_tool.server_id == "google_drive"
            or db_tool.name.startswith("gdrive-")
            or db_tool.remote_tool_name in (
                "search_files", "read_file_content", "get_file_metadata",
                "list_folders", "create_file", "update_file", "copy_file", "list_comments"
            )
        ):
            is_mutating_gdrive = db_tool.remote_tool_name in ("create_file", "update_file", "copy_file")
            if is_mutating_gdrive and (not context or not context.get("is_confirmed")):
                from app.core.action_confirmation import (
                    create_pending_action,
                    classify_risk_level,
                    generate_action_explanation,
                )
                c_user = str(exec_context.user_id) if exec_context else None
                c_farm = str(exec_context.active_farm_id) if exec_context and exec_context.active_farm_id else None
                c_session = str(exec_context.conversation_id) if exec_context else None
                risk = classify_risk_level(db_tool.name, arguments)
                target_str = "Google Drive (Tài khoản Google liên kết)"
                reason_str = f"Thao tác ghi Google Drive '{db_tool.remote_tool_name}' có thể tạo mới hoặc cập nhật tập tin."
                impact_str = "Tạo mới hoặc sửa đổi nội dung tệp tin trong Google Drive của người dùng."
                explanation_obj = generate_action_explanation(db_tool.name, arguments, risk, target_str)
                action_id = create_pending_action(
                    tool_name=db_tool.name,
                    arguments=arguments,
                    user_id=c_user,
                    farm_id=c_farm,
                    session_id=c_session,
                    risk_level=risk,
                    target=target_str,
                    reason=reason_str,
                    impact=impact_str,
                    explanation=explanation_obj,
                )
                return MCPToolResult.json_result({
                    "status": "pending_confirmation",
                    "type": "action_confirmation",
                    "action_id": action_id,
                    "tool": db_tool.name,
                    "arguments": arguments,
                    "risk_level": risk,
                    "target": target_str,
                    "reason": reason_str,
                    "impact": impact_str,
                    "explanation": explanation_obj,
                    "message": f"Thao tác ghi Google Drive '{db_tool.remote_tool_name}' có thể tạo hoặc sửa đổi tài liệu. Bạn có chắc chắn muốn xác nhận thực thi không?"
                })

            if not exec_context or not exec_context.user_id:
                return MCPToolResult.error("Yêu cầu ngữ cảnh người dùng (user_id) để truy xuất dữ liệu Google Drive cá nhân.")

            from app.core.database import get_session_context
            from app.services.google_oauth_service import GoogleOAuthService
            from app.mcp.client.google_drive_client import GoogleDriveMcpClient

            async with get_session_context() as db:
                oauth_svc = GoogleOAuthService(db)
                token = await oauth_svc.get_valid_access_token(exec_context.user_id, service="drive")
                if not token:
                    return MCPToolResult.error(
                        "Chưa kết nối tài khoản Google Drive MCP hoặc token đã hết hạn. "
                        "Vui lòng vào Quản lý MCP > Kết nối Google Drive để cấp quyền truy cập."
                    )

                drive_client = GoogleDriveMcpClient(timeout=timeout)
                try:
                    res = await drive_client.call_tool(db_tool.remote_tool_name, arguments, token=token)
                    contents = []
                    for c in getattr(res, "content", []):
                        if getattr(c, "type", "") == "text":
                            contents.append({"type": "text", "text": c.text})
                    return MCPToolResult(content=contents, isError=getattr(res, "isError", False))
                except PermissionError as pe:
                    return MCPToolResult.error(f"Google Drive MCP Developer Preview Required (HTTP 403): {str(pe)}")
                except Exception as e:
                    logger.error(f"Google Drive tool execution failed for {db_tool.remote_tool_name}: {e}")
                    return MCPToolResult.error(f"Lỗi thực thi công cụ Google Drive: {str(e)}")

        # Generic External Tool execution
        try:
            result = await mcp_client_manager.call_tool(
                server_id=db_tool.server_id,
                tool_name=db_tool.remote_tool_name,
                arguments=arguments,
                timeout=timeout
            )
            
            contents = []
            for c in result.content:
                if c.type == "text":
                    contents.append({"type": "text", "text": c.text})
                
            return MCPToolResult(
                content=contents,
                isError=result.isError
            )
            
        except ValueError as e:
            return MCPToolResult.error(str(e))
        except Exception as e:
            logger.error(f"External tool execution failed for {db_tool.name}: {e}")
            return MCPToolResult.error(f"Lỗi thực thi công cụ ngoại vi: {str(e)}")

    async def confirm_and_execute(self, action_id: str, action: str, reason: Optional[str] = None) -> MCPToolResult:
        """Handle confirmation lifecycle and execute if valid."""
        from app.core.action_confirmation import get_pending_action, update_action_status, decline_pending_action
        from app.mcp.core.context import current_tool_context
        
        ctx = current_tool_context.get()
        if not ctx:
            return MCPToolResult.error("Security Error: ToolExecutionContext is missing.")
            
        pending = get_pending_action(action_id)
        if not pending:
            return MCPToolResult.error("Action not found or expired.")
            
        if pending.status != "PENDING":
            return MCPToolResult.error(f"Action cannot be processed because its status is {pending.status}.")
            
        if pending.user_id != str(ctx.user_id):
            return MCPToolResult.error("Authorization Error: Only the user who initiated the action can confirm it.")
            
        if action in ("cancel", "reject", "decline"):
            decline_pending_action(action_id, str(ctx.user_id), reason or "Người dùng từ chối thao tác.")
            return MCPToolResult.json_result({
                "status": "declined",
                "action_id": action_id,
                "reason": reason or "Người dùng từ chối thao tác."
            })
            
        if action == "confirm":
            # Check if permission or farm scope was revoked before confirm
            tool = self._tools.get(pending.tool_name)
            if not tool:
                return MCPToolResult.error("Tool no longer exists.")
                
            if tool.required_permission and tool.required_permission not in ctx.permissions:
                return MCPToolResult.error("Authorization Error: Permission revoked before confirmation.")
                
            # If the tool has farm_id, we need to enforce farm scope. 
            # We already know the context is active, so execute will check it again.
            
            # Atomic transition to prevent duplicate execution
            if not update_action_status(action_id, "EXECUTING"):
                return MCPToolResult.error("Action is already being executed or no longer pending.")
                
            # Actually execute the tool, passing is_confirmed=True so it bypasses interception
            try:
                result = await self.execute(
                    name=pending.tool_name,
                    arguments=pending.arguments,
                    context={"is_confirmed": True, "action_id": action_id}
                )
                if result.isError:
                    update_action_status(action_id, "FAILED")
                else:
                    update_action_status(action_id, "EXECUTED")
                return result
            except Exception as e:
                update_action_status(action_id, "FAILED")
                return MCPToolResult.error(f"Execution failed: {str(e)}")
                
        return MCPToolResult.error("Invalid action.")

    def has_tool(self, name: str) -> bool:
        """Check if a tool is registered (including aliases)."""
        return self.resolve_name(name) in self._tools

    def _find_similar_tools(self, name: str, max_suggestions: int = 3) -> list:
        """Find tools with similar names using prefix match and substring similarity.
        Helps when LLM misspells tool names (e.g., 'weather.current' → 'weather.get_current')."""
        if not name:
            return []

        name_lower = name.lower().strip()
        name_parts = name_lower.replace(".", " ").replace("_", " ").split()
        scored: list = []

        for tool_name in self._tools:
            tool_lower = tool_name.lower()
            tool_parts = tool_lower.replace(".", " ").replace("_", " ").split()
            score = 0

            # Exact prefix match (e.g., "weather" matches "weather.get_current")
            if tool_lower.startswith(name_lower.split(".")[0]):
                score += 3

            # Substring match (e.g., "current" in "weather.get_current")
            for part in name_parts:
                if part in tool_lower:
                    score += 2

            # Shared word parts
            shared = set(name_parts) & set(tool_parts)
            score += len(shared)

            if score > 0:
                scored.append((tool_name, score))

        # Sort by score descending, return top N
        scored.sort(key=lambda x: x[1], reverse=True)
        return [name for name, _ in scored[:max_suggestions]]

    @property
    def count(self) -> int:
        return len(self._tools)


# Global tool registry
tool_registry = ToolRegistry()

def load_dynamic_tools() -> None:
    """Load all dynamically generated tools."""
    import os
    import importlib.util
    import sys

    base_dir = os.path.dirname(os.path.dirname(__file__))
    dynamic_dir = os.path.join(base_dir, "tools", "dynamic_tools")
    
    if not os.path.exists(dynamic_dir):
        return
        
    for filename in os.listdir(dynamic_dir):
        if filename.endswith(".py") and not filename.startswith("__"):
            file_path = os.path.join(dynamic_dir, filename)
            module_name = f"dynamic_tools.{filename[:-3]}"
            
            try:
                spec = importlib.util.spec_from_file_location(module_name, file_path)
                if spec and spec.loader:
                    module = importlib.util.module_from_spec(spec)
                    sys.modules[module_name] = module
                    spec.loader.exec_module(module)
                    if hasattr(module, "register_dynamic_tool"):
                        module.register_dynamic_tool()
                        logger.info(f"Loaded dynamic tool from {filename}")
            except Exception as e:
                logger.error(f"Failed to load dynamic tool {filename}: {e}")

