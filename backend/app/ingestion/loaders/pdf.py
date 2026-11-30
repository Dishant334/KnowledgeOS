from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any

from langchain_community.document_loaders import PyMuPDFLoader

from app.ingestion.loaders.base import BaseLoader
from langchain_core.documents import Document


class PDFLoader(BaseLoader):

    def load(
        self,
        data: bytes,
        filename: str,
        metadata: dict[str, Any] | None = None,
    ) -> list[Document]:

        if not data:
            raise ValueError("PDF data is empty")

        metadata = metadata or {}

        temp_path: Path | None = None

        try:
            with NamedTemporaryFile(
                suffix=".pdf",
                delete=False,
            ) as temp_file:
                temp_file.write(data)
                temp_path = Path(temp_file.name)

            loader = PyMuPDFLoader(str(temp_path))
           
            documents = loader.load()

            total_pages=len(documents)
            

            result = []

            for page_number,document in enumerate(documents, start=1):

                result.append(
                    Document(
                        page_content=document.page_content,
                        metadata={
                            **metadata,
                            # PyMuPDFLoader adds the temp file's path as `file_path`: drop it (meaningless, and a server path)
                            **{k: v for k, v in document.metadata.items() if k != "file_path"},
                            "filename": filename,
                            "source": filename,
                            "file_type": "pdf",
                              "page_number": page_number,
                            "total_pages": total_pages,
                            
                        },
                    )
                )

            return result

        finally:
            if temp_path and temp_path.exists():
                temp_path.unlink()