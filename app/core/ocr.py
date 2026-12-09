"""Image/PDF text extraction (Tesseract + Poppler)."""

import asyncio
import io
import logging
import shutil

from fastapi import UploadFile

from app.config import settings

logger = logging.getLogger(__name__)


class OCRError(Exception):
    """Base error for OCR failures (maps to a 4xx)."""


class InvalidUploadError(OCRError):
    pass


class OCRUnavailableError(OCRError):
    pass


_ALLOWED_MIME = {"application/pdf", "image/png", "image/jpeg"}
_CHUNK_SIZE = 1024 * 1024


def ocr_available() -> bool:
    return shutil.which(settings.TESSERACT_PATH) is not None


async def _read_limited(file: UploadFile) -> bytes:
    chunks: list[bytes] = []
    total = 0
    while True:
        chunk = await file.read(_CHUNK_SIZE)
        if not chunk:
            break
        total += len(chunk)
        if total > settings.MAX_UPLOAD_SIZE:
            raise InvalidUploadError(
                f"Fichier trop volumineux (maximum {settings.MAX_UPLOAD_SIZE} octets)."
            )
        chunks.append(chunk)
    return b"".join(chunks)


def _validate(data: bytes, filename: str | None) -> str:
    if not data:
        raise InvalidUploadError("Le fichier envoyé est vide.")

    try:
        import filetype

        kind = filetype.guess(data)
    except Exception:  # pragma: no cover - library edge cases
        kind = None

    mime = kind.mime if kind else None
    suffix = f".{filename.rsplit('.', 1)[-1].lower()}" if filename and "." in filename else ""

    if mime not in _ALLOWED_MIME:
        if suffix not in settings.allowed_extensions:
            raise InvalidUploadError("Format non pris en charge. Utilisez un PDF, PNG ou JPEG.")
        # Trust the extension only when magic detection was inconclusive.
        if mime is None:
            mime = {
                ".pdf": "application/pdf",
                ".png": "image/png",
                ".jpg": "image/jpeg",
                ".jpeg": "image/jpeg",
            }.get(suffix, "")

    if mime not in _ALLOWED_MIME:
        raise InvalidUploadError("Format non pris en charge. Utilisez un PDF, PNG ou JPEG.")
    return mime


def _tesseract():
    try:
        import pytesseract
    except ImportError as exc:  # pragma: no cover - dependency is declared
        raise OCRUnavailableError("pytesseract n'est pas installé.") from exc

    if settings.TESSERACT_PATH:
        pytesseract.pytesseract.tesseract_cmd = settings.TESSERACT_PATH
    return pytesseract


def _image_to_text(data: bytes) -> str:
    from PIL import Image, ImageOps

    Image.MAX_IMAGE_PIXELS = 40_000_000
    pytesseract = _tesseract()

    try:
        image = Image.open(io.BytesIO(data))
        image = ImageOps.exif_transpose(image).convert("RGB")
        image = ImageOps.autocontrast(ImageOps.grayscale(image))
        limit = settings.OCR_MAX_IMAGE_PX
        if max(image.size) > limit:
            image.thumbnail((limit, limit))
    except Exception as exc:
        raise InvalidUploadError("Image illisible ou corrompue.") from exc

    try:
        return pytesseract.image_to_string(
            image, lang=settings.OCR_LANGUAGES, config="--oem 3 --psm 1"
        )
    except pytesseract.TesseractNotFoundError as exc:
        raise OCRUnavailableError("Le binaire Tesseract est introuvable sur le serveur.") from exc
    except pytesseract.TesseractError as exc:
        if "fra" not in settings.OCR_LANGUAGES:
            raise InvalidUploadError(f"Échec de l'OCR : {exc}") from exc
        logger.warning("OCR with '%s' failed, retrying in English", settings.OCR_LANGUAGES)
        try:
            return pytesseract.image_to_string(image, lang="eng", config="--oem 3 --psm 1")
        except pytesseract.TesseractError as retry_exc:
            raise InvalidUploadError(f"Échec de l'OCR : {retry_exc}") from retry_exc


def _pdf_to_text(data: bytes) -> str:
    try:
        from pdf2image import convert_from_bytes
        from pdf2image.exceptions import PDFInfoNotInstalledError
    except ImportError as exc:  # pragma: no cover - dependency is declared
        raise OCRUnavailableError("pdf2image n'est pas installé.") from exc

    pytesseract = _tesseract()
    try:
        pages = convert_from_bytes(
            data,
            dpi=200,
            first_page=1,
            last_page=settings.MAX_PDF_PAGES,
        )
    except PDFInfoNotInstalledError as exc:
        raise OCRUnavailableError("Poppler (pdfinfo) est introuvable sur le serveur.") from exc
    except Exception as exc:
        raise InvalidUploadError("PDF illisible ou corrompu.") from exc

    texts: list[str] = []
    for index, page in enumerate(pages):
        try:
            text = pytesseract.image_to_string(
                page, lang=settings.OCR_LANGUAGES, config="--oem 3 --psm 1"
            )
        except pytesseract.TesseractNotFoundError as exc:
            raise OCRUnavailableError(
                "Le binaire Tesseract est introuvable sur le serveur."
            ) from exc
        texts.append(f"[Page {index + 1}]\n{text}")
    return "\n\n".join(texts)


def extract_text_from_bytes(data: bytes, filename: str | None = None) -> str:
    mime = _validate(data, filename)
    if mime == "application/pdf":
        return _pdf_to_text(data)
    return _image_to_text(data)


async def extract_text_from_upload(file: UploadFile) -> str:
    data = await _read_limited(file)
    return await asyncio.to_thread(extract_text_from_bytes, data, file.filename)
