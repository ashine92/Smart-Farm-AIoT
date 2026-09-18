import asyncio
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from app.models import *
from app.core.database import init_db

if __name__ == "__main__":
    asyncio.run(init_db())
