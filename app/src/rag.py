import chromadb
from src.models import get_embed_model
from src.config import CHROMA_HOST, CHROMA_PORT

TOP_K = 3
_chroma_client = None


def get_chroma():
    global _chroma_client
    if _chroma_client is None:
        _chroma_client = chromadb.HttpClient(host=CHROMA_HOST, port=CHROMA_PORT)
    return _chroma_client


def embed_text(text: str) -> list[float]:
    result = get_embed_model().embed(text)
    return result[0] if isinstance(result[0], list) else result


def retrieve(question: str) -> str:
    qe = embed_text(question)
    client = get_chroma()
    sections = []
    for name, label in [
        ("conversations", "Past Conversations"),
        ("documents",     "Documents"),
        ("coding_issues", "Coding Issues"),
    ]:
        try:
            col = client.get_collection(name)
            docs = col.query(query_embeddings=[qe], n_results=TOP_K)["documents"][0]
            if docs:
                sections.append(f"[{label}]\n" + "\n---\n".join(docs))
        except Exception:
            continue
    return "\n\n".join(sections)