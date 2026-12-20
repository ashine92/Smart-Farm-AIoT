"""
MCP Tool registry for managing and executing tools.
"""

import asyncio
import json
import logging
from typing import Any, Callable, Coroutine, Dict, List, Optional

import time
import uuid

from app.mcp.core.types import MCPTool, MCPToolResult, ToolInputSchema

logger = logging.getLogger(__name__)

ToolHandler = Callable[..., Coroutine[Any, Any, MCPToolResult]]
DEFAULT_TOOL_TIMEOUT_SECONDS = 30.0


DEFAULT_OPERATION_KINDS: Dict[str, str] = {
    "farm.list": "farm_lookup",
    "farm.get": "farm_profile",
    "farm_location_get": "farm_profile",
    "farm_location_update": "farm_location_update",
    "device.control": "pump_control",
    "pump.get_history": "history_read",
    "irrigation.analyze_need": "irrigation_analysis",
    "database.query_sensors": "sensor_read",
    "database.get_alarms": "alarm_read",
    "database.get_devices": "device_inventory",
    "weather.get_current": "weather_current",
    "weather.get_forecast": "weather_forecast",
    "document.get": "document_read",
    "document.get_chunks": "document_read",
    "knowledge.search": "document_lookup",
    "toc.query": "document_toc",
    "vietgap.create_draft": "draft_create",
    "vietgap.confirm_record": "record_confirm",
    "vietgap.get_form": "record_form",
    "vietgap.check_completeness": "record_completeness",
    "report.generate": "report_create",
    "filesystem.write_report": "report_create",
    "notification.send": "email_send",
    "notification.list": "notification_list",
    "notification.mark_read": "notification_mark_read",
    "user.list": "user_list",
    "user.get": "user_detail",
}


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
        operation_kind: Optional[str] = None,
    ) -> None:
        """Register a new tool with optional canonical aliases, search metadata, and risk policy."""
        from app.mcp.core.types import RiskLevel
        parsed_risk = risk_level if isinstance(risk_level, RiskLevel) else RiskLevel(str(risk_level))
        resolved_op_kind = operation_kind if operation_kind is not None else DEFAULT_OPERATION_KINDS.get(name)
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
            operation_kind=resolved_op_kind,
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
        """Resolve alias or external naming variant to canonical tool name."""
        resolved = self.DEPRECATED_NOTION_MAPPINGS.get(name, name)
        if resolved in self._aliases:
            return self._aliases[resolved]
        if resolved in self._tools:
            return resolved
        from app.mcp.core.catalog import normalize_external_or_internal_name
        norm = normalize_external_or_internal_name(resolved)
        return self._aliases.get(norm, norm)

    def get_tool(self, name: str) -> Optional[MCPTool]:
        """Get a tool definition by name or alias."""
        canonical = self.resolve_name(name)
        return self._tools.get(canonical)

    def list_tools(self) -> List[MCPTool]:
        """List all registered internal tools."""
        return list(self._tools.values())

    async def get_catalog_snapshot(self, context: Any = None):
        """Return full UnifiedToolCatalog snapshot distinguishing DB, enabled, visible, and usable tools."""
        from app.mcp.core.catalog import unified_tool_catalog
        from app.mcp.core.context import current_tool_context
        eff_ctx = context if context is not None else current_tool_context.get()
        return await unified_tool_catalog.build_snapshot(context=eff_ctx, registry=self)

    async def get_active_tools(self, context: Any = None) -> List[MCPTool]:
        """Get unified Internal + External tools that are enabled, permitted, and connected."""
        try:
            snapshot = await self.get_catalog_snapshot(context=context)
            return snapshot.get_usable_tools(include_system_search=False)
        except Exception as e:
            logger.error(f"Error building unified active tool catalog: {e}")
            return []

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
        
        name = self.resolve_name(name)
        exec_id = str(uuid.uuid4())
        start_time = time.time()
        
        # Get context
        from app.mcp.core.context import current_tool_context
        exec_context = current_tool_context.get()
        c_user = str(exec_context.user_id) if exec_context else (str(context.get("user_id")) if (context and context.get("user_id")) else None)
        c_farm = str(exec_context.active_farm_id) if (exec_context and exec_context.active_farm_id) else (str(context.get("farm_id")) if (context and context.get("farm_id")) else None)
        
        import os
        from app.citations.provenance import begin as begin_provenance, capture as provenance_capture, finish as finish_provenance
        from app.core.turn_trace import handler_span
        from app.mcp.core.context import current_tool_call_id

        async def _run_tracked() -> MCPToolResult:
            active_prov, cap_tok = begin_provenance(name, arguments or {}, exec_context, current_tool_call_id.get())
            res: Optional[MCPToolResult] = None
            was_cancelled = False
            try:
                async with handler_span(name):
                    res = await self._execute_internal(name, arguments, timeout, context, exec_context)
                return res
            except asyncio.CancelledError:
                was_cancelled = True
                res = MCPToolResult.json_result({"status": "cancelled"})
                raise
            except (asyncio.TimeoutError, TimeoutError):
                res = MCPToolResult.error(f"Lỗi: Quá thời gian thực thi ({timeout}s) cho công cụ '{name}'.")
                raise
            except Exception as exc_inner:
                err_detail_inner = str(exc_inner).strip() or type(exc_inner).__name__
                res = MCPToolResult.error(f"Lỗi thực thi công cụ '{name}': {err_detail_inner}")
                raise
            finally:
                try:
                    if res is not None:
                        if active_prov.get("_effective_args"):
                            active_prov["args"] = active_prov.pop("_effective_args")
                        finish_provenance(active_prov, res)
                except Exception as prov_err:
                    logger.warning("Provenance finalization warning for %s: %s", name, prov_err)
                    if res is not None and res.provenance is None:
                        res.provenance = {
                            "tool": name,
                            "status": "error" if res.isError else "returned",
                            "data_sources": [],
                            "references": [],
                            "warnings": [],
                            "missing": ["Không thể tổng hợp đầy đủ biên nhận nguồn dữ liệu."],
                        }
                try:
                    if res is not None:
                        from app.core.public_data import redact
                        res.content = redact(res.content)
                        res.provenance = redact(res.provenance) or {}
                finally:
                    provenance_capture.reset(cap_tok)

        if os.environ.get("SKIP_DB_LOGGING") == "1":
            try:
                return await asyncio.wait_for(_run_tracked(), timeout=timeout)
            except asyncio.CancelledError:
                raise
            except (asyncio.TimeoutError, TimeoutError):
                err_res = MCPToolResult.error(f"Lỗi: Quá thời gian thực thi ({timeout}s) cho công cụ '{name}'.")
                active_p, tok_p = begin_provenance(name, arguments or {}, exec_context, current_tool_call_id.get())
                try:
                    finish_provenance(active_p, err_res, tool=self._tools.get(name))
                finally:
                    provenance_capture.reset(tok_p)
                return err_res
            except Exception as e:
                err_detail = str(e).strip() or type(e).__name__
                err_res = MCPToolResult.error(f"Lỗi thực thi công cụ '{name}': {err_detail}")
                active_p, tok_p = begin_provenance(name, arguments or {}, exec_context, current_tool_call_id.get())
                try:
                    finish_provenance(active_p, err_res, tool=self._tools.get(name))
                finally:
                    provenance_capture.reset(tok_p)
                return err_res

        safe_args = self._redact_sensitive(arguments)
        tool_id = None
        blocked_message = None
        conversation_id = getattr(exec_context, "conversation_id", None)

        # Verify configuration separately from audit writes: audit failure must not bypass a disabled tool.
        try:
            async with asyncio.timeout(3):
                async with get_session_context() as db:
                    stmt = select(McpTool).where(McpTool.name == name)
                    db_tool = (await db.execute(stmt)).scalar_one_or_none()
                    if db_tool and not db_tool.enabled:
                        blocked_message = f"Công cụ '{name}' đã bị vô hiệu hóa."
                    tool_id = db_tool.id if db_tool else None
        except Exception as db_err:
            blocked_message = f"Không thể xác minh trạng thái công cụ '{name}'. Vui lòng thử lại."
            logger.error("Tool configuration lookup failed for %s: %s", name, db_err)

        async def write_audit(status, **fields):
            async with asyncio.timeout(3):
                async with get_session_context() as db:
                    existing = (await db.execute(select(ToolExecution).where(
                        ToolExecution.execution_id == exec_id
                    ))).scalar_one_or_none()
                    if existing is None:
                        existing = ToolExecution(
                            execution_id=exec_id, tool_id=tool_id, tool_name=name,
                            started_at=start_time, input_data=safe_args,
                            user_id=c_user, farm_id=c_farm, conversation_id=conversation_id,
                            status=status,
                        )
                        db.add(existing)
                    existing.status = status
                    for key, value in fields.items():
                        setattr(existing, key, value)
                    await db.commit()

        try:
            await write_audit("RUNNING")
        except Exception as db_err:
            logger.warning("Initial audit write failed for %s; will retry with final result: %s", name, db_err)

        # 2. Execute tool ONCE outside the 0.5s DB timeout
        exec_status = "SUCCESS"
        out_text = ""
        err_message: Optional[str] = None
        cancelled = False
        try:
            if blocked_message:
                result = MCPToolResult.error(blocked_message)
                active_p, tok_p = begin_provenance(name, arguments or {}, exec_context, current_tool_call_id.get())
                try:
                    finish_provenance(active_p, result, tool=self._tools.get(name))
                finally:
                    provenance_capture.reset(tok_p)
            else:
                result = await asyncio.wait_for(
                    _run_tracked(), timeout=timeout
                )
            exec_status = "SUCCESS" if not result.isError else "FAILED"
            out_text = "\n".join(
                [item.get("text", "") for item in result.content if isinstance(item, dict) and item.get("type") == "text"]
            )
            try:
                out_text = json.dumps(self._redact_sensitive(json.loads(out_text)), ensure_ascii=False)
            except (ValueError, TypeError):
                pass
            if len(out_text) > 2000:
                out_text = out_text[:2000] + "...(truncated)"
            if result.isError:
                err_message = out_text
        except (asyncio.TimeoutError, TimeoutError):
            exec_status = "TIMEOUT"
            err_message = f"Timeout ({timeout}s)"
            result = MCPToolResult.error(f"Lỗi: Quá thời gian thực thi ({timeout}s) cho công cụ '{name}'.")
            active_p, tok_p = begin_provenance(name, arguments or {}, exec_context, current_tool_call_id.get())
            try:
                finish_provenance(active_p, result, tool=self._tools.get(name))
            finally:
                provenance_capture.reset(tok_p)
        except asyncio.CancelledError:
            cancelled = True
            exec_status = "FAILED"
            err_message = "Execution cancelled before completion"
            result = MCPToolResult.error(err_message)
        except Exception as e:
            exec_status = "FAILED"
            err_detail = str(e).strip() or type(e).__name__
            err_message = err_detail
            logger.error(f"Execution error for {name}: {traceback.format_exc()}")
            result = MCPToolResult.error(f"Lỗi thực thi công cụ '{name}': {err_detail}")
            active_p, tok_p = begin_provenance(name, arguments or {}, exec_context, current_tool_call_id.get())
            try:
                finish_provenance(active_p, result, tool=self._tools.get(name))
            finally:
                provenance_capture.reset(tok_p)

        # Final upsert also covers a missing RUNNING row. Never retry the tool itself.
        completed_at = time.time()
        duration_ms = int((completed_at - start_time) * 1000)
        for attempt in range(3):
            try:
                await write_audit(
                    exec_status, completed_at=completed_at, duration_ms=duration_ms,
                    output_data={"result": out_text} if out_text else None,
                    error_message=err_message,
                )
                break
            except Exception as post_db_err:
                logger.error("Final audit write failed for %s (attempt %d): %s", name, attempt + 1, post_db_err)
                if attempt < 2:
                    await asyncio.sleep(0.1 * (attempt + 1))

        if cancelled:
            raise asyncio.CancelledError
        return result

    def _redact_sensitive(self, args: Any) -> Any:
        """Redact sensitive keys from tool arguments."""
        from app.core.public_data import redact
        args = redact(args)
        sensitive = {"password", "token", "access_token", "refresh_token", "api_key", "apikey", "authorization", "secret", "client_secret", "action_id", "arguments_hash", "image_data", "image_url"}
        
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
        # Explicit evaluation runs carry a per-case business-tool cap (shared ledger).
        from app.core.config import get_settings
        from app.mcp.core.context import current_tool_context as _ctx_var
        settings = get_settings()
        evaluation_case = getattr(_ctx_var.get(), '_evaluation_case_key', None)
        blocked = None
        if getattr(settings, 'evaluation_budget_enabled', False) and evaluation_case and self.resolve_name(name) != 'system.search_tools':
            from app.core.evaluation_budget import BudgetLedger, BudgetBlocked
            try:
                BudgetLedger(settings.ragas_ledger_path).consume_business_tool(evaluation_case)
            except BudgetBlocked as exc:
                blocked = MCPToolResult.error('EVALUATION_TOOL_LIMIT: ' + str(exc))
        result = blocked if blocked is not None else await self._execute_with_logging(name, arguments, timeout, context)
        from app.core.public_data import redact
        from app.core.tool_evidence import save_result
        from app.mcp.core.context import current_tool_context
        result.content = redact(result.content)
        result.provenance = redact(result.provenance) or {}
        # A result object can be returned again (cache/reuse); each execution gets its own
        # evidence record instead of colliding with the artifact already written for it.
        execution_id = (result.provenance.get('execution_id') if not result.provenance.get('evidence_artifact')
                        else None) or str(uuid.uuid4())
        result.provenance['execution_id'] = execution_id
        result.provenance['evidence_artifact'] = save_result(execution_id, self.resolve_name(name), arguments or {}, result, current_tool_context.get())
        return result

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

        if db_tool and not db_tool.enabled:
            return MCPToolResult.error(f"Công cụ '{name}' đã bị vô hiệu hóa.")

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
            if name in ('device.control','farm_location_update','pump.get_history','irrigation.analyze_need'):
                from app.mcp.core.operational_policy import public_error
                return public_error('FORBIDDEN_PERMISSION', 'Bạn không có quyền thực hiện thao tác này.')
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

        operational_display = None
        if name in ('farm_location_update', 'device.control', 'pump.get_history', 'irrigation.analyze_need'):
            from app.mcp.core.operational_policy import load_target, public_error, current_fao56_safety, current_rain, approval_display
            try:
                farm, device = await load_target(name, sanitized_args, exec_context)
            except ValueError as error:
                return public_error(str(error))
            except Exception:
                return public_error('TARGET_SERVICE_UNAVAILABLE', 'Chưa thể xác minh trang trại hoặc bơm. Vui lòng thử lại sau.')
            sanitized_args['farm_id'] = str(farm.id)
            if name == 'farm_location_update':
                import math
                lat, lon = sanitized_args.get('latitude'), sanitized_args.get('longitude')
                if not all(isinstance(value, (int, float)) and math.isfinite(value) for value in (lat, lon)) or not (-90 <= lat <= 90 and -180 <= lon <= 180):
                    return public_error('INVALID_COORDINATES', 'Tọa độ chưa hợp lệ. Vĩ độ phải từ -90 đến 90 và kinh độ từ -180 đến 180.')
            if name in ('farm_location_update', 'device.control'):
                operational_display = approval_display(name, sanitized_args, farm, device)
                if context and context.get('is_confirmed'):
                    from app.core.action_confirmation import has_execution_grant
                    if not has_execution_grant(name, sanitized_args):
                        return public_error('APPROVAL_REQUIRED')
            if name == 'device.control':
                from app.guardrails.iot_safety_interlock import IoTSafetyInterlock
                from app.services.pump_control_mapping import control_binding
                import math
                binding = control_binding(device, sanitized_args.get('channel_id'))
                if context and context.get('is_confirmed'):
                    expected_hash = sanitized_args.get('control_binding_hash')
                    if expected_hash and (not binding or binding.get('fingerprint') != expected_hash):
                        return public_error('CONTROL_MAPPING_CHANGED', 'Cấu hình kênh điều khiển bơm đã thay đổi. Vui lòng tạo lại yêu cầu.')
                elif binding:
                    sanitized_args['control_binding_hash'] = binding['fingerprint']
                    sanitized_args.setdefault('channel_id', binding['channel_id'])
                duration = sanitized_args.get('duration_minutes')
                if duration is not None and (not isinstance(duration, (int, float)) or not math.isfinite(duration) or not 0 < duration <= IoTSafetyInterlock.MAX_PUMP_RUNTIME_MINUTES):
                    return public_error('MAX_DURATION_EXCEEDED')
                try:
                    fao56_ctx = await current_fao56_safety(farm.id)
                except Exception:
                    fao56_ctx = {}
                if not isinstance(fao56_ctx, dict):
                    fao56_ctx = {}
                try:
                    rain = await current_rain(farm.id)
                except Exception:
                    rain = None
                if rain is None:
                    rain = fao56_ctx.get('forecast_rain_48h_mm')
                check = IoTSafetyInterlock.evaluate_control_request(
                    device_id=str(device.id), device_type='pump', action=sanitized_args.get('action', ''),
                    forecast_rain_mm=rain, user_role=exec_context.user_role,
                    is_confirmed=True, manual_request=True,
                    fao56_dr_mm=fao56_ctx.get('dr_mm'),
                    fao56_raw_mm=fao56_ctx.get('raw_mm'),
                    fao56_taw_mm=fao56_ctx.get('taw_mm'),
                    fao56_decision_status=fao56_ctx.get('decision_status'),
                    fao56_balance_status=fao56_ctx.get('balance_status'),
                    fao56_cumulative_balance_mm=fao56_ctx.get('cumulative_balance_mm'),
                )
                if not check.get('allowed'):
                    return public_error(next(iter(check.get('interlocks_triggered') or []), 'SAFETY_BLOCKED'), check.get('reason'))
                if operational_display and check.get('warnings'):
                    operational_display['warnings'] = check['warnings']
                # Safety input is always server-owned and refreshed on confirmation.
                sanitized_args.pop('soil_moisture_pct', None)
                sanitized_args.pop('forecast_rain_mm', None)

        # Resolve a unique, valid email recipient before an approval is created (fails closed).
        if name == 'notification.send' and sanitized_args.get('type') == 'email':
            from app.mcp.tools.recipients import resolve_email_recipient
            resolved = await resolve_email_recipient(sanitized_args.get('recipient'), exec_context)
            if not resolved:
                return MCPToolResult.json_result({'status': 'clarification_required', 'message': 'Chưa xác định duy nhất người nhận email có địa chỉ hợp lệ. Hãy chọn tài khoản hoặc cung cấp email đã xác minh; chưa gửi.'})
            sanitized_args['recipient'] = resolved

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
                c_farm = str(sanitized_args.get("farm_id") or exec_context.active_farm_id) if exec_context else None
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
                pending = get_pending_action(action_id)
                if operational_display:
                    pending.interaction = {**operational_display, 'action_id':action_id, 'status':pending.status, 'expires_at':pending.expires_at.isoformat(), 'farm_id':c_farm, 'session_id':c_session}
                if pending.status != 'PENDING':
                    return MCPToolResult.json_result({'status':'already_processed','message':'Yêu cầu này đã được xử lý hoặc hủy. Không thực hiện lại.', 'interaction':getattr(pending,'interaction',None)})
                return MCPToolResult.json_result({
                    "interaction": getattr(pending, 'interaction', None),
                    "status": "pending_confirmation",
                    "execution_state": "REQUESTED_PENDING_CONFIRMATION",
                    "state_lifecycle": {
                        "requested": True,
                        "acknowledged": False,
                        "observed": False,
                    },
                    "hardware_actuated": False,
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
                    if isinstance(e, TimeoutError):
                        raise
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
                    if isinstance(e, TimeoutError):
                        raise
                    return MCPToolResult.error(f"Lỗi thực thi công cụ Google Drive: {str(e)}")

        # Generic External Tool execution: verify server is registered & active in catalog first
        try:
            from app.core.database import get_session_context
            from app.models.mcp_server import McpServer
            from sqlalchemy import select

            server_ready = False
            async with asyncio.timeout(1.5):
                async with get_session_context() as db:
                    srv_stmt = select(McpServer).where(
                        (McpServer.name == db_tool.server_id)
                        | (McpServer.id.cast(McpServer.name.type) == str(db_tool.server_id))
                    )
                    srv_obj = (await db.execute(srv_stmt)).scalars().first()
                    if srv_obj and srv_obj.enabled and str(srv_obj.connection_status or "").upper() in ("CONNECTED", "READY", "ACTIVE"):
                        server_ready = True
            if not server_ready:
                return MCPToolResult.error(
                    f"EXTERNAL_TOOL_NOT_IN_ACTIVE_CATALOG: Công cụ ngoại vi '{db_tool.name}' "
                    f"(server='{db_tool.server_id}') có trong CSDL nhưng máy chủ MCP chưa được đăng ký "
                    f"hoặc chưa kết nối sẵn sàng trong catalog hoạt động."
                )
        except Exception as srv_check_err:
            logger.debug("External server catalog check failed (%s); rejecting unverified external call.", srv_check_err)
            return MCPToolResult.error(
                f"EXTERNAL_TOOL_NOT_IN_ACTIVE_CATALOG: Không thể xác minh trạng thái kết nối máy chủ MCP "
                f"cho công cụ ngoại vi '{db_tool.name}' (server='{db_tool.server_id}')."
            )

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
            
        except TimeoutError:
            raise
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
            if getattr(pending, 'interaction', {}).get('kind') == 'selection':
                return MCPToolResult.error('Vui lòng chọn đối tượng để tiếp tục yêu cầu.')
            # Re-verify tool existence, enabled status, and RBAC permission before confirming
            tool = self._tools.get(pending.tool_name)
            if not tool:
                snapshot = await self.get_catalog_snapshot(context=ctx)
                entry = snapshot.resolve(pending.tool_name)
                if entry and entry.enabled and entry.in_active_catalog:
                    tool = entry.tool
            if not tool:
                return MCPToolResult.error("Tool no longer exists or is not active in catalog.")

            role_low = str(getattr(ctx, "user_role", "") or "").lower()
            is_admin = role_low in ("admin", "userrole.admin") and bool(getattr(ctx, "permissions", None))
            if tool.required_permission and not is_admin and tool.required_permission not in ctx.permissions:
                from app.mcp.core.operational_policy import public_error
                return public_error('FORBIDDEN_PERMISSION', 'Bạn không còn quyền thực hiện thao tác này.')
                
            import hashlib, json
            from uuid import UUID
            digest = hashlib.sha256(json.dumps(pending.arguments, sort_keys=True, default=str).encode('utf-8')).hexdigest()
            if digest != pending.param_hash:
                return MCPToolResult.error('Tham số đã thay đổi. Vui lòng tạo yêu cầu xác nhận mới.')
            if pending.farm_id and (UUID(pending.farm_id) not in (ctx.allowed_farm_ids or set())):
                from app.mcp.core.operational_policy import public_error
                return public_error('FORBIDDEN_SCOPE', 'Bạn không còn quyền truy cập trang trại này.')
            if pending.session_id and ctx.conversation_id != pending.session_id:
                return MCPToolResult.error('Yêu cầu không thuộc cuộc trò chuyện hiện tại.')

            # Atomic transition to prevent duplicate execution
            if not update_action_status(action_id, "EXECUTING"):
                return MCPToolResult.error("Action is already being executed or no longer pending.")
                
            # Actually execute the tool, passing is_confirmed=True so it bypasses interception
            from app.core.action_confirmation import approved_execution
            grant = approved_execution.set(pending)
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
                return MCPToolResult.error('Chưa thể thực hiện yêu cầu. Vui lòng thử lại sau.')
            finally:
                approved_execution.reset(grant)
                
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

