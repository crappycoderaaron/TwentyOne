import json
from pathlib import Path
from tqdm import tqdm
from src.rag import embed_text, get_chroma

CONVERSATIONS_FILE = Path("/app/cleaned/cleaned_conversations.json")
DOCUMENTS_DIR      = Path("/app/rag/documents")
ISSUES_FILE        = Path("/app/rag/coding_issues/log.jsonl")

CHUNK_WORDS   = 100
CHUNK_OVERLAP = 20
MIN_CHARS     = 40


def chunk_text(text: str) -> list[str]:
    words = text.split()
    if len(words) <= CHUNK_WORDS:
        return [text] if text.strip() else []
    chunks, start = [], 0
    while start < len(words):
        chunks.append(" ".join(words[start:start + CHUNK_WORDS]))
        start += CHUNK_WORDS - CHUNK_OVERLAP
    return chunks


def robust_embed(text: str) -> list[tuple[str, list]]:
    text = text.strip()
    if not text:
        return []
    try:
        return [(text, embed_text(text))]
    except Exception:
        if len(text) <= MIN_CHARS:
            return []
        mid = len(text) // 2
        sp = text.rfind(" ", 0, mid) or mid
        return robust_embed(text[:sp]) + robust_embed(text[sp:])


def get_existing_ids(collection) -> set:
    try:
        return set(collection.get()["ids"])
    except Exception:
        return set()


def process_source(items, id_prefix, collection, label) -> int:
    existing = get_existing_ids(collection)
    to_add = []
    counter = 0
    for meta, text in items:
        for chunk in chunk_text(text):
            cid = f"{id_prefix}-{counter}"
            counter += 1
            if cid not in existing:
                to_add.append((cid, chunk, meta))
    if not to_add:
        print(f"{label}: up to date.")
        return 0
    saved = 0
    with tqdm(total=len(to_add), desc=label, unit="chunk") as pbar:
        for cid, chunk, meta in to_add:
            for text_piece, embedding in robust_embed(chunk):
                collection.upsert(ids=[cid], documents=[text_piece],
                                  metadatas=[meta], embeddings=[embedding])
                saved += 1
            pbar.update(1)
    print(f"{label}: saved {saved} chunks.")
    return saved


def run_ingest() -> dict:
    client = get_chroma()
    results = {}

    if CONVERSATIONS_FILE.exists():
        pairs = json.loads(CONVERSATIONS_FILE.read_text(encoding="utf-8"))
        items = [({"source": "conversation_history", "pair_index": i},
                  f"Q: {p['user']}\nA: {p['assistant']}")
                 for i, p in enumerate(pairs)]
        results["conversations"] = process_source(
            items, "conv", client.get_or_create_collection("conversations"),
            "Conversations")
    else:
        results["conversations"] = 0

    doc_items = []
    if DOCUMENTS_DIR.exists():
        for f in DOCUMENTS_DIR.glob("*"):
            if f.suffix.lower() in (".txt", ".md"):
                doc_items.append(({"source": f.name},
                                  f.read_text(encoding="utf-8", errors="ignore")))
            elif f.suffix.lower() == ".pdf":
                from pypdf import PdfReader
                text = "\n".join(p.extract_text() or ""
                                 for p in PdfReader(str(f)).pages)
                doc_items.append(({"source": f.name}, text))
    results["documents"] = process_source(
        doc_items, "doc", client.get_or_create_collection("documents"), "Documents")

    issue_items = []
    if ISSUES_FILE.exists():
        for i, line in enumerate(ISSUES_FILE.read_text(encoding="utf-8").splitlines()):
            if not line.strip():
                continue
            try:
                e = json.loads(line)
                text = (f"Error: {e.get('error','')}\n"
                        f"Cause: {e.get('cause','')}\n"
                        f"Fix: {e.get('fix','')}")
                issue_items.append(({"source": "coding_issues_log"}, text))
            except json.JSONDecodeError:
                print(f"  WARNING: line {i+1} is not valid JSON")
    results["coding_issues"] = process_source(
        issue_items, "issue", client.get_or_create_collection("coding_issues"),
        "Coding issues")

    return results