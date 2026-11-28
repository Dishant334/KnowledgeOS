# tests/test_project_map.py
# Stage 10: the project-map chunk (pure functions + the zip chunker with the setting on/off). No Qdrant, no LLM.

import io
import zipfile

from langchain_core.documents import Document

from app.core.config import settings
from app.ingestion.chunking.model import ChunkingConfig
from app.ingestion.chunking.project_map import build_project_map
from app.ingestion.chunking.strategies import ProjectChunkingStrategy


def chunk(path, symbols=(), language="python"):
    return Document(page_content="x", metadata={"file_path": path, "language": language, "symbols": list(symbols),
                                                "document_id": "7", "uploaded_by": "1", "source_name": "p.zip"})


def test_map_lists_every_file_with_its_symbols_sorted():
    maps = build_project_map([chunk("b.py", ["beta"]), chunk("a.py", ["alpha", "Gamma.one"]), chunk("a.py", ["alpha", "more"])])
    assert len(maps) == 1
    lines = maps[0].page_content.splitlines()
    assert lines[0].startswith("Project map: 2 files")
    assert lines[1] == "a.py (python): alpha, Gamma.one, more"        # merged, de-duplicated, in order
    assert lines[2] == "b.py (python): beta"


def test_map_chunk_is_marked_and_keeps_ownership_but_has_no_file_or_lines():
    meta = build_project_map([chunk("a.py", ["alpha"])])[0].metadata
    assert meta["chunk_kind"] == "project_map"
    assert meta["uploaded_by"] == "1" and meta["document_id"] == "7"      # the per-user filter still works
    assert "file_path" not in meta and "start_line" not in meta


def test_a_big_project_is_split_and_every_file_is_listed_once():
    chunks = [chunk(f"pkg/module_{i:03}.py", [f"function_number_{i}_{j}" for j in range(8)]) for i in range(120)]
    maps = build_project_map(chunks, chunk_size=200)
    assert len(maps) > 1
    text = "\n".join(m.page_content for m in maps)
    assert all(f"pkg/module_{i:03}.py" in text for i in range(120))
    assert text.count("pkg/module_000.py") == 1
    assert "part 1 of" in maps[0].page_content


def test_a_file_with_many_names_is_shortened_and_nothing_to_map_gives_nothing():
    line = build_project_map([chunk("a.py", [f"f{i}" for i in range(30)])])[0].page_content.splitlines()[1]
    assert line.endswith("+18 more")
    assert build_project_map([]) == []
    assert build_project_map([Document(page_content="x", metadata={})]) == []


def test_files_without_symbols_are_still_listed():
    maps = build_project_map([chunk("README.md", language="markdown")])
    assert "README.md (markdown)" in maps[0].page_content


def _documents():
    code = "def alpha():\n    return 1\n\n\nclass Beta:\n    def run(self):\n        return 2\n"
    return [Document(page_content=code, metadata={"file_path": "src/app.py", "language": "python", "tier": "code",
                                                  "source_name": "p.zip", "uploaded_by": "1", "document_id": "7"})]


def test_the_zip_chunker_adds_the_map_only_when_the_setting_is_on(monkeypatch):
    strategy = ProjectChunkingStrategy(ChunkingConfig())
    monkeypatch.setattr(settings, "code_project_map", False)
    assert not [c for c in strategy.split_batch(_documents()) if c.metadata.get("chunk_kind")]
    monkeypatch.setattr(settings, "code_project_map", True)
    out = strategy.split_batch(_documents())
    maps = [c for c in out if c.metadata.get("chunk_kind") == "project_map"]
    assert len(maps) == 1 and "src/app.py (python)" in maps[0].page_content
    assert "alpha" in maps[0].page_content and "Beta" in maps[0].page_content   # symbols come from the AST chunks


def test_a_failing_map_never_fails_the_project(monkeypatch):
    from app.ingestion.chunking import strategies
    monkeypatch.setattr(settings, "code_project_map", True)
    monkeypatch.setattr(strategies, "build_project_map", lambda *a, **k: 1 / 0)
    out = ProjectChunkingStrategy(ChunkingConfig()).split_batch(_documents())
    assert out and not [c for c in out if c.metadata.get("chunk_kind")]


def test_imported_names_are_not_symbols():
    # the AST chunker used to list `logging`, `dataclass`... as what a file defines, which flooded the map
    from app.ingestion.chunking.ast_chunker import ast_chunks
    code = "import logging\nfrom dataclasses import dataclass\nimport os.path as p\n\n\ndef real():\n    return 1\n"
    chunks = ast_chunks(code, "python", "a.py", chunk_size=10, min_tokens=1, encoding_name="cl100k_base", header=False)
    names = [n for c in chunks for n in c.symbols]
    assert names == ["real"], names
