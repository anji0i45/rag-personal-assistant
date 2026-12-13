"""Local extraction. A returned item represents a page, slide, sheet, or text file."""
import csv
from contextlib import closing
from functools import lru_cache
from io import BytesIO, StringIO
from threading import Lock
from zipfile import ZipFile

from docx import Document
from fastapi import HTTPException
from openpyxl import load_workbook
from PIL import Image, ImageOps
from pptx import Presentation

TEXT = {".txt", ".md", ".markdown", ".csv"}
OFFICE = {".docx": "word/document.xml", ".xlsx": "xl/workbook.xml",
          ".pptx": "ppt/presentation.xml"}
IMAGES = {".png": "PNG", ".jpg": "JPEG", ".jpeg": "JPEG"}
SUPPORTED = TEXT | set(OFFICE) | set(IMAGES) | {".pdf"}
MAX_TEXT = 500_000
OCR_LOCK = Lock()


def table(rows):
    lines = []
    length = 0
    for row in rows:
        values = [str(value) if value is not None else "" for value in row]
        if len(values) > 512 or len(lines) >= 25000:
            raise HTTPException(413, "Split tables into at most 25,000 rows and 512 columns.")
        line = " | ".join(values) if any(v.strip() for v in values) else ""
        length += len(line) + 1
        if length > MAX_TEXT:
            raise HTTPException(413, "Split the table into smaller files.")
        lines.append(line)
    return "\n".join(lines).strip()


def csv_text(text):
    try:
        dialect = csv.Sniffer().sniff(text[:4096], delimiters=",;\t")
    except csv.Error:
        dialect = csv.excel
    try:
        return table(csv.reader(StringIO(text), dialect, strict=True))
    except csv.Error:
        raise HTTPException(400, "Check the CSV quoting and field sizes.") from None


def slides(shapes):
    for shape in shapes:
        if hasattr(shape, "shapes"):
            yield from slides(shape.shapes)
        elif shape.has_text_frame:
            yield shape.text
        elif shape.has_table:
            yield table(([cell.text for cell in row.cells] for row in shape.table.rows))


def office(raw, suffix):
    with ZipFile(BytesIO(raw)) as archive:
        entries = archive.infolist()
        if len(entries) > 2000 or sum(item.file_size for item in entries) > 40 * 1024**2:
            raise HTTPException(413, "Office archive exceeds the expanded size or entry limit.")
        if OFFICE[suffix] not in archive.namelist() or any(
            item.filename.lower().endswith("vbaproject.bin") for item in entries
        ):
            raise HTTPException(400, "Expected a matching macro-free Office file.")
    if suffix == ".docx":
        parts = []
        for block in Document(BytesIO(raw)).iter_inner_content():
            if hasattr(block, "rows"):
                parts.append(table(([cell.text for cell in row.cells] for row in block.rows)))
            else:
                parts.append(block.text)
        yield "\n".join(parts).strip()
    elif suffix == ".pptx":
        for slide in Presentation(BytesIO(raw)).slides:
            yield "\n".join(slides(slide.shapes)).strip()
    else:
        with closing(load_workbook(BytesIO(raw), read_only=True, data_only=True, keep_links=False)) as book:
            for sheet in book.worksheets:
                if (sheet.max_column or 0) > 512 or (sheet.max_row or 0) > 25000:
                    raise HTTPException(413, "Split the worksheet into smaller tables.")
                content = table(sheet.values)
                yield f"{sheet.title}\n{content}" if content else ""


@lru_cache(maxsize=1)
def engine():
    from rapidocr_onnxruntime import RapidOCR
    return RapidOCR(intra_op_num_threads=2, inter_op_num_threads=1)


def recognize(image):
    import numpy as np
    from PIL import ImageStat
    image = image.convert("RGB")
    if ImageStat.Stat(image.convert("L")).extrema[0] == (255, 255):
        return ""
    image.thumbnail((2400, 2400))
    lines, _ = engine()(np.asarray(image)[:, :, ::-1].copy())
    return "\n".join(line[1] for line in lines or []).strip()


def image_text(raw, suffix):
    with OCR_LOCK, Image.open(BytesIO(raw), formats=[IMAGES[suffix]]) as image:
        if image.width * image.height > 16_000_000:
            raise HTTPException(413, "Choose an image with at most 16 megapixels.")
        return recognize(ImageOps.exif_transpose(image))


def scan_pdf(raw, pages):
    import pypdfium2 as pdfium
    # PDFium requires serialized access. Render one bounded page at a time.
    with OCR_LOCK, closing(pdfium.PdfDocument(raw)) as pdf:
        scanned = 0
        for index, text in enumerate(pages):
            if text:
                continue
            with closing(pdf[index]) as page:
                if not any(page.get_objects()):
                    continue
                scanned += 1
                if scanned > 25:
                    raise HTTPException(413, "Split scans into at most 25 OCR pages per PDF.")
                scale = min(2.5, 2400 / max(page.get_size()))
                with closing(page.render(scale=scale)) as bitmap:
                    pages[index] = recognize(bitmap.to_pil())


def extra_pages(raw, suffix):
    try:
        if suffix in IMAGES:
            return [image_text(raw, suffix)]
        result = []
        total = 0
        for text in office(raw, suffix):
            total += len(text)
            if total > MAX_TEXT or len(result) >= 300:
                raise HTTPException(413, "Split the Office file into smaller parts.")
            result.append(text)
        return result
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(400, "Could not read this file. Check its format and remove passwords.") from None
