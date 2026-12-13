"""Live adapters, loaded only by capture/preflight; never by validate or tests."""
import asyncio
import json
from uuid import UUID, uuid4

from .dataset import digest, ROOT, file_hash

RETRIEVAL_SETTINGS = ('embedding_model', 'embedding_device', 'top_k', 'retrieval_candidates',
    'hybrid_search_enabled', 'dense_weight', 'sparse_weight', 'chunking_strategy',
    'child_chunk_size', 'parent_chunk_size', 'parent_child_enabled', 'relevance_threshold',
    'reranker_enabled', 'reranker_model', 'reranker_top_k', 'query_decomposition_enabled',
    'attentive_retrieval_enabled', 'aggregation_enabled', 'max_context_tokens', 'qdrant_collection')


async def approved_snapshot(data, username):
    from importlib.metadata import version, PackageNotFoundError
    import platform
    from sqlalchemy import select
    import app.models  # Register relationships before querying.
    from app.core.config import get_settings
    from app.core.database import get_session_context
    from app.core.permissions import ROLE_PERMISSIONS
    from app.models.user import User
    from app.models.knowledge import KnowledgeDocument
    from app.models.knowledge_chunk import KnowledgeChunk
    from app.models.enums import ApprovalStatus, PublicationStatus, EmbeddingStatus
    settings = get_settings()
    app_root = ROOT / 'backend/app'
    retrieval_code = [*app_root.joinpath('rag').rglob('*.py'),
                      app_root / 'mcp/tools/rag_tool.py', app_root / 'mcp/tools/document_scope.py',
                      app_root / 'citations/pdf_page_resolver.py']
    versions = {}
    for package in ('FlagEmbedding', 'torch', 'transformers', 'qdrant-client', 'httpx', 'SQLAlchemy'):
        try:
            versions[package] = version(package)
        except PackageNotFoundError:
            versions[package] = None
    if settings.query_decomposition_enabled:
        raise ValueError('Set QUERY_DECOMPOSITION_ENABLED=false: this benchmark has exactly one search per query')
    expected = {d['document_id']: d for d in data['corpus']}
    async with get_session_context() as db:
        user = (await db.execute(select(User).where(User.username == username, User.is_active == True))).scalars().one_or_none()
        if not user or 'kb.view' not in ROLE_PERMISSIONS.get(user.role, set()):
            raise ValueError('An active existing user with kb.view is required')
        docs = (await db.execute(select(KnowledgeDocument).where(
            KnowledgeDocument.id.in_([UUID(d['uuid']) for d in expected.values()]),
            KnowledgeDocument.is_active == True,
            KnowledgeDocument.approval_status == ApprovalStatus.APPROVED,
            KnowledgeDocument.publication_status == PublicationStatus.PUBLISHED,
            KnowledgeDocument.embedding_status == EmbeddingStatus.COMPLETED))).scalars().all()
        by_id = {str(d.id): d for d in docs}
        for code, source in expected.items():
            doc = by_id.get(source['uuid'])
            if not doc or doc.content_hash != source['source_sha256'] or not doc.chunk_count:
                raise ValueError(f'{code}: absent, unpublished, not embedded, empty or source hash changed; restore original corpus IDs')
        ids = sorted(by_id)
        chunks = (await db.execute(select(KnowledgeChunk).where(
            KnowledgeChunk.document_id.in_([UUID(key) for key in ids])).order_by(KnowledgeChunk.id))).scalars().all()
        revision = digest([{'id': str(c.id), 'document': str(c.document_id), 'hash': c.content_hash,
                            'point_id': c.qdrant_point_id, 'updated': str(c.updated_at)} for c in chunks])
        snapshot = {'document_ids': ids, 'document_revisions': [
            {'id': str(d.id), 'hash': d.content_hash, 'updated': str(d.updated_at), 'chunks': d.chunk_count,
             'processing_version': d.processing_version, 'embedding_model': d.embedding_model}
            for d in sorted(docs, key=lambda d: str(d.id))], 'chunk_revision_sha256': revision,
            'user_id': str(user.id), 'user_role': str(user.role),
            'python_version': platform.python_version(), 'platform': platform.system(), 'packages': versions,
            'retrieval_code_sha256': {p.relative_to(app_root).as_posix(): file_hash(p) for p in retrieval_code},
            'retrieval_settings': {key: getattr(settings, key) for key in RETRIEVAL_SETTINGS}}
    return snapshot


class LiveRuntime:
    def __init__(self, settings, snapshot, config):
        import httpx
        self.settings, self.snapshot, self.config = settings, snapshot, config
        self.client = httpx.AsyncClient(base_url=config['ollama_url'].rstrip('/'), timeout=config['timeout'])

    async def model_snapshot(self):
        response = await self.client.get('/api/tags')
        response.raise_for_status()
        model = next((row for row in response.json().get('models', [])
                      if row.get('name') == self.config['model'] or row.get('model') == self.config['model']), None)
        if not model or not model.get('digest'):
            raise ValueError('Pull qwen2.5:1.5b into the target Ollama before capture')
        return {'ollama_model': self.config['model'], 'ollama_digest': model['digest']}

    async def search(self, query, doc_ids, limit):
        from app.mcp.core.context import ToolExecutionContext, current_tool_context
        from app.mcp.tools.rag_tool import search_knowledge
        ctx = ToolExecutionContext(user_id=UUID(self.snapshot['user_id']), user_role=self.snapshot['user_role'],
            permissions={'kb.view'}, allowed_farm_ids=set(), request_id=str(uuid4()))
        ctx._original_request = query
        token = current_tool_context.set(ctx)
        try:
            # Direct handler: no agent, registry audit writes, tool selection or web fallback.
            result = await asyncio.wait_for(search_knowledge(query=query, limit=limit, doc_ids=doc_ids),
                                            self.config['timeout'])
            if result.isError:
                raise RuntimeError('KNOWLEDGE_SEARCH_FAILED')
            text = '\n'.join(item.get('text', '') for item in result.content if isinstance(item, dict))
            return json.loads(text)
        finally:
            current_tool_context.reset(token)

    async def generate(self, messages, config):
        response = await self.client.post('/api/chat', json={'model': config['model'], 'messages': messages,
            'stream': False, 'options': {'temperature': 0, 'seed': config['seed'],
                'num_ctx': config['num_ctx'], 'num_predict': config['num_predict']}})
        response.raise_for_status()
        return response.json()

    async def close(self):
        await self.client.aclose()
