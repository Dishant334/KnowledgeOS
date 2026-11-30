# app/ingestion/chunking/strategies.py

import logging
from bisect import bisect_left  # CODEBASE-FEATURE
from itertools import groupby

from langchain_core.documents import Document
from langchain_text_splitters import (
    RecursiveCharacterTextSplitter,
    HTMLHeaderTextSplitter,
    Language,  # CODEBASE-FEATURE
)

from app.ingestion.chunking.ast_chunker import ast_chunks  # CODEBASE-FEATURE
from app.ingestion.chunking.base import ChunkingStrategy
from app.ingestion.chunking.model import ChunkingConfig
from app.ingestion.chunking.project_map import build_project_map  # CODEBASE-FEATURE (Stage 10)

logger = logging.getLogger(__name__)


class RecursiveCharacterStrategy(ChunkingStrategy):
    """
    Base/fallback strategy. Token-aware (tiktoken), splits on
    paragraph -> line -> sentence -> word, falling back only when a
    larger separator can't produce a chunk under chunk_size.
    """

    def __init__(self, config: ChunkingConfig):
        self.config = config
        self._splitter = RecursiveCharacterTextSplitter.from_tiktoken_encoder(
            encoding_name=config.encoding_name,
            chunk_size=config.chunk_size,
            chunk_overlap=config.chunk_overlap,
            separators=["\n\n", "\n", ". ", " ", ""],
        )

    def split(self, document: Document) -> list[Document]:
        if not document.page_content or not document.page_content.strip():
            return []
        return self._splitter.split_documents([document])


class SlidePassthroughStrategy(ChunkingStrategy):
    """
    Strategy for SLIDES (PPTX). Assumes the loader already emits one
    Document per slide — a slide is treated as one coherent unit, not
    split further, since splitting bullet points apart usually loses
    meaning.

    Safeguard: if a single slide's content exceeds slide_max_tokens
    (rare — dense speaker notes, big tables pasted into a slide),
    falls back to a recursive split just for that slide so it doesn't
    silently exceed the embedding model's token limit.
    """

    def __init__(self, config: ChunkingConfig):
        self.config = config
        self._fallback_splitter = RecursiveCharacterTextSplitter.from_tiktoken_encoder(
            encoding_name=config.encoding_name,
            chunk_size=config.slide_max_tokens,
            chunk_overlap=config.chunk_overlap,
            separators=["\n\n", "\n", ". ", " ", ""],
        )

    def split(self, document: Document) -> list[Document]:
        if not document.page_content or not document.page_content.strip():
            return []

        token_count = self._fallback_splitter._length_function(document.page_content)
        if token_count <= self.config.slide_max_tokens:
            return [document]

        logger.debug(
            "Slide exceeds slide_max_tokens (%s > %s), falling back to recursive split (source=%s)",
            token_count,
            self.config.slide_max_tokens,
            document.metadata.get("source"),
        )
        return self._fallback_splitter.split_documents([document])


class TableChunkingStrategy(ChunkingStrategy):
    """
    Strategy for TABULAR (CSV/XLSX). Expects the loader to emit ONE
    Document PER ROW (with row content in page_content and a row
    index in metadata, e.g. metadata["row_index"]). Groups
    consecutive rows into chunks of rows_per_chunk, joined by
    newlines, preserving the row range in metadata.

    This is the one strategy that groups ACROSS multiple input
    Documents rather than splitting one — hence the split_batch
    override. split() on a single row-document just returns it
    unchanged (used only if called directly on one row).
    """

    def __init__(self, config: ChunkingConfig):
        self.config = config

    def split(self, document: Document) -> list[Document]:
        if not document.page_content or not document.page_content.strip():
            return []
        return [document]

    def split_batch(self, documents: list[Document]) -> list[Document]:
        rows = [d for d in documents if d.page_content and d.page_content.strip()]
        if not rows:
            return []

        chunks: list[Document] = []

        # A chunk must never mix rows of two different sheets (its sheet_name and
        # row range would be wrong), so chunk each run of rows from one sheet separately.
        # (CSV rows have no sheet_name: they all form one run.)
        for _, sheet_rows in groupby(rows, key=lambda row: row.metadata.get("sheet_name")):
            sheet_rows = list(sheet_rows)

            for start in range(0, len(sheet_rows), self.config.rows_per_chunk):
                group = sheet_rows[start : start + self.config.rows_per_chunk]

                merged_text = "\n".join(row.page_content for row in group)
                merged_metadata = dict(group[0].metadata)
                merged_metadata["row_start"] = group[0].metadata.get("row_index", start)
                merged_metadata["row_end"] = group[-1].metadata.get(
                    "row_index", start + len(group) - 1
                )
                merged_metadata.pop("row_index", None)  # no longer a single row

                chunks.append(Document(page_content=merged_text, metadata=merged_metadata))

        return chunks


class HTMLSpecificStrategy(ChunkingStrategy):
    """
    Strategy for HTML. Uses LangChain's HTMLHeaderTextSplitter, which
    splits on actual heading tags (h1/h2/h3) and attaches the heading
    hierarchy as metadata — meaningfully better than character
    splitting for markup with real structure.

    IMPORTANT: requires RAW HTML markup, not the plain-text output of
    the cleaning pipeline (which strips tags). Reads from
    metadata["raw_html"] — the loader must stash the original markup
    there before the cleaning stage strips it down to plain text.
    Falls back to treating page_content as-is (best-effort) if
    raw_html isn't present, but this will under-perform.

    After header-splitting, further splits any oversized section with
    the recursive splitter to keep chunks under chunk_size.
    """

    def __init__(self, config: ChunkingConfig):
        self.config = config
        self._header_splitter = HTMLHeaderTextSplitter(
            headers_to_split_on=list(config.html_headers_to_split_on)
        )
        self._size_splitter = RecursiveCharacterTextSplitter.from_tiktoken_encoder(
            encoding_name=config.encoding_name,
            chunk_size=config.chunk_size,
            chunk_overlap=config.chunk_overlap,
            separators=["\n\n", "\n", ". ", " ", ""],
        )

    def split(self, document: Document) -> list[Document]:
        raw_html = document.metadata.get("raw_html")

        if not raw_html:
            logger.warning(
                "HTMLSpecificStrategy: no raw_html in metadata (source=%s), "
                "falling back to page_content as-is",
                document.metadata.get("source"),
            )
            raw_html = document.page_content

        if not raw_html or not raw_html.strip():
            return []

        header_split_docs = self._header_splitter.split_text(raw_html)

        # Reattach original document metadata (source, page_number, etc.)
        # alongside the header metadata HTMLHeaderTextSplitter produced.
        for doc in header_split_docs:
            merged = dict(document.metadata)
            merged.update(doc.metadata)  # header hierarchy wins on key overlap
            doc.metadata = merged

        # Enforce chunk_size — a section between two headers can still
        # be arbitrarily long.
        return self._size_splitter.split_documents(header_split_docs)

# CODEBASE-FEATURE (Stage 2) -------------------------------------------------------
# Our language names (policy.py) -> LangChain's Language enum.
_CODE_LANGUAGES = {
    "python": Language.PYTHON,
    "javascript": Language.JS,
    "typescript": Language.TS,
    "java": Language.JAVA,
    "c": Language.C,
    "cpp": Language.CPP,
}


class CodeChunkingStrategy(ChunkingStrategy):
    """
    First, simple strategy for SOURCE CODE (one Document per file).

    Token-aware like the prose splitter, but it tries to cut at the language's
    own boundaries first (class / function / method keywords), then blank lines,
    then lines. Two settings matter for code:
      - strip_whitespace=False: the default strips each chunk, which would delete
        the indentation of a chunk's first line and change what Python code means.
      - the splitter for a language is built once and reused.

    Known weakness (measured in Stage 5, fixed by tree-sitter in Stage 6): the
    separators are keyword-and-whitespace patterns, not a parse tree, so e.g. a
    method indented with 4 spaces is not recognised as a boundary. Chunks may
    start mid-class. They are still never reformatted.
    """

    def __init__(self, config: ChunkingConfig, mode: str | None = None, header: bool | None = None):
        from app.core.config import settings

        self.config = config
        # Stage 6: "ast" (tree-sitter, falling back per file) or "splitter" (Stage 2 only). Defaults come from settings.
        self.mode = mode if mode is not None else settings.code_chunker
        self.header = header if header is not None else settings.code_chunk_header
        self._splitters: dict[str, RecursiveCharacterTextSplitter] = {}

    def _splitter_for(self, language: str) -> RecursiveCharacterTextSplitter:
        if language not in self._splitters:
            separators = RecursiveCharacterTextSplitter.get_separators_for_language(_CODE_LANGUAGES[language])
            self._splitters[language] = RecursiveCharacterTextSplitter.from_tiktoken_encoder(
                encoding_name=self.config.encoding_name,
                chunk_size=self.config.chunk_size,
                chunk_overlap=self.config.chunk_overlap,
                separators=separators,
                strip_whitespace=False,
            )
        return self._splitters[language]

    def split(self, document: Document) -> list[Document]:
        if not document.page_content or not document.page_content.strip():
            return []
        language = document.metadata.get("language")
        if language not in _CODE_LANGUAGES:
            raise ValueError(f"CodeChunkingStrategy needs a known 'language' in metadata, got {language!r}")
        if self.mode == "ast":
            produced = ast_chunks(
                document.page_content,
                language,
                document.metadata.get("file_path") or document.metadata.get("source") or "",
                chunk_size=self.config.chunk_size,
                min_tokens=self.config.code_min_chunk_tokens,
                encoding_name=self.config.encoding_name,
                header=self.header,
            )
            if produced is not None:        # None = the tree cannot be used for this file: fall through to the splitter
                return [
                    Document(
                        page_content=c.text,
                        metadata={**document.metadata, "start_line": c.start_line, "end_line": c.end_line, "symbols": c.symbols, "chunker": "ast"},
                    )
                    for c in produced
                ]

        chunks = self._splitter_for(language).split_documents([document])
        for chunk in add_line_numbers(document.page_content, chunks):
            chunk.metadata["chunker"] = "splitter"
        return chunks


def add_line_numbers(source: str, chunks: list[Document]) -> list[Document]:
    """
    Adds `start_line` / `end_line` (1-based, inclusive) to each chunk's metadata: the lines of `source` it covers.

    We do not use LangChain's `add_start_index`: measured on repetitive code it gave a wrong offset for 3 of 154
    chunks. Instead we search for each chunk's text ourselves. Chunks arrive in file order and each one starts
    inside (or right after) the previous one, so the search starts after the previous chunk's start and, first,
    only looks as far as the previous chunk's end. If two identical blocks sit inside that window the earlier one
    wins, so a repeated block can be off by one block (never outside the file). A chunk that cannot be found
    simply gets no line numbers.

    Leading/trailing newlines of a chunk are ignored when counting: the splitter keeps the separator, so a chunk
    often starts with the "\n" that ends the PREVIOUS line.
    """
    newline_at = [i for i, char in enumerate(source) if char == "\n"]

    def line_of(index: int) -> int:
        return bisect_left(newline_at, index) + 1   # newlines before this character, plus one

    previous_start, previous_end = -1, 0
    for chunk in chunks:
        text = chunk.page_content
        start = source.find(text, previous_start + 1, previous_end + len(text))
        if start == -1:
            start = source.find(text, previous_start + 1)
        if start == -1:
            continue

        content = text.rstrip("\r\n")
        first = start + (len(text) - len(text.lstrip("\r\n")))
        last = start + len(content) - 1
        if first > last:                      # a chunk made only of newlines
            first = last = start
        chunk.metadata["start_line"] = line_of(first)
        chunk.metadata["end_line"] = line_of(last)
        previous_start, previous_end = start, start + len(text)
    return chunks


class ProjectChunkingStrategy(ChunkingStrategy):
    """
    CODEBASE-FEATURE (Stage 9): the chunker for a project zip. The zip loader gives one Document per file with a
    `tier`; each file is chunked the way its tier needs:

      code      -> CodeChunkingStrategy (tree-sitter, falling back per file)
      text      -> a token-aware splitter (Markdown headings first for .md)
      notebook  -> the same splitter, cutting at the "# %% cell" markers first (one cell stays together when it fits)
      data      -> kept whole: the loader already cut a CSV down to its header and first rows

    Every chunk keeps its file's `file_path`, `language` and line numbers. One file that fails to chunk is logged
    and left out; it never fails the whole zip.
    """

    def __init__(self, config: ChunkingConfig):
        self.config = config
        self._code = CodeChunkingStrategy(config)
        self._splitters: dict[str, RecursiveCharacterTextSplitter] = {}

    def _splitter(self, kind: str) -> RecursiveCharacterTextSplitter:
        if kind not in self._splitters:
            if kind == "markdown":
                separators = RecursiveCharacterTextSplitter.get_separators_for_language(Language.MARKDOWN)
            elif kind == "notebook":
                separators = ["\n# %%", "\n\n", "\n", " ", ""]
            else:
                separators = ["\n\n", "\n", " ", ""]
            self._splitters[kind] = RecursiveCharacterTextSplitter.from_tiktoken_encoder(
                encoding_name=self.config.encoding_name,
                chunk_size=self.config.chunk_size,
                chunk_overlap=self.config.chunk_overlap,
                separators=separators,
                strip_whitespace=False,
            )
        return self._splitters[kind]

    def split(self, document: Document) -> list[Document]:
        if not document.page_content or not document.page_content.strip():
            return []
        tier = document.metadata.get("tier")
        if tier == "code":
            return self._code.split(document)
        if tier == "data":
            lines = document.page_content.count("\n") + 1
            return [Document(page_content=document.page_content,
                             metadata={**document.metadata, "start_line": 1, "end_line": lines, "chunker": "whole"})]
        kind = "notebook" if tier == "notebook" else "markdown" if document.metadata.get("language") == "markdown" else "text"
        chunks = self._splitter(kind).split_documents([document])
        for chunk in add_line_numbers(document.page_content, chunks):
            chunk.metadata["chunker"] = "text"
        return chunks

    def split_batch(self, documents: list[Document]) -> list[Document]:
        chunks: list[Document] = []
        for document in documents:
            try:
                chunks.extend(self.split(document))
            except Exception:
                logger.warning("chunking failed for one file of a project zip; it was left out", exc_info=True)
        from app.core.config import settings
        if settings.code_project_map:                  # Stage 10: one extra chunk that lists the whole project
            try:
                chunks.extend(build_project_map(chunks, self.config.chunk_size, self.config.encoding_name))
            except Exception:
                logger.warning("the project map could not be built; the project is indexed without it", exc_info=True)
        return chunks
