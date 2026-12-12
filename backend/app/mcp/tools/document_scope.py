"""The same published catalog eligibility used by RAG, without vector search."""
from sqlalchemy import select
from app.models.knowledge import KnowledgeDocument
from app.models.enums import ApprovalStatus, PublicationStatus

def readable_documents():
    return select(KnowledgeDocument).where(KnowledgeDocument.is_active.is_(True),KnowledgeDocument.is_superseded.is_(False),
        KnowledgeDocument.approval_status == ApprovalStatus.APPROVED,
        KnowledgeDocument.publication_status == PublicationStatus.PUBLISHED)

def document_identity(doc):
    from app.citations.provenance import document_reference
    document_reference(doc)
    return {'id':str(doc.id),'document_id':str(doc.id),'title':doc.title,
        'publisher':doc.publisher,'source_url':doc.source_url}

def publisher_reference(request):
    """Parse a literal source qualifier, never select a tool or invent an issuer."""
    import re
    if 'tài liệu' not in request.casefold() or 'của ' not in request.casefold():return None
    tail=re.split(r'\bcủa\s+',request,flags=re.I)[-1]
    return re.split(r'[,;\n.!?]',tail,maxsplit=1)[0].strip()[:160] or None

def document_name_reference(request):
    import re
    match=re.search(r'tài liệu\s+[“\"\']?([^,;\n”\"\']+)',request,re.I)
    return match[1].strip(' .')[:200] if match else None
