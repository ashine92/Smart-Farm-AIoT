"""
RAG Pipeline - Document ingestion, chunking, embedding, and semantic search.
"""

import logging
from typing import List, Dict, Any, Optional

import chromadb
from chromadb.config import Settings
import fitz  # PyMuPDF

from app.core.config import get_settings

logger = logging.getLogger(__name__)


class RAGPipeline:
    """Retrieval-Augmented Generation pipeline using ChromaDB."""

    def __init__(self) -> None:
        self.settings = get_settings()
        
        # Initialize ChromaDB client
        self.chroma_client = chromadb.HttpClient(
            host=self.settings.chroma_host,
            port=self.settings.chroma_port,
            settings=Settings(allow_reset=True)
        )
        
        # Using nomic-embed-text from local Ollama via chromadb default ollama embedding function if supported
        # Or using a simple sentence-transformer fallback
        from chromadb.utils.embedding_functions import DefaultEmbeddingFunction
        
        # Since we use ollama, let's use the ollama embedding function
        from chromadb.utils.embedding_functions import OllamaEmbeddingFunction
        try:
            self.embedding_function = OllamaEmbeddingFunction(
                url=self.settings.ollama_host,
                model_name="nomic-embed-text"
            )
        except Exception as e:
            logger.warning(f"Failed to load Ollama embedding function, falling back to default: {e}")
            self.embedding_function = DefaultEmbeddingFunction()

        self.collection = self.chroma_client.get_or_create_collection(
            name=self.settings.chroma_collection,
            embedding_function=self.embedding_function
        )

    def extract_text_from_pdf(self, pdf_path: str) -> str:
        """Extract all text from a PDF document."""
        text = ""
        try:
            doc = fitz.open(pdf_path)
            for page in doc:
                text += page.get_text("text") + "\n\n"
            doc.close()
        except Exception as e:
            logger.error(f"Failed to read PDF {pdf_path}: {e}")
        return text

    def chunk_text(self, text: str, chunk_size: int = 1000, overlap: int = 100) -> List[str]:
        """Split text into manageable chunks with overlap."""
        chunks = []
        if not text:
            return chunks

        # Simple character-based chunking
        start = 0
        text_len = len(text)
        
        while start < text_len:
            end = min(start + chunk_size, text_len)
            
            # Try to find a natural break point (e.g., paragraph or period) near the end
            if end < text_len:
                break_point = text.rfind("\n\n", start, end)
                if break_point == -1:
                    break_point = text.rfind(". ", start, end)
                
                if break_point != -1 and break_point > start + (chunk_size // 2):
                    end = break_point + 1 # Include the period or newline
                    
            chunks.append(text[start:end].strip())
            
            # Move start forward, accounting for overlap
            start = end - overlap

        return [c for c in chunks if c]

    async def ingest_document(
        self, 
        file_path: str, 
        doc_id: str, 
        metadata: Optional[Dict[str, Any]] = None
    ) -> int:
        """
        Process a document and store its chunks in the vector database.
        Returns the number of chunks added.
        """
        if file_path.lower().endswith(".pdf"):
            text = self.extract_text_from_pdf(file_path)
        else:
            with open(file_path, 'r', encoding='utf-8') as f:
                text = f.read()

        chunks = self.chunk_text(text)
        if not chunks:
            return 0

        # Create IDs and Metadata for chunks
        ids = [f"{doc_id}_chunk_{i}" for i in range(len(chunks))]
        metadatas = []
        base_meta = metadata or {}
        for i in range(len(chunks)):
            meta = base_meta.copy()
            meta.update({"doc_id": doc_id, "chunk_index": i})
            metadatas.append(meta)

        self.collection.add(
            documents=chunks,
            ids=ids,
            metadatas=metadatas
        )
        
        logger.info(f"Ingested document {doc_id} with {len(chunks)} chunks.")
        return len(chunks)

    async def search(
        self, 
        query: str, 
        limit: int = 3, 
        doc_ids: Optional[List[str]] = None
    ) -> List[Dict[str, Any]]:
        """Search the vector database for relevant chunks with doc_ids filtering and local fallback."""
        try:
            where_filter = None
            if doc_ids and len(doc_ids) > 0:
                if len(doc_ids) == 1:
                    where_filter = {"doc_id": doc_ids[0]}
                else:
                    where_filter = {"doc_id": {"$in": doc_ids}}

            results = self.collection.query(
                query_texts=[query],
                n_results=limit,
                where=where_filter if where_filter else None
            )
            
            # Format results
            formatted_results = []
            if results and results.get('documents') and len(results['documents']) > 0:
                for i in range(len(results['documents'][0])):
                    formatted_results.append({
                        "content": results['documents'][0][i],
                        "metadata": results['metadatas'][0][i] if results.get('metadatas') else {},
                        "distance": results['distances'][0][i] if results.get('distances') else 0.0,
                        "source_title": results['metadatas'][0][i].get("title", "Cơ sở tri thức SATY") if results.get('metadatas') else "Cơ sở tri thức SATY"
                    })
            
            if formatted_results:
                return formatted_results

        except Exception as e:
            logger.warning(f"Vector search failed or empty ({e}), using local knowledge base fallback.")

        # Local File Fallback: search in knowledge_base markdown files
        try:
            import os
            base_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..", "knowledge_base"))
            fallback_results = []
            if os.path.exists(base_dir):
                for root, _, files in os.walk(base_dir):
                    for file in files:
                        if file.endswith(".md"):
                            file_path = os.path.join(root, file)
                            with open(file_path, "r", encoding="utf-8") as f:
                                content = f.read()
                            
                            # Simple keyword overlap scoring
                            query_words = [w.lower() for w in query.split() if len(w) > 2]
                            content_lower = content.lower()
                            match_count = sum(1 for w in query_words if w in content_lower)
                            
                            if match_count > 0:
                                fallback_results.append({
                                    "content": content[:1500], # Take relevant excerpt
                                    "metadata": {"title": file, "doc_id": file},
                                    "distance": 0.1,
                                    "source_title": f"Tài liệu: {file}"
                                })
            return fallback_results[:limit]
        except Exception as err:
            logger.error(f"Fallback knowledge search error: {err}")
            return []

