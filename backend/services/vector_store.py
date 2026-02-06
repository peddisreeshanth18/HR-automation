"""Vector Store Service with Qdrant for persistent storage."""
from typing import List, Dict, Optional, Any
import numpy as np
from qdrant_client import QdrantClient
from qdrant_client.models import Distance, VectorParams, PointStruct
from config import settings


class VectorStore:
    """Vector store using Qdrant for persistent storage with in-memory fallback."""
    
    def __init__(self):
        self._client = None
        self._use_qdrant = False
        self._resumes: Dict[str, Dict] = {}  # Fallback in-memory storage
        self._jobs: Dict[str, Dict] = {}
        self._initialized = False
    
    @property
    def client(self):
        """Get or create Qdrant client."""
        if self._client is None:
            try:
                self._client = QdrantClient(
                    host=settings.QDRANT_HOST,
                    port=settings.QDRANT_PORT,
                    timeout=5
                )
                # Test connection
                self._client.get_collections()
                self._use_qdrant = True
                print(f"🗄️ Connected to Qdrant at {settings.QDRANT_HOST}:{settings.QDRANT_PORT}")
            except Exception as e:
                print(f"⚠️ Qdrant not available ({e}), using in-memory storage")
                self._use_qdrant = False
        return self._client
    
    def get_collections(self):
        """Get collections (for health check)."""
        if self._use_qdrant and self._client:
            return self._client.get_collections()
        # Fallback
        class Collections:
            collections = []
        return Collections()
    
    def initialize_collections(self):
        """Create Qdrant collections if they don't exist."""
        # Try to connect
        _ = self.client
        
        if not self._use_qdrant:
            self._initialized = True
            return
        
        try:
            # Create resumes collection
            collections = [c.name for c in self._client.get_collections().collections]
            
            if settings.QDRANT_COLLECTION_RESUMES not in collections:
                self._client.create_collection(
                    collection_name=settings.QDRANT_COLLECTION_RESUMES,
                    vectors_config=VectorParams(
                        size=settings.EMBEDDING_DIMENSION,
                        distance=Distance.COSINE
                    )
                )
                print(f"✅ Created collection: {settings.QDRANT_COLLECTION_RESUMES}")
            
            if settings.QDRANT_COLLECTION_JOBS not in collections:
                self._client.create_collection(
                    collection_name=settings.QDRANT_COLLECTION_JOBS,
                    vectors_config=VectorParams(
                        size=settings.EMBEDDING_DIMENSION,
                        distance=Distance.COSINE
                    )
                )
                print(f"✅ Created collection: {settings.QDRANT_COLLECTION_JOBS}")
            
            self._initialized = True
            
        except Exception as e:
            print(f"⚠️ Failed to initialize Qdrant collections: {e}")
            self._use_qdrant = False
            self._initialized = True
    
    def add_resume(
        self,
        resume_id: str,
        embedding: List[float],
        metadata: Dict[str, Any]
    ) -> str:
        """Add a resume to the store."""
        if self._use_qdrant:
            try:
                # Clean metadata for Qdrant (no None values, convert lists to strings if needed)
                clean_metadata = {}
                for key, value in metadata.items():
                    if value is not None:
                        if isinstance(value, list):
                            clean_metadata[key] = ", ".join(str(v) for v in value) if value else ""
                        else:
                            clean_metadata[key] = value
                
                self._client.upsert(
                    collection_name=settings.QDRANT_COLLECTION_RESUMES,
                    points=[PointStruct(
                        id=resume_id,
                        vector=embedding,
                        payload=clean_metadata
                    )]
                )
                return resume_id
            except Exception as e:
                print(f"⚠️ Qdrant upsert failed: {e}, falling back to memory")
        
        # Fallback to in-memory
        self._resumes[resume_id] = {"vector": embedding, "metadata": metadata}
        return resume_id
    
    def add_job(
        self,
        job_id: str,
        embedding: List[float],
        metadata: Dict[str, Any]
    ) -> str:
        """Add a job to the store."""
        if self._use_qdrant:
            try:
                clean_metadata = {}
                for key, value in metadata.items():
                    if value is not None:
                        if isinstance(value, list):
                            clean_metadata[key] = ", ".join(str(v) for v in value) if value else ""
                        else:
                            clean_metadata[key] = value
                
                self._client.upsert(
                    collection_name=settings.QDRANT_COLLECTION_JOBS,
                    points=[PointStruct(
                        id=job_id,
                        vector=embedding,
                        payload=clean_metadata
                    )]
                )
                return job_id
            except Exception as e:
                print(f"⚠️ Qdrant job upsert failed: {e}")
        
        self._jobs[job_id] = {"vector": embedding, "metadata": metadata}
        return job_id
    
    def _cosine_similarity(self, v1: List[float], v2: List[float]) -> float:
        """Calculate cosine similarity between two vectors."""
        a = np.array(v1)
        b = np.array(v2)
        return float(np.dot(a, b) / (np.linalg.norm(a) * np.linalg.norm(b)))
    
    def search_similar_resumes(
        self,
        query_vector: List[float],
        top_k: int = 10,
        filter_conditions: Optional[Dict] = None
    ) -> List[Dict]:
        """Search for similar resumes."""
        if self._use_qdrant:
            try:
                results = self._client.search(
                    collection_name=settings.QDRANT_COLLECTION_RESUMES,
                    query_vector=query_vector,
                    limit=top_k
                )
                return [
                    {
                        "id": str(r.id),
                        "score": r.score,
                        "metadata": r.payload
                    }
                    for r in results
                ]
            except Exception as e:
                print(f"⚠️ Qdrant search failed: {e}")
        
        # Fallback to in-memory search
        results = []
        for resume_id, data in self._resumes.items():
            score = self._cosine_similarity(query_vector, data["vector"])
            results.append({
                "id": resume_id,
                "score": score,
                "metadata": data["metadata"]
            })
        results.sort(key=lambda x: x["score"], reverse=True)
        return results[:top_k]
    
    def get_resume(self, resume_id: str) -> Optional[Dict]:
        """Get a resume by ID."""
        if self._use_qdrant:
            try:
                results = self._client.retrieve(
                    collection_name=settings.QDRANT_COLLECTION_RESUMES,
                    ids=[resume_id]
                )
                if results:
                    return {
                        "id": str(results[0].id),
                        "vector": results[0].vector,
                        "metadata": results[0].payload
                    }
            except Exception as e:
                print(f"⚠️ Qdrant retrieve failed: {e}")
        
        # Fallback
        if resume_id in self._resumes:
            return {
                "id": resume_id,
                "vector": self._resumes[resume_id]["vector"],
                "metadata": self._resumes[resume_id]["metadata"]
            }
        return None
    
    def get_job(self, job_id: str) -> Optional[Dict]:
        """Get a job by ID."""
        if self._use_qdrant:
            try:
                results = self._client.retrieve(
                    collection_name=settings.QDRANT_COLLECTION_JOBS,
                    ids=[job_id]
                )
                if results:
                    return {
                        "id": str(results[0].id),
                        "vector": results[0].vector,
                        "metadata": results[0].payload
                    }
            except Exception as e:
                print(f"⚠️ Qdrant job retrieve failed: {e}")
        
        if job_id in self._jobs:
            return {
                "id": job_id,
                "vector": self._jobs[job_id]["vector"],
                "metadata": self._jobs[job_id]["metadata"]
            }
        return None
    
    def get_all_resumes(self) -> List[Dict]:
        """Get all resumes."""
        if self._use_qdrant:
            try:
                results = self._client.scroll(
                    collection_name=settings.QDRANT_COLLECTION_RESUMES,
                    limit=1000
                )[0]
                return [
                    {
                        "id": str(r.id),
                        "vector": r.vector,
                        "metadata": r.payload
                    }
                    for r in results
                ]
            except Exception as e:
                print(f"⚠️ Qdrant scroll failed: {e}")
        
        return [
            {"id": rid, "vector": data["vector"], "metadata": data["metadata"]}
            for rid, data in self._resumes.items()
        ]
    
    def delete_resume(self, resume_id: str) -> bool:
        """Delete a resume."""
        if self._use_qdrant:
            try:
                self._client.delete(
                    collection_name=settings.QDRANT_COLLECTION_RESUMES,
                    points_selector=[resume_id]
                )
                return True
            except Exception as e:
                print(f"⚠️ Qdrant delete failed: {e}")
        
        if resume_id in self._resumes:
            del self._resumes[resume_id]
            return True
        return False


# Singleton instance
vector_store = VectorStore()
