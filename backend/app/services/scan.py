"""Scan pages: decode photos (JPEG, PNG, HEIC), crop them, build the PDF.

The image logic itself is in app/domain/scan.py; this module handles file
formats and turns photos into the stored page images.
"""

from __future__ import annotations

import io
from dataclasses import dataclass

import cv2
import img2pdf
import numpy as np
from PIL import Image, ImageOps, UnidentifiedImageError
from pillow_heif import register_heif_opener

from app.domain import scan

register_heif_opener()

PREVIEW_SIZE = 1600  # long side of the photo shown in the corner editor
THUMB_SIZE = 480
JPEG_QUALITY = 85


class ScanImageError(ValueError):
    pass


@dataclass(frozen=True)
class AnalysedPage:
    preview: bytes
    result: bytes
    detection: scan.Detection
    corners: scan.Corners | None  # applied crop; None = detection unsure


def decode(content: bytes) -> np.ndarray:
    """Photo as BGR array, upright according to its EXIF orientation."""
    try:
        with Image.open(io.BytesIO(content)) as img:
            img = ImageOps.exif_transpose(img)
            rgb = np.asarray(img.convert("RGB"))
    except (UnidentifiedImageError, Image.DecompressionBombError, OSError, ValueError) as exc:
        raise ScanImageError("Das Bild lässt sich nicht lesen") from exc
    return cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)


def encode_jpeg(image: np.ndarray, quality: int = JPEG_QUALITY) -> bytes:
    ok, data = cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, quality])
    if not ok:
        raise ScanImageError("Das Bild lässt sich nicht speichern")
    return data.tobytes()


def thumbnail(jpeg: bytes) -> bytes:
    image = cv2.imdecode(np.frombuffer(jpeg, np.uint8), cv2.IMREAD_REDUCED_COLOR_2)
    return encode_jpeg(scan.shrink(image, THUMB_SIZE), 75)


def analyse(content: bytes, enhanced: bool = True) -> AnalysedPage:
    """Detect the sheet and crop it if the detection is sure enough."""
    image = decode(content)
    detection = scan.detect(image)
    corners = detection.corners if detection.auto else None
    return AnalysedPage(
        preview=encode_jpeg(scan.shrink(image, PREVIEW_SIZE), 80),
        result=encode_jpeg(scan.process(image, corners, enhanced)),
        detection=detection,
        corners=corners,
    )


def render(content: bytes, corners: scan.Corners | None, enhanced: bool) -> bytes:
    return encode_jpeg(scan.process(decode(content), corners, enhanced))


A4_SHORT_PT = 210 / 25.4 * 72


def _a4_width_layout(img_w_px, img_h_px, ndpi):
    """Page as wide as A4 (portrait) or as high as A4 (landscape), same ratio as the image."""
    if img_w_px <= img_h_px:
        w = A4_SHORT_PT
        h = w * img_h_px / img_w_px
    else:
        h = A4_SHORT_PT
        w = h * img_w_px / img_h_px
    return w, h, w, h


def build_pdf(pages: list[bytes]) -> bytes:
    """One PDF from the page JPEGs, without re-encoding them (img2pdf)."""
    if not pages:
        raise ScanImageError("Keine Seiten")
    return img2pdf.convert(pages, layout_fun=_a4_width_layout)
