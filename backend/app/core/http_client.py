"""HTTP clients whose synchronous TLS setup does not block the API event loop."""

import asyncio
from contextlib import asynccontextmanager
from typing import AsyncIterator

import httpx


@asynccontextmanager
async def background_http_client(**kwargs) -> AsyncIterator[httpx.AsyncClient]:
    """Build transports off-loop; keep HTTPX's certificate verification defaults.

    AsyncClient construction loads the system CA store synchronously, even for
    HTTP destinations. On cold starts this can delay Uvicorn binding its socket.
    Network operations and transport cleanup still run on the calling loop.
    """
    client = await asyncio.to_thread(httpx.AsyncClient, **kwargs)
    async with client:
        yield client
