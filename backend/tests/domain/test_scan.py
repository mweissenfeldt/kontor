"""Document scan: detection, crop, enhancement, speed (app/domain/scan.py)."""

import io
import re
import time

import cv2
import numpy as np
import pytest
from PIL import Image

from app.domain import scan
from app.services import scan as service
from tests import scan_samples as samples


@pytest.fixture(scope="module")
def outcomes():
    return samples.evaluate()


def test_order_corners_from_any_order():
    pts = np.array([[90, 95], [10, 5], [5, 90], [100, 0]], np.float32)
    ordered = scan.order_corners(pts)
    assert ordered.tolist() == [[10, 5], [100, 0], [90, 95], [5, 90]]


def test_page_size_snaps_near_a4_and_keeps_orientation():
    portrait = np.array([[100, 100], [1100, 100], [1100, 1450], [100, 1450]], np.float32)
    w, h = scan.page_size(portrait, 1200, 1600)
    assert h / w == pytest.approx(scan.A4_RATIO, rel=0.01)
    landscape = scan.order_corners(portrait[:, ::-1].copy())
    w, h = scan.page_size(landscape, 1600, 1200)
    assert w > h


def test_page_size_keeps_other_formats_and_caps_resolution():
    receipt = np.array([[0, 0], [800, 0], [800, 4000], [0, 4000]], np.float32)
    w, h = scan.page_size(receipt, 1000, 4200)
    assert h == scan.MAX_PAGE_SIDE
    assert h / w == pytest.approx(5, rel=0.01)


@pytest.mark.parametrize(
    "pose",
    [
        dict(tilt_x=35, fill=0.6),
        dict(tilt_x=15, tilt_y=28, turn=-12, fill=0.72),
        dict(tilt_x=25, turn=40, fill=0.6),
        dict(tilt_x=12, fill=0.8, landscape_page=True),
    ],
)
def test_aspect_ratio_undoes_perspective(pose):
    corners = samples.project(1200, 1600, **pose)
    expected = 1 / scan.A4_RATIO if pose.get("landscape_page") else scan.A4_RATIO
    # Tilted in one direction only, the focal length is assumed (0.75 instead of
    # the 0.8 of the samples): a few per cent off, still well inside the A4 snap.
    assert scan.aspect_ratio(corners, 1200, 1600) == pytest.approx(expected, rel=0.03)
    w, h = scan.page_size(corners, 1200, 1600)
    assert h / w == pytest.approx(expected, rel=0.002)
    # The measured sides alone would be far off.
    w, h = scan.side_lengths(corners)
    assert abs(h / w - expected) / expected > 0.04


def test_valid_corners():
    assert scan.valid_corners(((0.1, 0.1), (0.9, 0.1), (0.9, 0.9), (0.1, 0.9)))
    # Points dragged across each other are put back in order.
    assert scan.valid_corners(((0.1, 0.1), (0.9, 0.1), (0.1, 0.9), (0.9, 0.9)))
    assert not scan.valid_corners(((0.1, 0.1), (0.5, 0.35), (0.9, 0.1), (0.5, 0.9)))  # dart
    assert not scan.valid_corners(((0.1, 0.1), (0.12, 0.1), (0.12, 0.12), (0.1, 0.12)))  # tiny
    assert not scan.valid_corners(((-0.1, 0.1), (0.9, 0.1), (0.9, 0.9), (0.1, 0.9)))


@pytest.mark.parametrize("name", [s.name for s in samples.samples() if s.expect == "auto"])
def test_sheet_is_cropped_automatically(outcomes, name):
    outcome = next(o for o in outcomes if o.sample.name == name)
    assert outcome.auto, f"Konfidenz {outcome.confidence}"
    assert outcome.error <= samples.TOLERANCE


@pytest.mark.parametrize("name", [s.name for s in samples.samples() if s.expect == "manual"])
def test_no_automatic_crop_without_whole_sheet(outcomes, name):
    outcome = next(o for o in outcomes if o.sample.name == name)
    assert not outcome.auto
    assert outcome.confidence < scan.AUTO_THRESHOLD


def test_evaluation_never_crops_wrongly(outcomes):
    print("\n" + samples.report(outcomes))
    assert not any(o.wrong_auto for o in outcomes)
    sheets = [o for o in outcomes if o.sample.expect != "manual"]
    assert sum(o.correct_auto for o in sheets) / len(sheets) >= 0.8


def test_low_confidence_still_suggests_corners():
    sample = next(s for s in samples.samples() if s.name == "blatt_angeschnitten")
    detection = scan.detect(sample.image)
    assert not detection.auto
    assert len(detection.corners) == 4
    assert scan.valid_corners(detection.corners)


def test_crop_removes_background():
    sample = next(s for s in samples.samples() if s.name == "schraeg")
    detection = scan.detect(sample.image)
    page = scan.process(sample.image, detection.corners, enhanced=False)
    h, w = page.shape[:2]
    assert h / w == pytest.approx(scan.A4_RATIO, rel=0.01)
    # Border strips are paper, not dark wood.
    for strip in (page[:10], page[-10:], page[:, :10], page[:, -10:]):
        assert strip.mean() > 200


def test_enhance_evens_out_shadow():
    sample = next(s for s in samples.samples() if s.name == "mit_schatten")
    detection = scan.detect(sample.image)
    plain = cv2.cvtColor(scan.process(sample.image, detection.corners, False), cv2.COLOR_BGR2GRAY)
    better = cv2.cvtColor(scan.process(sample.image, detection.corners, True), cv2.COLOR_BGR2GRAY)

    def paper_spread(grey):  # brightness of the paper across the page (median of tiles)
        h, w = grey.shape
        tiles = [
            np.median(grey[y : y + h // 6, x : x + w // 6])
            for y in range(0, h - h // 6, h // 6)
            for x in range(0, w - w // 6, w // 6)
        ]
        return max(tiles) - min(tiles)

    assert paper_spread(plain) > 60  # the shadow is visible
    assert paper_spread(better) < 25
    assert np.median(better) > 235  # paper is white


def _photo_12mp() -> bytes:
    rng = np.random.default_rng(1)
    w, h = 4032, 3024
    background = samples.wood(w, h, rng)
    page = samples.paper(2000, 2828, rng)
    corners = np.array([[1100, 150], [2950, 260], [3050, 2900], [950, 2850]], np.float32)
    image = samples.place(background, page, corners)
    return service.encode_jpeg(image, 90)


def test_12_megapixel_photo_in_under_3_seconds():
    content = _photo_12mp()
    service.analyse(content)  # warm up (OpenCV initialises lazily)
    start = time.perf_counter()
    page = service.analyse(content)
    elapsed = time.perf_counter() - start
    assert page.corners is not None
    assert elapsed < 3, f"{elapsed:.2f} s"


def test_decode_respects_exif_orientation():
    img = Image.new("RGB", (300, 200), "white")
    exif = img.getexif()
    exif[0x0112] = 6  # rotate 90° clockwise when shown
    buf = io.BytesIO()
    img.save(buf, "JPEG", exif=exif)
    assert service.decode(buf.getvalue()).shape[:2] == (300, 200)


def test_decode_heic():
    img = Image.new("RGB", (64, 48), (200, 100, 50))
    buf = io.BytesIO()
    try:
        img.save(buf, "HEIF")
    except (KeyError, OSError) as exc:  # pragma: no cover - libheif without encoder
        pytest.skip(f"HEIC-Encoder fehlt: {exc}")
    assert service.decode(buf.getvalue()).shape == (48, 64, 3)


def test_decode_rejects_garbage():
    with pytest.raises(service.ScanImageError):
        service.decode(b"no image")


def test_build_pdf_has_one_page_per_image_in_a4_width():
    portrait = service.encode_jpeg(np.full((1414, 1000, 3), 255, np.uint8))
    landscape = service.encode_jpeg(np.full((1000, 1414, 3), 255, np.uint8))
    pdf = service.build_pdf([portrait, landscape])
    assert pdf.startswith(b"%PDF")
    boxes = re.findall(rb"/MediaBox \[ 0 0 ([\d.]+) ([\d.]+) \]", pdf)
    assert [(round(float(w)), round(float(h))) for w, h in boxes] == [(595, 842), (842, 595)]
