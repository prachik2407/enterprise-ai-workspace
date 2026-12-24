"""Optional local MiniLM vector index. SQL controls which IDs can be returned."""

from functools import lru_cache
from threading import RLock

from app import config

index_lock = RLock()


@lru_cache(maxsize=1)
def model():
    if config.PORTFOLIO:
        from app.ai.embeddings.compact import MiniLM

        return MiniLM()
    from app.ai.embeddings.huggingface_embeddings import HuggingFaceEmbeddingService

    return HuggingFaceEmbeddingService("sentence-transformers/all-MiniLM-L6-v2")


@lru_cache(maxsize=1)
def collection():
    import chromadb
    from chromadb.config import Settings

    if config.PORTFOLIO:
        # One process, disposable index. SQL always determines visible data.
        client = chromadb.EphemeralClient(settings=Settings(anonymized_telemetry=False))
    else:
        client = chromadb.PersistentClient(
            path=str(config.DATA / "chroma"),
            settings=Settings(anonymized_telemetry=False),
        )
    col = client.get_or_create_collection(
        "eaw_minilm_v1", embedding_function=None, metadata={"hnsw:space": "cosine"}
    )
    return col


def remove(owner, doc_id):
    if config.PORTFOLIO and not collection.cache_info().currsize:
        return
    with index_lock:
        col = collection()
        col.delete(where={"$and": [{"owner": owner}, {"document": doc_id}]})


def nearest(owner, passages):
    """Index missing passages on first query. Never use text from Chroma as an answer."""
    with index_lock:
        encoder, col = model(), collection()
        for doc_id in {p["document_id"] for p in passages}:
            where = {"$and": [{"owner": owner}, {"document": doc_id}]}
            present = set(col.get(where=where, include=[])["ids"])
            missing = [
                p
                for p in passages
                if p["document_id"] == doc_id and p["key"] not in present
            ]
            for start in range(0, len(missing), 64):
                batch = missing[start : start + 64]
                embeddings = encoder.embed_texts([p["text"] for p in batch])
                col.upsert(
                    ids=[p["key"] for p in batch],
                    embeddings=embeddings,
                    metadatas=[{"owner": owner, "document": doc_id} for _ in batch],
                )
        return encoder, col


def search(owner, passages, question):
    with index_lock:
        return _search(owner, passages, question)


def _search(owner, passages, question):
    model, col = nearest(owner, passages)
    docs = list({p["document_id"] for p in passages})
    results = col.query(
        query_embeddings=[model.embed_text(question)],
        n_results=min(8, len(passages)),
        where={"$and": [{"owner": owner}, {"document": {"$in": docs}}]},
        include=["distances"],
    )
    allowed = {p["key"] for p in passages}
    return {
        key: max(0, 1 - dist)
        for key, dist in zip(results["ids"][0], results["distances"][0])
        if key in allowed and dist <= 0.58
    }
