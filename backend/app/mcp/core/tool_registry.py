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
            operation_kind=operation_kind,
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
        from app.citations.provenance import capture
        active_provenance = capture.get()
        exec_id = active_provenance['execution_id'] if active_provenance else str(uuid.uuid4())
        start_time = time.time()
        started_mono_ns = time.monotonic_ns()
        
        # Get context
        from app.mcp.core.context import current_tool_context, current_tool_call_id
        exec_context = current_tool_context.get()
        active_tool_call_id = current_tool_call_id.get() or (context.get("tool_call_id") if isinstance(context, dict) else None)
        active_request_id = getattr(exec_context, "request_id", None) or (context.get("request_id") if isinstance(context, dict) else None)
        c_user = str(exec_context.user_id) if exec_context else (str(context.get("user_id")) if (context and context.get("user_id")) else None)
        c_farm = str(exec_context.active_farm_id) if (exec_context and exec_context.active_farm_id) else (str(context.get("farm_id")) if (context and context.get("farm_id")) else None)
        safe_args = self._redact_sensitive(arguments)
        conversation_id = getattr(exec_context, "conversation_id", None)
        from app.core.turn_trace import emit
        emit("registry", tool=name, status="started", execution_id=exec_id)

        def _log_registry_boundary(status_val: str, dur_ms: float) -> None:
            emit("registry", tool=name, status=status_val, execution_id=exec_id, duration_ms=dur_ms)
            logger.info(
                "mcp_registry_execute %s",
                json.dumps(
                    {
                        "request_id": active_request_id,
                        "conversation_id": conversation_id,
                        "execution_id": exec_id,
                        "tool_call_id": active_tool_call_id,
                        "tool": name,
                        "arguments": safe_args,
                        "status": status_val,
                        "duration_ms": dur_ms,
                    },
                    ensure_ascii=False,
                    default=str,
                ),
            )
        
        import os
        if os.environ.get("SKIP_DB_LOGGING") == "1":
            try:
                res = await self._execute_internal(name, arguments, timeout, context, exec_context)
                dur_exact = round((time.monotonic_ns() - started_mono_ns) / 1_000_000, 3)
                _log_registry_boundary("FAILED" if res.isError else "SUCCESS", dur_exact)
                return res
            except (asyncio.TimeoutError, TimeoutError):
                dur_exact = round((time.monotonic_ns() - started_mono_ns) / 1_000_000, 3)
                _log_registry_boundary("TIMEOUT", dur_exact)
                return MCPToolResult.error(f"Lỗi: Quá thời gian thực thi ({timeout}s) cho công cụ '{name}'.")
            except Exception as e:
                dur_exact = round((time.monotonic_ns() - started_mono_ns) / 1_000_000, 3)
                _log_registry_boundary("FAILED", dur_exact)
                err_detail = str(e).strip() or type(e).__name__
                return MCPToolResult.error(f"Lỗi thực thi công cụ '{name}': {err_detail}")

        tool_id = None
        blocked_message = None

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
            else:
                result = await asyncio.wait_for(
                    self._execute_internal(name, arguments, timeout, context, exec_context), timeout=timeout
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

        # Final upsert also covers a missing RUNNING row. Never retry the tool itself.
        completed_at = time.time()
        duration_ms_exact = round((time.monotonic_ns() - started_mono_ns) / 1_000_000, 3)
        duration_ms = int(round(duration_ms_exact))
        _log_registry_boundary("cancelled" if cancelled else exec_status, duration_ms_exact)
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
        sensitive = {"password", "token", "confirmation_token", "access_token", "refresh_token", "api_key", "apikey", "authorization", "secret", "client_secret", "action_id", "arguments_hash", "image_data", "image_url"}
        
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
        from app.citations.provenance import begin, capture, finish
        from app.mcp.core.context import current_tool_context, current_tool_call_id
        parent = capture.get()
        active, token = begin(self.resolve_name(name), arguments, current_tool_context.get(), current_tool_call_id.get())
        from app.rag.timing import deadline
        parent_deadline=deadline.get()
        deadline_token=deadline.set(min(parent_deadline,time.monotonic()+timeout) if parent_deadline else time.monotonic()+timeout)
        try:
            blocked = None
            from app.core.config import get_settings
            settings = get_settings()
            ctx = current_tool_context.get()
            evaluation_case = getattr(ctx,'_evaluation_case_key',None)
            if settings.evaluation_budget_enabled and evaluation_case and self.resolve_name(name) != 'system.search_tools':
                from app.core.evaluation_budget import BudgetLedger, BudgetBlocked
                try:
                    BudgetLedger(settings.ragas_ledger_path).consume_business_tool(evaluation_case)
                except BudgetBlocked as exc:
                    blocked = MCPToolResult.error('EVALUATION_TOOL_LIMIT: ' + str(exc))
            result = blocked if blocked is not None else await self._execute_with_logging(name, arguments, timeout, context)
            try:
                return finish(active, result, self.get_tool(self.resolve_name(name)))
            except Exception as metadata_error:
                # Presentation metadata must never turn a successful write into
                # a retryable tool failure. Keep its actual result and disclose.
                logger.warning('provenance_projection_failed tool=%s request_id=%s type=%s',name,getattr(active['ctx'],'request_id',None),type(metadata_error).__name__)
                from app.citations.models import ToolProvenance
                from app.citations.provenance import now, scope_of
                result.provenance=ToolProvenance(request_id=getattr(active['ctx'],'request_id',None),
                    tool_call_id=active['tool_call_id'],execution_id=active['execution_id'],tool=active['tool'],
                    status='error' if result.isError else 'returned',retrieved_at=now(),scope=scope_of(arguments,active['ctx']),
                    missing=['Metadata nguồn chưa xử lý được; kết quả tool giữ nguyên. Không tự thực thi lại để tạo nguồn.']).model_dump(mode='json',exclude_none=True)
                return result
        except asyncio.CancelledError:
            receipt = finish(active, MCPToolResult.error('Đã hủy chờ kết quả; chưa xác minh thao tác hoàn tất.'))
            receipt.provenance['status'] = 'cancelled'
            from app.core.turn_trace import emit
            emit('execution',tool=self.resolve_name(name),status='cancelled',provenance=receipt.provenance)
            raise
        finally:
            deadline.reset(deadline_token)
            capture.reset(token)
            if parent is not None:
                # Nested business tools keep their actual provider receipts.
                for key in ('sources', 'references'):
                    identity_key = 'source_id'
                    seen = {item[identity_key] for item in parent[key]}
                    parent[key].extend(item for item in active[key] if item[identity_key] not in seen)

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
<<<<<<< HEAD
=======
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
>>>>>>> f1d897bb82dd388854b6863a5588b8a7a7e16140
                )
                sanitized_args = {k: v for k, v in sanitized_args.items() if k in sig.parameters}

        operational_display = None
        if name in ('farm_location_update', 'device.control', 'pump.get_history', 'irrigation.analyze_need'):
            from app.mcp.core.operational_policy import load_target, public_error, current_safety, current_rain, approval_display
            try:
                farm, device = await load_target(name, sanitized_args, exec_context)
            except ValueError as error:
                return public_error(str(error))
            except Exception:
                return public_error('TARGET_SERVICE_UNAVAILABLE', 'Chưa thể xác minh trang trại hoặc bơm. Vui lòng thử lại sau.')
            sanitized_args['farm_id'] = str(farm.id)
            if name == 'device.control':
                from app.services.pump_control_mapping import control_binding
                binding = control_binding(device, sanitized_args.get('channel_id'))
                if binding:
                    sanitized_args['channel_id'] = binding['channel_id']
                    sanitized_args['control_binding_hash'] = binding['fingerprint']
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
                import math
                duration = sanitized_args.get('duration_minutes')
                if duration is not None and (not isinstance(duration, (int, float)) or not math.isfinite(duration) or not 1/60 <= duration <= IoTSafetyInterlock.MAX_PUMP_RUNTIME_MINUTES):
                    return public_error('MAX_DURATION_EXCEEDED')
                try:
                    moisture = await current_safety(farm.id,device.id)
                except Exception:
                    moisture = None
                try:
                    rain = await current_rain(farm.id)
                except Exception:
                    rain = None
                check = IoTSafetyInterlock.evaluate_control_request(
                    device_id=str(device.id), device_type='pump', action=sanitized_args.get('action', ''),
                    soil_moisture_pct=moisture, forecast_rain_mm=rain, user_role=exec_context.user_role, is_confirmed=True,
                    manual_request=True,
                )
                if operational_display and check.get('warnings'):
                    operational_display['warnings']=check['warnings']
                from app.citations.provenance import record_source
                record_source('safety_policy','Kết quả kiểm tra interlock tại backend',state='allowed' if check.get('allowed') else 'blocked',
                    scope={'farm_id':str(farm.id),'device_id':str(device.id)},
                    fields=[{'parameter':'soil_moisture_pct','value':moisture,'unit':'%'},
                            {'parameter':'forecast_rain_mm','value':rain,'unit':'mm'},
                            {'parameter':'interlocks_triggered','value':check.get('interlocks_triggered')}],
                    limitations=['Kiểm tra tại thời điểm truy xuất; phải kiểm tra lại khi resume.'])
                if not check.get('allowed'):
                    return public_error(next(iter(check.get('interlocks_triggered') or []), 'SAFETY_BLOCKED'))
                # Safety input is always server-owned and refreshed on confirmation.
                sanitized_args.pop('soil_moisture_pct', None)
                sanitized_args.pop('forecast_rain_mm', None)

        if name=='notification.send':
            if sanitized_args.get('type')=='email':
                from app.mcp.tools.recipients import resolve_email_recipient
                resolved=await resolve_email_recipient(sanitized_args.get('recipient'),exec_context)
                if not resolved:
                    return MCPToolResult.json_result({'status':'clarification_required','message':'Chưa xác định duy nhất người nhận email có địa chỉ hợp lệ. Hãy chọn tài khoản hoặc cung cấp email đã xác minh; chưa gửi.'})
                sanitized_args['recipient']=resolved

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
        from app.core.turn_trace import handler_span
        from app.citations.provenance import capture
        active=capture.get()
        if active:
            try:
                bound=inspect.signature(handler).bind_partial(**sanitized_args)
                bound.apply_defaults()
                active['args']={**sanitized_args,**dict(bound.arguments)}
            except (TypeError,ValueError):
                active['args']=dict(sanitized_args)
        async with handler_span(name):
            from app.rag.timing import deadline
            parent_deadline = deadline.get()
            invocation_deadline = time.monotonic() + timeout
            token = deadline.set(min(parent_deadline, invocation_deadline) if parent_deadline else invocation_deadline)
            try:
                result = await asyncio.wait_for(handler(**sanitized_args), timeout=timeout)
            finally:
                deadline.reset(token)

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
            from app.citations.provenance import record_source
            record_source('external_mcp', 'Phản hồi máy chủ MCP đã cấu hình', provider=str(db_tool.server_id),
                state='error' if result.isError else 'returned', scope={'remote_tool':db_tool.remote_tool_name},
                limitations=['Đã nhận phản hồi transport; plugin chưa chứng minh nguồn dữ liệu bên trong.'])
            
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
            previous_evaluation_case=getattr(ctx,'_evaluation_case_key',None)
            ctx._evaluation_case_key=getattr(pending,'evaluation_case_key',None)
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
                ctx._evaluation_case_key=previous_evaluation_case
                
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

