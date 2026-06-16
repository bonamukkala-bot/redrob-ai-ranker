# src/embedder.py — Semantic similarity using sentence-transformers

from sentence_transformers import SentenceTransformer
import numpy as np

# Lightweight but powerful model — runs fully offline
MODEL_NAME = "all-MiniLM-L6-v2"
_model = None


def get_model():
    global _model
    if _model is None:
        print("  [Embedder] Loading sentence-transformer model...")
        _model = SentenceTransformer(MODEL_NAME)
    return _model


def embed_text(text: str) -> np.ndarray:
    model = get_model()
    return model.encode(text, normalize_embeddings=True)


def embed_batch(texts: list) -> np.ndarray:
    model = get_model()
    return model.encode(
        texts,
        normalize_embeddings=True,
        batch_size=256,          # process 256 at a time
        show_progress_bar=True   # shows progress
    )


def cosine_similarity(a: np.ndarray, b: np.ndarray) -> float:
    return float(np.dot(a, b))


# Pre-computed JD embedding (call once at startup)
JD_TEXT = """
Senior AI Engineer role requiring production experience with embeddings-based retrieval,
vector databases, hybrid search, semantic ranking, LLM integration, fine-tuning,
evaluation frameworks NDCG MRR MAP A/B testing, Python, NLP, information retrieval,
recommendation systems, sentence-transformers FAISS Pinecone Weaviate Qdrant.
5 to 9 years experience at product companies, not pure services firms.
Shipped end-to-end ML ranking search retrieval systems to real users at scale.
Strong opinions on retrieval hybrid vs dense, evaluation offline vs online.
"""

_jd_embedding = None


def get_jd_embedding():
    global _jd_embedding
    if _jd_embedding is None:
        _jd_embedding = embed_text(JD_TEXT)
    return _jd_embedding


def score_semantic_similarity(candidate: dict) -> float:
    """Compute semantic similarity between candidate profile and JD."""
    profile = candidate.get("profile", {})

    # Build rich candidate text
    parts = [
        profile.get("headline", ""),
        profile.get("summary", ""),
        profile.get("current_title", ""),
    ]

    for exp in candidate.get("career_history", [])[:4]:
        parts.append(exp.get("title", ""))
        parts.append(exp.get("description", "")[:300])

    for skill in candidate.get("skills", [])[:15]:
        if isinstance(skill, dict):
            parts.append(skill.get("name", ""))
        elif isinstance(skill, str):
            parts.append(skill)

    candidate_text = " ".join(p for p in parts if p).strip()

    if not candidate_text:
        return 0.0

    jd_emb = get_jd_embedding()
    cand_emb = embed_text(candidate_text)
    sim = cosine_similarity(jd_emb, cand_emb)

    # Normalize to 0-1 range (cosine similarity is already -1 to 1,
    # but for normalized embeddings typically 0 to 1 for similar texts)
    return max(0.0, min(float(sim), 1.0))