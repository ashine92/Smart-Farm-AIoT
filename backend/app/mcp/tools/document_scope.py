"""Approved document scope helpers and query title reference extraction."""
import re
from typing import Optional
from sqlalchemy import select
from app.models.knowledge import KnowledgeDocument
from app.models.enums import ApprovalStatus, PublicationStatus

def document_visible(doc, user_id, role):
    if not doc or not doc.is_active:return False
    role=getattr(role,'value',role)
    if str(role)=='ADMIN' or (user_id and str(getattr(doc,'uploaded_by_user_id',None))==str(user_id)):
        return True
    return (getattr(doc.approval_status,'value',doc.approval_status)=='APPROVED'
            and getattr(doc.publication_status,'value',doc.publication_status)=='PUBLISHED'
            and not getattr(doc,'is_superseded',False))


def readable_documents():
    """Select active, expert-approved knowledge documents."""
    return select(KnowledgeDocument).where(
        KnowledgeDocument.is_active == True,
        KnowledgeDocument.approval_status == ApprovalStatus.APPROVED,
    )


def document_name_reference(query: str) -> Optional[str]:
    """Extract explicit document name reference from a Vietnamese/English user query."""
    if not query or not isinstance(query, str):
        return None
    text = query.strip()
    # 1. Explicit quoted document title
    for pattern in (
        r'["“«]([^"”»]{3,160})["”»]',
        r"'([^']{3,160})'",
    ):
        m = re.search(pattern, text)
        if m:
            candidate = m.group(1).strip()
            if candidate:
                return candidate

    # 2. Named reference after "tài liệu" / "sổ tay" / "văn bản" / "quy trình"
    m = re.search(
        r"(?:đọc\s+)?(?:tài\s+liệu|văn\s+bản|sổ\s+tay|quy\s+trình)\s+([^\n,.;?!]{3,140})",
        text,
        flags=re.IGNORECASE,
    )
    if m:
        candidate = re.sub(
            r"\s+(?:trang|phần|mục|chương|đầu\s+tiên|của\s+tôi).*$",
            "",
            m.group(1).strip(),
            flags=re.IGNORECASE,
        ).strip(" :.-")
        if len(candidate) >= 3 and candidate.casefold() not in {"này", "đó", "trên", "mới nhất"}:
            return candidate
    return None


def document_identity(doc):
    from app.citations.provenance import document_reference
    document_reference(doc)
    return {'id':str(doc.id),'document_id':str(doc.id),'title':doc.title,
        'publisher':doc.publisher,'source_url':doc.source_url}

def publisher_reference(request):
    """Parse a literal source qualifier ("tài liệu của/do X"), never select a tool or invent an issuer.

    Only the phrase directly attached to "tài liệu" counts, so "Theo tài liệu, nhu cầu nước
    của cây dứa" does not turn "cây dứa" into a document issuer.
    """
    import re
    match = re.search(r'tài liệu\s+(?:của|do)\s+([^,;\n.!?]+)', request or '', flags=re.I)
    return match.group(1).strip()[:160] or None if match else None

