"""
Codebase Memory Indexer — v1 stub, full implementation in v2.

Run once per client on onboarding:
    python -m memory.indexer --repo /path/to/client/repo --client-id PROJ

This walks the repo, chunks source files, embeds them with
text-embedding-3-small, and stores in a ChromaDB collection.
The generate_code and generate_tests nodes query this index
to match the client's coding style.
"""

import os
import argparse
from pathlib import Path

CHROMA_PATH = os.environ.get("CHROMA_PATH", "./chroma_db")

# File extensions to index
INDEXABLE = {".py", ".js", ".ts", ".jsx", ".tsx", ".java", ".go", ".rb"}

# Dirs to skip
SKIP_DIRS = {
    ".git", "node_modules", "__pycache__", ".venv",
    "venv", "dist", "build", ".next", "coverage",
}


def chunk_file(content: str, max_chars: int = 1500) -> list[str]:
    """Splits file content into overlapping chunks."""
    lines  = content.splitlines(keepends=True)
    chunks = []
    current = []
    current_len = 0

    for line in lines:
        current.append(line)
        current_len += len(line)
        if current_len >= max_chars:
            chunks.append("".join(current))
            # 20% overlap
            overlap = int(len(current) * 0.2)
            current = current[-overlap:] if overlap else []
            current_len = sum(len(l) for l in current)

    if current:
        chunks.append("".join(current))

    return chunks


def index_codebase(repo_path: str, client_id: str):
    """
    Walks repo_path, chunks source files, embeds and stores in ChromaDB.
    Full implementation in v2 — requires:
        pip install chromadb openai
    """
    try:
        import chromadb
        from openai import OpenAI
    except ImportError:
        print("[indexer] chromadb / openai not installed — skipping indexing")
        print("[indexer] Run: pip install chromadb openai")
        return

    repo   = Path(repo_path)
    client = chromadb.PersistentClient(path=CHROMA_PATH)
    oai    = OpenAI(api_key=os.environ["OPENAI_API_KEY"])

    collection = client.get_or_create_collection(
        name=f"codebase_{client_id.lower()}",
        metadata={"client_id": client_id},
    )

    files_indexed = 0
    chunks_total  = 0

    for filepath in repo.rglob("*"):
        # skip non-source files and ignored dirs
        if filepath.suffix not in INDEXABLE:
            continue
        if any(skip in filepath.parts for skip in SKIP_DIRS):
            continue

        try:
            content = filepath.read_text(encoding="utf-8", errors="ignore")
        except Exception:
            continue

        if not content.strip():
            continue

        chunks = chunk_file(content)

        for i, chunk in enumerate(chunks):
            doc_id = f"{filepath.relative_to(repo)}::chunk{i}"

            # embed
            resp       = oai.embeddings.create(model="text-embedding-3-small", input=chunk)
            embedding  = resp.data[0].embedding

            collection.upsert(
                ids=[doc_id],
                embeddings=[embedding],
                documents=[chunk],
                metadatas=[{
                    "filepath": str(filepath.relative_to(repo)),
                    "chunk":    i,
                    "client":   client_id,
                }],
            )
            chunks_total += 1

        files_indexed += 1
        if files_indexed % 10 == 0:
            print(f"[indexer] Indexed {files_indexed} files, {chunks_total} chunks...")

    print(f"[indexer] Done — {files_indexed} files, {chunks_total} chunks → collection: codebase_{client_id.lower()}")


def query_memory(query: str, client_id: str, n_results: int = 3) -> str:
    """
    Query the codebase memory for relevant patterns.
    Returns formatted string for injection into codegen prompt.
    Called by generate_code and generate_tests nodes.
    """
    try:
        import chromadb
        from openai import OpenAI
    except ImportError:
        return "Memory index not available — using standard best practices."

    try:
        chroma = chromadb.PersistentClient(path=CHROMA_PATH)
        oai    = OpenAI(api_key=os.environ.get("OPENAI_API_KEY", ""))

        collection = chroma.get_collection(f"codebase_{client_id.lower()}")

        resp      = oai.embeddings.create(model="text-embedding-3-small", input=query)
        embedding = resp.data[0].embedding

        results = collection.query(
            query_embeddings=[embedding],
            n_results=n_results,
        )

        docs = results.get("documents", [[]])[0]
        if not docs:
            return "No relevant patterns found in memory index."

        formatted = "\n\n---\n\n".join(
            f"// From: {results['metadatas'][0][i].get('filepath', 'unknown')}\n{doc}"
            for i, doc in enumerate(docs)
        )
        return formatted

    except Exception as e:
        return f"Memory query failed ({e}) — using standard best practices."


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Index a client codebase into ChromaDB")
    parser.add_argument("--repo",      required=True, help="Path to client repo")
    parser.add_argument("--client-id", required=True, help="Client/project key e.g. PROJ")
    args = parser.parse_args()

    index_codebase(args.repo, args.client_id)
