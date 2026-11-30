# app/ingestion/chunking/project_map.py
# CODEBASE-FEATURE (Stage 10): one extra chunk that LISTS the project.
"""
WHY: top-5 retrieval answers "what does take_token do?" well, but "which files handle X?" or "what is in this project?"
needs a wide view, and no single code chunk has it. The map is that wide view: every file path, its language and the
names of what it defines (classes, functions), taken from the symbols the AST chunker already found. No LLM call.

The map is ordinary text, so it is searched like any chunk (dense + BM25) and only reaches the prompt when a question
is close to it ("which files", "what modules"). It is split into several chunks when the project is big, so each one
fits the chunk size. `chunk_kind="project_map"`, no line numbers, and no `file_path` (it describes many files).
"""

import tiktoken
from langchain_core.documents import Document

MAX_NAMES_PER_FILE = 12


def _line(file_path: str, language: str | None, names: list[str]) -> str:
    label = f"{file_path} ({language})" if language else file_path
    shown = names[:MAX_NAMES_PER_FILE]
    extra = f", +{len(names) - len(shown)} more" if len(names) > len(shown) else ""
    return f"{label}: {', '.join(shown)}{extra}" if shown else label


def build_project_map(chunks: list[Document], chunk_size: int = 512, encoding_name: str = "cl100k_base") -> list[Document]:
    """The map chunk(s) for a project, from its already-made chunks (empty list if there is nothing to map)."""
    files: dict[str, dict] = {}
    for chunk in chunks:
        metadata = chunk.metadata
        path = metadata.get("file_path")
        if not path:
            continue
        entry = files.setdefault(path, {"language": metadata.get("language"), "names": []})
        for symbol in metadata.get("symbols") or []:
            if symbol not in entry["names"]:
                entry["names"].append(symbol)
    if not files:
        return []

    encoding = tiktoken.get_encoding(encoding_name)
    base = next(c.metadata for c in chunks if c.metadata.get("file_path"))
    shared = {k: v for k, v in base.items()
              if k in ("document_id", "uploaded_by", "source_name", "doc_type", "mime_type", "document_hash", "created_at", "source")}

    title = f"Project map: {len(files)} files, with the classes and functions each one defines."
    lines = [_line(path, entry["language"], entry["names"]) for path, entry in sorted(files.items())]

    groups: list[list[str]] = [[]]
    used = len(encoding.encode(title))
    for line in lines:
        cost = len(encoding.encode(line)) + 1
        if groups[-1] and used + cost > chunk_size:
            groups.append([])
            used = len(encoding.encode(title))
        groups[-1].append(line)
        used += cost

    total = len(groups)
    return [
        Document(
            page_content="\n".join([title + (f" (part {i} of {total})" if total > 1 else ""), *group]),
            metadata={**shared, "chunk_kind": "project_map", "chunker": "project_map"},
        )
        for i, group in enumerate(groups, start=1)
    ]
