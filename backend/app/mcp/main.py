"""
MCP Server entry point.
"""

import asyncio
import logging
import sys

logging.basicConfig(level=logging.INFO, stream=sys.stderr)
logger = logging.getLogger(__name__)


def main() -> None:
    """Main entry point for the MCP server."""
    from app.mcp.core.server import run_server

    logger.info("Starting Smart Farm MCP Server...")
    asyncio.run(run_server())


if __name__ == "__main__":
    main()
