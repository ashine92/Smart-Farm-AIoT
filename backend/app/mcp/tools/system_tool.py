"""
System tools for agent self-management.
"""

import logging

logger = logging.getLogger(__name__)


def register_system_tools() -> None:
    """
    Register system tools.
    system.request_tool_creation has been deprecated & removed in production
    to prevent arbitrary code generation and enforce strict runtime sandboxing.
    """
    pass
