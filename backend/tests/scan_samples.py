"""Synthetic phone photos of a contract page for the scan tests.

All content is invented (repository is public): a made-up provider, made-up
numbers. Every sample knows where the corners of the sheet really are, so the
detection can be checked against the truth.

`uv run python -m tests.scan_samples [folder]` prints how often the automatic
crop works; with a folder it also writes the samples there as JPEG files.
"""

from __future__ import annotations

import sys
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np

LINES = [
    "Beispiel Versicherung AG",
    "Musterstrasse 1, 12345 Musterstadt",
    "Versicherungsschein Nr. EX-2026-0001",
    "Versicherungsnehmer: Erika Beispiel",
    "Beginn: 01.01.2027   Ablauf: 01.01.2028",
    "Verlaengerung um je ein Jahr",
    "Kuendigungsfrist: 3 Monate zum Ablauf",
    "Jahresbeitrag: 123,45 EUR",
    "Zahlweise: jaehrlich",
    "Dies ist ein erfundenes Testdokument.",
]


@dataclass(frozen=True)
class Sample:
    name: str
    image: np.ndarray  # BGR
    corners: np.ndarray | None  # true corners in pixels (TL, TR, BR, BL), None = no sheet
    # "auto": should be cropped automatically; "either": hard, a manual crop is
    # acceptable; "manual": must not be cropped automatically.
    expect: str


def paper(width: int, height: int, rng: np.random.Generator, tone: int = 248) -> np.ndarray:
    page = np.full((height, width, 3), tone, np.uint8)
    scale = width / 800
    # Header bar with a "logo" and a coloured line.
    cv2.rectangle(
        page,
        (int(60 * scale), int(50 * scale)),
        (int(140 * scale), int(110 * scale)),
        (150, 90, 30),
        -1,
    )
    cv2.line(
        page,
        (int(60 * scale), int(130 * scale)),
        (width - int(60 * scale), int(130 * scale)),
        (150, 90, 30),
        max(1, int(3 * scale)),
    )
    y = 180 * scale
    while y < height - 80 * scale:
        for text in LINES:
            if y >= height - 80 * scale:
                break
            cv2.putText(
                page,
                text,
                (int(70 * scale), int(y)),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.62 * scale,
                (40, 40, 40),
                max(1, int(1.6 * scale)),
                cv2.LINE_AA,
            )
            y += 34 * scale + rng.uniform(0, 6) * scale
        y += 30 * scale
    return page


def wood(width: int, height: int, rng: np.random.Generator) -> np.ndarray:
    base = np.zeros((height, width, 3), np.float32)
    base[:] = (30, 52, 85)  # dark brown (BGR)
    stripes = np.sin(np.linspace(0, 60, height))[:, None] * 12
    stripes = stripes + rng.normal(0, 6, (height, 1))
    base += stripes[..., None]
    base += rng.normal(0, 5, (height, width, 1))
    return np.clip(base, 0, 255).astype(np.uint8)


def flat(width: int, height: int, colour: tuple[int, int, int], rng, noise: float = 3):
    base = np.empty((height, width, 3), np.float32)
    base[:] = colour
    base += rng.normal(0, noise, (height, width, 1))
    # Lighting falls off towards one side, as indoors.
    base *= np.linspace(1.04, 0.9, width)[None, :, None]
    return np.clip(base, 0, 255).astype(np.uint8)


def place(
    background: np.ndarray,
    page: np.ndarray,
    corners: np.ndarray,
    drop_shadow: float = 0.0,
) -> np.ndarray:
    h, w = background.shape[:2]
    ph, pw = page.shape[:2]
    src = np.array([[0, 0], [pw - 1, 0], [pw - 1, ph - 1], [0, ph - 1]], np.float32)
    matrix = cv2.getPerspectiveTransform(src, corners.astype(np.float32))
    warped = cv2.warpPerspective(page, matrix, (w, h))
    mask = cv2.warpPerspective(np.full((ph, pw), 255, np.uint8), matrix, (w, h))
    out = background.astype(np.float32)
    if drop_shadow:
        shadow = cv2.GaussianBlur(mask, (0, 0), w / 120).astype(np.float32) / 255
        shadow = np.roll(shadow, (int(w / 200), int(w / 200)), axis=(0, 1))
        out *= 1 - drop_shadow * shadow[..., None]
    alpha = cv2.GaussianBlur(mask, (3, 3), 0).astype(np.float32)[..., None] / 255
    out = out * (1 - alpha) + warped.astype(np.float32) * alpha
    return np.clip(out, 0, 255).astype(np.uint8)


def cast_shadow(image: np.ndarray, strength: float, rng) -> np.ndarray:
    """Soft shadow of a hand or phone over part of the picture."""
    h, w = image.shape[:2]
    mask = np.zeros((h, w), np.uint8)
    pts = np.array([[0, int(h * 0.15)], [int(w * 0.55), int(h * 0.45)], [int(w * 0.45), h], [0, h]])
    cv2.fillPoly(mask, [pts], 255)
    mask = cv2.GaussianBlur(mask, (0, 0), w / 30).astype(np.float32) / 255
    return np.clip(image * (1 - strength * mask[..., None]), 0, 255).astype(np.uint8)


def clutter(image: np.ndarray) -> np.ndarray:
    """A phone and a pen lying next to the sheet."""
    h, w = image.shape[:2]
    out = image.copy()
    cv2.rectangle(
        out, (int(0.83 * w), int(0.02 * h)), (int(0.99 * w), int(0.3 * h)), (25, 25, 28), -1
    )
    cv2.line(
        out,
        (int(0.02 * w), int(0.95 * h)),
        (int(0.4 * w), int(0.99 * h)),
        (160, 60, 20),
        max(2, w // 120),
    )
    return out


def checkered(width: int, height: int, rng) -> np.ndarray:
    """Red and white tablecloth: many straight edges besides the sheet."""
    cell = max(8, width // 14)
    ys, xs = np.mgrid[0:height, 0:width]
    pattern = ((xs // cell) + (ys // cell)) % 2
    base = np.where(pattern[..., None] == 1, (60, 60, 200), (225, 225, 230)).astype(np.float32)
    base += rng.normal(0, 4, (height, width, 1))
    return np.clip(base, 0, 255).astype(np.uint8)


def thumb(image: np.ndarray) -> np.ndarray:
    """A thumb holding the sheet covers part of the left edge."""
    h, w = image.shape[:2]
    out = image.copy()
    cv2.ellipse(
        out,
        (int(0.1 * w), int(0.55 * h)),
        (int(0.08 * w), int(0.05 * h)),
        20,
        0,
        360,
        (120, 150, 205),
        -1,
    )
    return out


def camera(image: np.ndarray, rng, noise: float = 4.0) -> np.ndarray:
    """Sensor noise, slight blur and JPEG compression like a phone photo."""
    out = image.astype(np.float32) + rng.normal(0, noise, image.shape)
    out = cv2.GaussianBlur(np.clip(out, 0, 255).astype(np.uint8), (3, 3), 0)
    ok, data = cv2.imencode(".jpg", out, [cv2.IMWRITE_JPEG_QUALITY, 88])
    assert ok
    return cv2.imdecode(data, cv2.IMREAD_COLOR)


def project(
    w: int,
    h: int,
    tilt_x: float = 0.0,
    tilt_y: float = 0.0,
    turn: float = 0.0,
    fill: float = 0.8,
    shift: tuple[float, float] = (0.0, 0.0),
    landscape_page: bool = False,
) -> np.ndarray:
    """Corners of an A4 sheet as a phone camera sees it.

    Pinhole camera with the principal point in the middle and a focal length of
    0.8 x the long side (wide lens of a phone). The sheet is turned by `turn`
    degrees on the table and the phone tilted by `tilt_x` / `tilt_y` degrees;
    `fill` is the share of the image height the sheet would take from straight
    above, `shift` moves it in fractions of the image size.
    """
    f = 0.8 * max(w, h)
    pw, ph = (297.0, 210.0) if landscape_page else (210.0, 297.0)
    z = f * max(pw, ph) / (fill * h) if not landscape_page else f * pw / (fill * w)
    rx, ry, rz = np.radians([tilt_x, tilt_y, turn])
    rot_x = np.array([[1, 0, 0], [0, np.cos(rx), -np.sin(rx)], [0, np.sin(rx), np.cos(rx)]])
    rot_y = np.array([[np.cos(ry), 0, np.sin(ry)], [0, 1, 0], [-np.sin(ry), 0, np.cos(ry)]])
    rot_z = np.array([[np.cos(rz), -np.sin(rz), 0], [np.sin(rz), np.cos(rz), 0], [0, 0, 1]])
    rot = rot_x @ rot_y @ rot_z
    center = np.array([shift[0] * w * z / f, shift[1] * h * z / f, z])
    sheet = np.array(
        [[-pw / 2, -ph / 2, 0], [pw / 2, -ph / 2, 0], [pw / 2, ph / 2, 0], [-pw / 2, ph / 2, 0]]
    )
    cam = sheet @ rot.T + center
    return np.stack(
        [f * cam[:, 0] / cam[:, 2] + w / 2, f * cam[:, 1] / cam[:, 2] + h / 2], axis=1
    ).astype(np.float32)


@lru_cache
def samples(scale: float = 1.0) -> list[Sample]:
    """The test set. scale=1 gives photos with 1600 pixels on the long side."""
    rng = np.random.default_rng(7)
    pw, ph = int(800 * scale), int(1131 * scale)  # A4 proportions
    portrait = (int(1200 * scale), int(1600 * scale))  # width, height
    landscape = (int(1600 * scale), int(1200 * scale))
    result = []

    def add(name, bg, pose, expect="auto", page=None, drop=0.0, post=None, noise=4.0, blur=0.0):
        w, h = bg.shape[1], bg.shape[0]
        corners = project(w, h, **pose) if pose is not None else None
        if corners is not None:
            if page is None:
                page = paper(pw, ph, rng)
                if pose.get("landscape_page"):
                    page = cv2.rotate(page, cv2.ROTATE_90_CLOCKWISE)
            img = place(bg, page, corners, drop)
        else:
            img = bg
        if post:
            img = post(img)
        img = camera(img, rng, noise=noise)
        if blur:
            img = cv2.GaussianBlur(img, (0, 0), blur)
        result.append(Sample(name, img, corners, expect))

    w, h = portrait
    add("hell_auf_dunkel", wood(w, h, rng), dict(tilt_x=5, turn=1))
    add("hell_auf_dunkel_gedreht", wood(w, h, rng), dict(turn=22, fill=0.68))
    add("weiss_auf_weiss", flat(w, h, (232, 234, 236), rng), dict(tilt_x=8, turn=-2), drop=0.18)
    add(
        "weiss_auf_weiss_ohne_schatten",
        flat(w, h, (240, 241, 242), rng, noise=2),
        dict(tilt_x=8, turn=-2),
        expect="either",
        page=paper(pw, ph, rng, tone=243),
    )
    add("schraeg", wood(w, h, rng), dict(tilt_x=35, turn=3, fill=0.6))
    add(
        "schraeg_seitlich",
        flat(w, h, (110, 110, 105), rng, noise=6),
        dict(tilt_x=15, tilt_y=28, turn=-12, fill=0.72),
    )
    add(
        "mit_schatten",
        flat(w, h, (90, 100, 120), rng),
        dict(tilt_x=4),
        post=lambda img: cast_shadow(img, 0.55, rng),
    )
    w, h = landscape
    add("querformat_hochkant_blatt", wood(w, h, rng), dict(tilt_x=10, fill=0.85))
    add(
        "querformat_quer_blatt",
        flat(w, h, (60, 70, 80), rng),
        dict(tilt_x=12, turn=2, fill=0.8, landscape_page=True),
    )
    w, h = portrait
    add("mit_gegenstaenden", clutter(wood(w, h, rng)), dict(tilt_x=6, turn=-1, fill=0.7))
    add(
        "kariertes_tischtuch",
        checkered(w, h, rng),
        dict(tilt_x=10, turn=4, fill=0.74),
        expect="either",
    )
    add("unscharf", wood(w, h, rng), dict(tilt_x=5, turn=1), blur=3.0, noise=8.0)
    add("daumen_am_rand", wood(w, h, rng), dict(tilt_x=5, turn=1), expect="either", post=thumb)
    # Negative cases: no automatic crop allowed.
    add("blatt_zu_klein", wood(w, h, rng), dict(fill=0.3, shift=(0.1, 0.1)), expect="manual")
    add("blatt_angeschnitten", wood(w, h, rng), dict(fill=1.15, turn=3), expect="manual")
    add("kein_blatt", wood(w, h, rng), None, expect="manual")
    return result


def corner_error(found: np.ndarray, truth: np.ndarray, shape: tuple[int, ...]) -> float:
    """Largest corner distance relative to the image diagonal."""
    h, w = shape[:2]
    return float(np.max(np.linalg.norm(found - truth, axis=1)) / np.hypot(w, h))


TOLERANCE = 0.02  # corner error allowed for a correct crop (2 % of the diagonal)


@dataclass(frozen=True)
class Outcome:
    sample: Sample
    confidence: float
    auto: bool
    error: float | None  # None without a sheet

    @property
    def correct_auto(self) -> bool:
        return self.auto and self.error is not None and self.error <= TOLERANCE

    @property
    def wrong_auto(self) -> bool:
        return self.auto and not self.correct_auto


def evaluate(items: list[Sample] | None = None) -> list[Outcome]:
    from app.domain import scan

    outcomes = []
    for s in items if items is not None else samples():
        d = scan.detect(s.image)
        h, w = s.image.shape[:2]
        found = np.array([(x * w, y * h) for x, y in d.corners], np.float32)
        error = corner_error(found, s.corners, s.image.shape) if s.corners is not None else None
        outcomes.append(Outcome(s, d.confidence, d.auto, error))
    return outcomes


def report(outcomes: list[Outcome]) -> str:
    rows = [f"{'Bild':32} {'erwartet':8} {'Konf.':>5}  Ergebnis"]
    for o in outcomes:
        if o.correct_auto:
            result = "automatisch zugeschnitten"
        elif o.wrong_auto:
            result = "FALSCH automatisch zugeschnitten"
        else:
            result = "Eckpunkte von Hand"
        rows.append(f"{o.sample.name:32} {o.sample.expect:8} {o.confidence:5.2f}  {result}")
    sheets = [o for o in outcomes if o.sample.expect != "manual"]
    hits = sum(o.correct_auto for o in sheets)
    rows.append(
        f"Automatischer Zuschnitt: {hits} von {len(sheets)} Fotos mit Blatt "
        f"({hits / len(sheets):.0%}), falsche Zuschnitte: {sum(o.wrong_auto for o in outcomes)}"
    )
    return "\n".join(rows)


if __name__ == "__main__":
    folder = Path(sys.argv[1]) if len(sys.argv) > 1 else None
    items = samples()
    if folder:
        folder.mkdir(exist_ok=True)
        for s in items:
            cv2.imwrite(str(folder / f"{s.name}.jpg"), s.image)
    print(report(evaluate(items)))
