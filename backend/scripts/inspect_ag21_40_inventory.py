"""Read-only schema/key inventory; never prints device metadata values/secrets."""
import asyncio
import json
from sqlalchemy import text
from app.core.database import engine, get_session_context


async def main():
    async with get_session_context() as db:
        cols=(await db.execute(text("""SELECT table_name,column_name FROM information_schema.columns
            WHERE table_schema='public' AND column_name IN
            ('plot_id','zone_id','flow_rate_m3_h','irrigated_area_m2','area_m2')
            ORDER BY table_name,column_name"""))).mappings().all()
        devices=(await db.execute(text("""SELECT id,name,device_type,
            ARRAY(SELECT jsonb_object_keys(metadata::jsonb)) AS metadata_keys FROM devices"""))).mappings().all()
    print(json.dumps({'columns':[dict(r) for r in cols],'devices':[dict(r) for r in devices]},default=str))
    await engine.dispose()


asyncio.run(main())
