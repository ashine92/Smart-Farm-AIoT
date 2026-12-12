"""Resolve a real recipient before the existing approval interceptor."""
import re
from sqlalchemy import select,or_
from app.core.database import get_session_context
from app.models.user import User

async def resolve_email_recipient(value,context):
    value=(value or '').strip()
    if re.fullmatch(r'[^\s@<>]+@[^\s@<>]+\.[^\s@<>]+',value):return value
    async with get_session_context() as db:
        query=select(User).where(User.is_active.is_(True),or_(User.username==value,User.full_name==value))
        if context.user_role!='ADMIN':query=query.where(User.farm_id.in_(context.allowed_farm_ids or set()))
        rows=(await db.execute(query.limit(2))).scalars().all()
    if len(rows)==1 and re.fullmatch(r'[^\s@<>]+@[^\s@<>]+\.[^\s@<>]+',rows[0].email or ''):return rows[0].email
    return None
