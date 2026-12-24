"""Parse in memory. Keep page, paragraph or row labels through splitting."""

import csv
from hashlib import sha256
from io import BytesIO, StringIO
from itertools import chain
from pathlib import Path
from zipfile import ZipFile

from app.ai.chunking.langchain_chunker import LangChainTextChunker

SPLITTER = LangChainTextChunker(chunk_size=900, chunk_overlap=140)
SUPPORTED = {".pdf", ".docx", ".csv", ".xlsx", ".txt", ".md"}


class InvalidDocument(Exception):
    pass


def table(rows):
    nonempty = ([str(c if c is not None else "").strip() for c in row] for row in rows)
    headers = next(nonempty, [])
    if not 1 <= len(headers) <= 40 or not all(headers) or max(map(len, headers)) > 80:
        raise InvalidDocument("Use 1–40 named columns in the first row.")
    if len(set(h.casefold() for h in headers)) != len(headers):
        raise InvalidDocument("Column names must be unique.")
    values, numbers, size = [], [], 0
    for number, row in enumerate(nonempty, 2):
        if number > 2001:
            raise InvalidDocument("Use at most 2,000 data rows per table.")
        if not any(row):
            continue
        if len(row) != len(headers):
            raise InvalidDocument(f"Row {number} does not match the column count.")
        size += sum(len(c) for c in row)
        if size > 200_000:
            raise InvalidDocument("Please upload a smaller table.")
        values.append(row)
        numbers.append(number)
    if not values:
        raise InvalidDocument("No data rows were found.")
    return dict(headers=headers, rows=values, numbers=numbers)


def sections(data, suffix):
    stream = BytesIO(data)
    sheet = None
    if suffix in (".docx", ".xlsx"):
        with ZipFile(stream) as archive:
            if (
                len(archive.infolist()) > 2000
                or sum(f.file_size for f in archive.infolist()) > 32 * 1024**2
            ):
                raise InvalidDocument("The expanded Office document is too large.")
        stream.seek(0)
    if suffix == ".pdf":
        from pypdf import PdfReader

        pdf = PdfReader(stream)
        if pdf.is_encrypted or len(pdf.pages) > 150:
            raise InvalidDocument("Use an unlocked PDF with up to 150 pages.")
        return (
            (f"Page {i}", page.extract_text() or "")
            for i, page in enumerate(pdf.pages, 1)
        ), None
    if suffix == ".docx":
        import docx

        doc = docx.Document(stream)
        paragraphs = (
            (f"Paragraph {i}", p.text) for i, p in enumerate(doc.paragraphs, 1)
        )
        tables = (
            (f"Table {i}, row {j}", " | ".join(c.text for c in row.cells))
            for i, t in enumerate(doc.tables, 1)
            for j, row in enumerate(t.rows, 1)
        )
        return chain(paragraphs, tables), None
    if suffix == ".xlsx":
        from openpyxl import load_workbook

        book = load_workbook(stream, read_only=True, data_only=True, keep_links=False)
        try:
            tab = book.worksheets[0]
            if (tab.max_column or 0) > 40 or (tab.max_row or 0) > 2001:
                raise InvalidDocument(
                    "The first sheet exceeds 40 columns or 2,000 rows."
                )
            sheet = table(tab.iter_rows(max_col=tab.max_column or 40, values_only=True))
        finally:
            book.close()
    elif suffix == ".csv":
        sheet = table(csv.reader(StringIO(data.decode("utf-8-sig")), strict=True))
    if sheet:
        lines = (
            (
                f"Row {num}",
                " · ".join(
                    f"{key}: {value}" for key, value in zip(sheet["headers"], row)
                ),
            )
            for num, row in zip(sheet["numbers"], sheet["rows"])
        )
        return lines, sheet
    text = data.decode("utf-8-sig").replace("\r\n", "\n")
    return (
        (f"Section {i}", para) for i, para in enumerate(text.split("\n\n"), 1)
    ), None


def parse(filename, data):
    suffix = Path(filename).suffix.lower()
    if suffix not in SUPPORTED:
        raise InvalidDocument("Choose a PDF, DOCX, TXT, MD, CSV or XLSX file.")
    if not data:
        raise InvalidDocument("This file is empty.")
    chunks, total = [], 0
    try:
        parts, sheet = sections(data, suffix)
        for label, text in parts:
            if "\x00" in text:
                raise InvalidDocument("The file contains unsupported binary data.")
            total += len(text)
            if total > 500_000:
                raise InvalidDocument(
                    "Split the document into files under 500,000 characters."
                )
            for piece in SPLITTER.split_text(text):
                chunks.append({"location": label, "text": piece.text})
            if len(chunks) > 2500:
                raise InvalidDocument(
                    "The file has too many sections. Split it into smaller files."
                )
    except InvalidDocument:
        raise
    except Exception:
        raise InvalidDocument(
            "Cannot read this file. Check its format, password or UTF-8 encoding."
        ) from None
    if not chunks:
        raise InvalidDocument("No text found. For scanned PDFs, run OCR first.")
    return dict(
        filename=filename,
        size=len(data),
        digest=sha256(data).hexdigest(),
        chunks=chunks,
        sheet=sheet,
    )
