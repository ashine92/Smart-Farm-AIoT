"""Write audit in the caller's transaction; never exposes update/delete APIs."""
from app.models.governance import GovernanceEvent

def audit(db,entity_type,entity_id,action,actor_id,payload,farm_id=None):
    from datetime import datetime,timezone
    event=GovernanceEvent(entity_type=entity_type,entity_id=str(entity_id),action=action,actor_id=str(actor_id),farm_id=str(farm_id) if farm_id else None,payload=payload,created_at=datetime.now(timezone.utc))
    db.add(event)
    return event
