"""
Semantic Kernel MCP Plugin Bridge.
Bridges internal MCP tool registry with Semantic Kernel native function calling.
Provides API-native tool execution for Azure OpenAI (GPT-5) and standardized tool dispatch.
"""

import contextvars
import json
import logging
import re
import time
from typing import Any, Callable, Dict, List, Optional

from semantic_kernel.functions import kernel_function, KernelPlugin
from semantic_kernel.functions.kernel_function_from_method import KernelFunctionFromMethod
from semantic_kernel.functions.kernel_parameter_metadata import KernelParameterMetadata

from app.mcp.core.tool_registry import tool_registry
from app.mcp.core.types import MCPTool
from app.mcp.core.context import current_tool_context

logger = logging.getLogger(__name__)

# Context variable to capture tool execution traces during native tool calling loops
current_native_tool_traces: contextvars.ContextVar[Optional[List[Dict[str, Any]]]] = contextvars.ContextVar(
    "current_native_tool_traces", default=None
)


def sanitize_function_name(tool_name: str) -> str:
    """Sanitize MCP tool name (e.g. 'database.query_sensors') into OpenAI-compliant function name ('database_query_sensors')."""
    return re.sub(r"[^a-zA-Z0-9_-]", "_", tool_name)


class MCPBridgePlugin:
    """
    A Semantic Kernel Plugin that dynamically surfaces all active MCP tools as
    individual native KernelFunctions for API-level function calling, while maintaining
    backward compatibility with single-dispatcher call_mcp_tool.
    """

    def __init__(self, allowed_tools: Optional[List[str]] = None):
        self.allowed_tools = allowed_tools

    @kernel_function(
        name="call_mcp_tool",
        description="Call a tool registered in the MCP Tool Registry. You must provide the canonical tool name and its arguments as a JSON string.",
    )
    async def call_mcp_tool(
        self,
        tool_name: str,
        arguments_json: str = "{}",
    ) -> str:
        """Execute an MCP tool and return the result as a string."""
        t_start = time.time()
        try:
            logger.info(f"SK Agent calling MCP tool via bridge: {tool_name}")
            arguments = json.loads(arguments_json) if arguments_json else {}

            result = await tool_registry.execute(tool_name, arguments)
            dur_ms = int((time.time() - t_start) * 1000)

            contents = []
            if hasattr(result, "content") and isinstance(result.content, list):
                for item in result.content:
                    if isinstance(item, dict) and item.get("type") == "text":
                        contents.append(item.get("text", ""))
                    elif isinstance(item, dict):
                        contents.append(json.dumps(item, ensure_ascii=False))

            joined_content = "\n".join(contents) if contents else str(result)

            # Record in active trace if context var set
            active_traces = current_native_tool_traces.get()
            if active_traces is not None:
                parsed_out = None
                try:
                    parsed_out = json.loads(joined_content)
                except Exception:
                    parsed_out = joined_content[:4000]
                active_traces.append({
                    "tool": tool_name,
                    "args": arguments,
                    "arguments": arguments,
                    "duration_ms": dur_ms,
                    "status": "ERROR" if getattr(result, "isError", False) else "SUCCESS",
                    "result_preview": joined_content[:4000],
                    "response": parsed_out,
                    "output_data": parsed_out,
                })

            if "pending_confirmation" in joined_content and "action_id" in joined_content:
                try:
                    data = json.loads(joined_content)
                    if data.get("status") == "pending_confirmation":
                        return f"[ACTION_REQUIRED] {joined_content} [/ACTION_REQUIRED]"
                except Exception:
                    pass

            return joined_content
        except json.JSONDecodeError:
            return "Error: arguments_json must be a valid JSON string"
        except Exception as e:
            logger.error(f"Error executing MCP tool {tool_name}: {e}")
            return f"Error executing tool: {str(e)}"


def _build_parameter_metadata(tool: MCPTool) -> List[KernelParameterMetadata]:
    """Convert MCP ToolInputSchema properties into Semantic Kernel parameter metadata."""
    schema = tool.inputSchema
    properties = getattr(schema, "properties", {}) or {}
    required_fields = set(getattr(schema, "required", []) or [])

    type_mapping = {
        "string": "str",
        "integer": "int",
        "number": "float",
        "boolean": "bool",
        "array": "list",
        "object": "dict",
    }

    params: List[KernelParameterMetadata] = []
    for prop_name, prop_spec in properties.items():
        if not isinstance(prop_spec, dict):
            prop_spec = {}
        raw_type = prop_spec.get("type", "string")
        py_type = type_mapping.get(raw_type, "str")
        desc = prop_spec.get("description", f"Parameter {prop_name}")
        is_req = prop_name in required_fields
        default_val = prop_spec.get("default", None)

        params.append(
            KernelParameterMetadata(
                name=prop_name,
                description=desc,
                type_=py_type,
                is_required=is_req,
                default_value=default_val,
            )
        )
    return params


def build_native_mcp_plugin(
    plugin_name: str = "MCPTools",
    selected_tools: Optional[List[str]] = None,
    active_tools: Optional[List[MCPTool]] = None,
) -> KernelPlugin:
    """
    Dynamically build a KernelPlugin containing individual KernelFunctions for every active MCP tool.
    Each KernelFunction carries the real typed schema from MCP ToolInputSchema, enabling Azure OpenAI / GPT-5
    to receive native function calling schemas via API.
    """
    all_tools = active_tools or tool_registry.list_tools()
    tools_to_register = []

    for t in all_tools:
        if selected_tools is not None and t.name not in selected_tools and t.name != "knowledge.search":
            continue
        tools_to_register.append(t)

    functions = []

    for tool in tools_to_register:
        clean_name = sanitize_function_name(tool.name)
        canonical_name = tool.name
        desc = tool.description or f"Execute {canonical_name}"
        params_meta = _build_parameter_metadata(tool)

        # Factory to bind tool name and parameters in closure
        def make_executor(c_name: str, c_tool: MCPTool):
            async def execute_tool(**kwargs) -> str:
                t_start = time.time()
                logger.info(f"[NativeToolCalling] Provider invoking tool '{c_name}' with args: {kwargs}")

                # Security & RBAC verification
                ctx = current_tool_context.get()
                if ctx and c_tool.required_permission:
                    if c_tool.required_permission not in ctx.permissions:
                        err_msg = f"Security Error: User lacks permission '{c_tool.required_permission}' for tool '{c_name}'"
                        logger.warning(err_msg)
                        return err_msg

                # Execute through shared Tool Registry (interlocks, timeouts, farm scope, telemetry)
                res = await tool_registry.execute(c_name, kwargs)
                dur_ms = int((time.time() - t_start) * 1000)

                # Format content
                texts = []
                if hasattr(res, "content") and isinstance(res.content, list):
                    for item in res.content:
                        if isinstance(item, dict) and "text" in item:
                            texts.append(item["text"])
                        elif isinstance(item, dict):
                            texts.append(json.dumps(item, ensure_ascii=False))
                    output_text = "\n".join(texts)
                else:
                    output_text = str(res)

                # Record in trace collector
                active_traces = current_native_tool_traces.get()
                if active_traces is not None:
                    parsed_out = None
                    try:
                        parsed_out = json.loads(output_text)
                    except Exception:
                        parsed_out = output_text[:4000]
                    active_traces.append({
                        "tool": c_name,
                        "args": kwargs,
                        "arguments": kwargs,
                        "duration_ms": dur_ms,
                        "status": "ERROR" if getattr(res, "isError", False) else "SUCCESS",
                        "result_preview": output_text[:4000],
                        "response": parsed_out,
                        "output_data": parsed_out,
                        "execution_type": "API_NATIVE",
                    })

                # Check action confirmation requirement for IoT control
                if "pending_confirmation" in output_text and "action_id" in output_text:
                    try:
                        data = json.loads(output_text)
                        if data.get("status") == "pending_confirmation":
                            return f"[ACTION_REQUIRED] {output_text} [/ACTION_REQUIRED]"
                    except Exception:
                        pass

                return output_text

            return execute_tool

        handler_fn = make_executor(canonical_name, tool)
        handler_fn.__name__ = clean_name
        handler_fn.__doc__ = desc

        decorated_fn = kernel_function(
            handler_fn,
            name=clean_name,
            description=desc,
        )

        kf = KernelFunctionFromMethod(
            method=decorated_fn,
            plugin_name=plugin_name,
            parameters=params_meta,
        )
        functions.append(kf)

    # Also register the generic bridge for fallback compatibility
    bridge = MCPBridgePlugin()
    functions.append(bridge.call_mcp_tool)

    plugin = KernelPlugin(name=plugin_name, functions=functions)
    logger.info(f"Built native MCP KernelPlugin '{plugin_name}' with {len(functions)} functions and full typed schemas.")
    return plugin
