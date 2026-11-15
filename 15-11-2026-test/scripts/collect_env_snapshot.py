"""
Phase 1 Environment & Runtime Snapshot Collector (15/11/2026)
Collects system state, DB row counts, Qdrant collection state, Ollama models,
ThingsBoard telemetry status, and Edge Impulse service status without exposing secrets.
"""
import asyncio
import datetime
import json
import logging
import os
import platform
import httpx
from sqlalchemy import text

logging.getLogger("sqlalchemy.engine").setLevel(logging.WARNING)
logging.getLogger("httpx").setLevel(logging.WARNING)

from app.core.config import get_settings
from app.core.database import async_session_factory
from app.core.tb_auth import get_tb_token

async def collect_snapshot():
    s = get_settings()
    snapshot = {
        "collected_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "local_time": datetime.datetime.now().astimezone().isoformat(),
        "container_platform": {
            "system": platform.system(),
            "release": platform.release(),
            "machine": platform.machine(),
            "python_version": platform.python_version(),
        },
        "config": {
            "default_llm_provider": s.default_llm_provider,
            "ollama_host": s.ollama_host,
            "ollama_model": s.ollama_model,
            "azure_openai_model": s.azure_openai_model,
            "azure_configured": bool(s.azure_openai_endpoint and s.azure_openai_api_key),
            "qdrant_url": s.qdrant_url,
            "qdrant_collection": s.qdrant_collection,
            "embedding_model": s.embedding_model,
            "embedding_device": s.embedding_device,
            "chunking_strategy": s.chunking_strategy,
            "child_chunk_size": s.child_chunk_size,
            "parent_chunk_size": s.parent_chunk_size,
            "hybrid_search_enabled": s.hybrid_search_enabled,
            "dense_weight": s.dense_weight,
            "sparse_weight": s.sparse_weight,
            "top_k": s.top_k,
            "relevance_threshold": s.relevance_threshold,
            "reranker_enabled": s.reranker_enabled,
            "thingsboard_url": s.thingsboard_url,
            "thingsboard_device_id": s.thingsboard_device_id,
            "thingsboard_auth_configured": bool(s.thingsboard_username and s.thingsboard_password),
        },
        "postgresql": {},
        "qdrant": {},
        "ollama": {},
        "thingsboard": {},
        "edge_impulse": {},
        "knowledge_base_files": []
    }

    # 1. PostgreSQL inspection
    try:
        async with async_session_factory() as session:
            ver = (await session.execute(text("SELECT version()"))).scalar()
            tables_res = await session.execute(text(
                "SELECT table_name FROM information_schema.tables WHERE table_schema='public' ORDER BY table_name"
            ))
            tables = [r[0] for r in tables_res.fetchall()]
            table_counts = {}
            for t in tables:
                c = (await session.execute(text(f'SELECT COUNT(*) FROM "{t}"'))).scalar()
                table_counts[t] = c

            devices_res = await session.execute(text(
                "SELECT id, name, device_type, status, farm_id, metadata FROM devices"
            ))
            devices = [
                {
                    "id": str(r[0]),
                    "name": r[1],
                    "device_type": str(r[2]),
                    "status": str(r[3]),
                    "farm_id": str(r[4]) if r[4] else None,
                    "metadata": r[5]
                }
                for r in devices_res.fetchall()
            ]

            farms_res = await session.execute(text(
                "SELECT id, name, location, area_m2, crop_type, latitude, longitude FROM farms"
            ))
            farms = [
                {
                    "id": str(r[0]),
                    "name": r[1],
                    "location": r[2],
                    "area_m2": float(r[3]) if r[3] is not None else None,
                    "crop_type": r[4],
                    "latitude": float(r[5]) if r[5] is not None else None,
                    "longitude": float(r[6]) if r[6] is not None else None,
                }
                for r in farms_res.fetchall()
            ]

            users_res = await session.execute(text(
                "SELECT id, email, role, is_active, farm_id FROM users ORDER BY role, email"
            ))
            users = [
                {
                    "id": str(r[0]),
                    "email": r[1],
                    "role": str(r[2]),
                    "is_active": bool(r[3]),
                    "farm_id": str(r[4]) if r[4] else None
                }
                for r in users_res.fetchall()
            ]

            snapshot["postgresql"] = {
                "status": "ONLINE",
                "version": ver,
                "table_count": len(tables),
                "table_row_counts": table_counts,
                "farms": farms,
                "devices": devices,
                "users": users
            }
    except Exception as e:
        snapshot["postgresql"] = {"status": "ERROR", "error": str(e)}

    # 2. Qdrant inspection
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            r_colls = await client.get(f"{s.qdrant_url}/collections")
            r_info = await client.get(f"{s.qdrant_url}/collections/{s.qdrant_collection}")
            snapshot["qdrant"] = {
                "status": "ONLINE" if r_colls.status_code == 200 else f"HTTP_{r_colls.status_code}",
                "collections": r_colls.json() if r_colls.status_code == 200 else None,
                "active_collection_info": r_info.json() if r_info.status_code == 200 else None
            }
    except Exception as e:
        snapshot["qdrant"] = {"status": "ERROR", "error": str(e)}

    # 3. Ollama inspection
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            r_tags = await client.get(f"{s.ollama_host}/api/tags")
            snapshot["ollama"] = {
                "status": "ONLINE" if r_tags.status_code == 200 else f"HTTP_{r_tags.status_code}",
                "models": r_tags.json().get("models", []) if r_tags.status_code == 200 else []
            }
    except Exception as e:
        snapshot["ollama"] = {"status": "ERROR", "error": str(e)}

    # 4. Edge Impulse inspection
    try:
        ei_url = os.environ.get("EDGE_IMPULSE_INFERENCE_URL", "http://pineapple-disease-inference:1337")
        async with httpx.AsyncClient(timeout=10.0) as client:
            r_ei = await client.get(f"{ei_url}/api/info")
            snapshot["edge_impulse"] = {
                "status": "ONLINE" if r_ei.status_code == 200 else f"HTTP_{r_ei.status_code}",
                "info": r_ei.json() if r_ei.status_code == 200 else r_ei.text[:300]
            }
    except Exception as e:
        snapshot["edge_impulse"] = {"status": "ERROR", "error": str(e)}

    # 5. ThingsBoard Cloud inspection
    try:
        token = await get_tb_token()
        if not token:
            snapshot["thingsboard"] = {"status": "NO_TOKEN"}
        else:
            headers = {"X-Authorization": f"Bearer {token}"}
            tb_devices_info = {}
            tb_ids = set()
            if s.thingsboard_device_id:
                tb_ids.add(s.thingsboard_device_id)
            for d in snapshot.get("postgresql", {}).get("devices", []):
                meta = d.get("metadata") or {}
                if isinstance(meta, dict):
                    for k_tb in ("tb_device_id", "thingsboard_id"):
                        if meta.get(k_tb):
                            tb_ids.add(meta[k_tb])
                # redact access token in snapshot
                if isinstance(meta, dict) and "thingsboard_access_token" in meta:
                    meta["thingsboard_access_token"] = "***REDACTED***"

            async with httpx.AsyncClient(timeout=15.0) as client:
                for tb_id in sorted(tb_ids):
                    r_keys = await client.get(
                        f"{s.thingsboard_url}/api/plugins/telemetry/DEVICE/{tb_id}/keys/timeseries",
                        headers=headers
                    )
                    r_vals = await client.get(
                        f"{s.thingsboard_url}/api/plugins/telemetry/DEVICE/{tb_id}/values/timeseries",
                        headers=headers
                    )
                    r_attr = await client.get(
                        f"{s.thingsboard_url}/api/plugins/telemetry/DEVICE/{tb_id}/values/attributes",
                        headers=headers
                    )
                    vals_data = r_vals.json() if r_vals.status_code == 200 else {}
                    latest_ts = 0
                    for k, arr in vals_data.items():
                        if isinstance(arr, list) and arr:
                            ts = arr[0].get("ts", 0)
                            if ts > latest_ts:
                                latest_ts = ts
                    now_ms = int(datetime.datetime.now(datetime.timezone.utc).timestamp() * 1000)
                    age_sec = round((now_ms - latest_ts) / 1000.0, 2) if latest_ts > 0 else None
                    tb_devices_info[tb_id] = {
                        "http_status": r_vals.status_code,
                        "keys": r_keys.json() if r_keys.status_code == 200 else [],
                        "latest_values": vals_data,
                        "latest_ts_ms": latest_ts,
                        "latest_iso_utc": datetime.datetime.fromtimestamp(latest_ts / 1000.0, tz=datetime.timezone.utc).isoformat() if latest_ts > 0 else None,
                        "data_age_seconds": age_sec,
                        "is_fresh_15min": (age_sec is not None and age_sec <= 900),
                        "attributes": r_attr.json() if r_attr.status_code == 200 else []
                    }
            snapshot["thingsboard"] = {
                "status": "ONLINE",
                "devices": tb_devices_info
            }
    except Exception as e:
        snapshot["thingsboard"] = {"status": "ERROR", "error": str(e)}

    # 6. Knowledge Base Files
    kb_dir = "/knowledge_base"
    if os.path.exists(kb_dir):
        for root, _, files in os.walk(kb_dir):
            for f in sorted(files):
                fp = os.path.join(root, f)
                snapshot["knowledge_base_files"].append({
                    "path": os.path.relpath(fp, kb_dir),
                    "size_bytes": os.path.getsize(fp)
                })

    out_path = "/tmp/env_snapshot.json"
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(snapshot, f, indent=2, ensure_ascii=False)
    print("SNAPSHOT_SAVED")

if __name__ == "__main__":
    asyncio.run(collect_snapshot())
