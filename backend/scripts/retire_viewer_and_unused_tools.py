"""Apply the approved legacy configuration retirement without deleting audit history."""
import asyncio
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import app.models
from app.core.database import get_session_context
from app.services.legacy_configuration_cleanup import retire_legacy_configuration


async def main():
    async with get_session_context() as db:
        result = await retire_legacy_configuration(db)
    print(json.dumps(result))


if __name__ == "__main__":
    asyncio.run(main())
