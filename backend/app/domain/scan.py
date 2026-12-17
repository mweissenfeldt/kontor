"""Document scan: find the sheet in a photo, straighten it, clean it up.

Pure image logic on numpy arrays (BGR, uint8), no database and no file formats;
decoding photos and building the PDF live in app/services/scan.py.

Detection
- The photo is shrunk to WORK_SIZE on the long side, turned grey and smoothed.
- Several edge maps (Canny with thresholds from the median, a gentler Canny for
  white paper on a white table, Otsu threshold) yield contours. Every contour
  covering at least MIN_AREA of the image that simplifies to a convex
  quadrilateral is a candidate.
- Each candidate gets a confidence from 0 to 1 (see `_score`): how much of each
  side lies on an edge, how close the corners are to right angles (a photo
  from above keeps them within about 25 degrees), its area and its aspect
  ratio. The best candidate wins.
- The straightened page gets the real aspect ratio of the sheet, computed
  from the perspective (see `aspect_ratio`), snapped to A4 when close.
- Below AUTO_THRESHOLD no automatic crop is applied; the corners are still
  returned as the best guess for manual adjustment. Without any candidate the
  guess is the bounding box of the largest contour, or an inset frame.

Corners are normalised to 0..1 (x right, y down) and ordered top left, top
right, bottom right, bottom left, so they survive scaling between the work
image, the preview in the browser and the full photo.
"""

from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np

WORK_SIZE = 1000
MIN_AREA = 0.2
AUTO_THRESHOLD = 0.6

A4_RATIO = 297 / 210
A4_TOLERANCE = 0.06
MAX_PAGE_SIDE = 3508  # A4 at 300 dpi
# Focal length of a phone's main camera relative to the long image side
# (26 mm small-picture equivalent: 26 / 36 = 0.72).
PHONE_FOCAL = 0.75

Corners = tuple[tuple[float, float], ...]


@dataclass(frozen=True)
class Detection:
    corners: Corners  # normalised, TL, TR, BR, BL
    confidence: float
    found: bool  # a quadrilateral candidate was found at all

    @property
    def auto(self) -> bool:
        return self.found and self.confidence >= AUTO_THRESHOLD


def shrink(image: np.ndarray, long_side: int) -> np.ndarray:
    h, w = image.shape[:2]
    scale = long_side / max(h, w)
    if scale >= 1:
        return image
    return cv2.resize(image, (round(w * scale), round(h * scale)), interpolation=cv2.INTER_AREA)


def order_corners(points: np.ndarray) -> np.ndarray:
    """Order four points as top left, top right, bottom right, bottom left."""
    pts = np.asarray(points, dtype=np.float32).reshape(4, 2)
    center = pts.mean(axis=0)
    angles = np.arctan2(pts[:, 1] - center[1], pts[:, 0] - center[0])
    pts = pts[np.argsort(angles)]  # clockwise on screen, starting at the left
    start = int(np.argmin(pts.sum(axis=1)))  # top left has the smallest x + y
    return np.roll(pts, -start, axis=0)


def _edge_maps(grey: np.ndarray) -> list[np.ndarray]:
    blurred = cv2.GaussianBlur(grey, (5, 5), 0)
    median = float(np.median(blurred))
    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (3, 3))
    maps = []
    for low, high in (
        (max(0.0, 0.66 * median), min(255.0, 1.33 * median)),
        (10.0, 40.0),  # faint edges: white paper on a light table
    ):
        edges = cv2.Canny(blurred, low, high)
        maps.append(cv2.dilate(edges, kernel, iterations=1))
    # Otsu separates a bright sheet from a dark background even through soft edges.
    _, otsu = cv2.threshold(blurred, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    otsu = cv2.morphologyEx(otsu, cv2.MORPH_OPEN, kernel, iterations=2)
    maps.append(otsu)
    return maps


def _quads(binary: np.ndarray, min_area: float) -> list[np.ndarray]:
    contours, _ = cv2.findContours(binary, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
    found = []
    for contour in sorted(contours, key=cv2.contourArea, reverse=True)[:12]:
        hull = cv2.convexHull(contour)
        if cv2.contourArea(hull) < min_area:
            break
        perimeter = cv2.arcLength(hull, True)
        for eps in (0.015, 0.025, 0.04, 0.06):
            approx = cv2.approxPolyDP(hull, eps * perimeter, True)
            if len(approx) == 4 and cv2.isContourConvex(approx):
                found.append(order_corners(approx))
                break
    return found


def _side_support(edges: np.ndarray, quad: np.ndarray) -> list[float]:
    """Share of points along each side that lie on an edge."""
    h, w = edges.shape
    support = []
    for i in range(4):
        a, b = quad[i], quad[(i + 1) % 4]
        # Skip the ends: corners are often rounded, dog-eared or cut off.
        ts = np.linspace(0.08, 0.92, 60)
        pts = a + (b - a) * ts[:, None]
        xs = np.clip(pts[:, 0].round().astype(int), 0, w - 1)
        ys = np.clip(pts[:, 1].round().astype(int), 0, h - 1)
        support.append(float((edges[ys, xs] > 0).mean()))
    return support


def _angles(quad: np.ndarray) -> list[float]:
    result = []
    for i in range(4):
        prev, cur, nxt = quad[i - 1], quad[i], quad[(i + 1) % 4]
        v1, v2 = prev - cur, nxt - cur
        cos = float(np.dot(v1, v2) / (np.linalg.norm(v1) * np.linalg.norm(v2) + 1e-9))
        result.append(float(np.degrees(np.arccos(np.clip(cos, -1, 1)))))
    return result


def side_lengths(quad: np.ndarray) -> tuple[float, float]:
    """Width and height of the sheet: the longer of each pair of opposite sides."""
    tl, tr, br, bl = quad
    width = max(np.linalg.norm(tr - tl), np.linalg.norm(br - bl))
    height = max(np.linalg.norm(bl - tl), np.linalg.norm(br - tr))
    return float(width), float(height)


def _score(quad: np.ndarray, support_map: np.ndarray, image_area: float) -> float:
    support = _side_support(support_map, quad)
    edge_score = 0.5 * min(support) + 0.5 * (sum(support) / 4)
    edge_score = min(1.0, edge_score / 0.85)

    worst = max(abs(a - 90) for a in _angles(quad))
    angle_score = 1.0 if worst <= 25 else max(0.0, 1 - (worst - 25) / 30)

    ratio = cv2.contourArea(quad.reshape(-1, 1, 2)) / image_area
    if ratio < MIN_AREA:
        area_score = 0.0
    elif ratio < 0.3:
        area_score = 0.7 + 0.3 * (ratio - MIN_AREA) / 0.1
    elif ratio > 0.97:
        area_score = 0.3  # most likely the frame of the photo itself
    else:
        area_score = 1.0

    w, h = side_lengths(quad)
    aspect = max(w, h) / max(1.0, min(w, h))
    aspect_score = 1.0 if aspect <= 2.2 else max(0.0, 1 - (aspect - 2.2) / 1.5)

    return edge_score * angle_score * area_score * aspect_score


def _touches_border(quad: np.ndarray, shape: tuple[int, ...]) -> bool:
    h, w = shape[:2]
    margin = 3
    xs, ys = quad[:, 0], quad[:, 1]
    on_x = (xs <= margin) | (xs >= w - 1 - margin)
    on_y = (ys <= margin) | (ys >= h - 1 - margin)
    return bool((on_x | on_y).sum() >= 2)


def detect(image: np.ndarray) -> Detection:
    """Find the sheet of paper in a photo (BGR)."""
    work = shrink(image, WORK_SIZE)
    h, w = work.shape[:2]
    area = float(h * w)
    grey = cv2.cvtColor(work, cv2.COLOR_BGR2GRAY)
    maps = _edge_maps(grey)
    # Edge support is measured on the union of the Canny maps (both thresholds).
    support_map = cv2.dilate(cv2.bitwise_or(maps[0], maps[1]), None)

    best, best_score = None, -1.0
    for binary in maps:
        for quad in _quads(binary, MIN_AREA * area):
            score = _score(quad, support_map, area)
            if _touches_border(quad, work.shape):
                score *= 0.5  # sheet cut off by the frame: corners are guesses
            if score > best_score:
                best, best_score = quad, score

    if best is not None:
        return Detection(_normalise(best, w, h), round(best_score, 3), True)
    return Detection(_normalise(_fallback(maps[0], w, h), w, h), 0.0, False)


def _fallback(edges: np.ndarray, w: int, h: int) -> np.ndarray:
    """Best guess without a quadrilateral: box around the largest contour."""
    contours, _ = cv2.findContours(edges, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if contours:
        largest = max(contours, key=cv2.contourArea)
        if cv2.contourArea(cv2.convexHull(largest)) >= 0.1 * w * h:
            return order_corners(cv2.boxPoints(cv2.minAreaRect(largest)))
    mx, my = 0.06 * w, 0.06 * h
    return np.array([[mx, my], [w - mx, my], [w - mx, h - my], [mx, h - my]], np.float32)


def _normalise(quad: np.ndarray, w: int, h: int) -> Corners:
    return tuple(
        (round(float(np.clip(x / w, 0, 1)), 4), round(float(np.clip(y / h, 0, 1)), 4))
        for x, y in quad
    )


def aspect_ratio(quad: np.ndarray, image_w: int, image_h: int) -> float:
    """Real height / width of the sheet, undoing the perspective.

    Zhang & He, "Whiteboard scanning and image enhancement" (2007): a rectangle
    seen by a pinhole camera with the principal point in the image centre gives
    the focal length and the true aspect ratio. With fewer than two vanishing
    points (phone tilted in one direction only, or straight from above) the
    focal length cannot be measured; then the typical one of a phone camera is
    assumed (PHONE_FOCAL).
    """
    cx, cy = image_w / 2, image_h / 2
    tl, tr, br, bl = (np.array([x - cx, y - cy, 1.0]) for x, y in quad)
    long_side = max(image_w, image_h)
    with np.errstate(divide="ignore", invalid="ignore"):
        k2 = np.dot(np.cross(tl, br), bl) / np.dot(np.cross(tr, br), bl)
        k3 = np.dot(np.cross(tl, br), tr) / np.dot(np.cross(bl, br), tr)
        n2 = k2 * tr - tl
        n3 = k3 * bl - tl
        f2 = -(n2[0] * n3[0] + n2[1] * n3[1]) / (n2[2] * n3[2])
    if not np.isfinite(f2) or not (0.3 * long_side) ** 2 <= f2 <= (3 * long_side) ** 2:
        f2 = (PHONE_FOCAL * long_side) ** 2
    width2 = n2[0] ** 2 + n2[1] ** 2 + n2[2] ** 2 * f2
    height2 = n3[0] ** 2 + n3[1] ** 2 + n3[2] ** 2 * f2
    with np.errstate(divide="ignore", invalid="ignore"):
        ratio = float(np.sqrt(height2 / width2))
    if np.isfinite(ratio) and 0.1 < ratio < 10:
        return ratio
    w, h = side_lengths(quad)
    return h / max(1.0, w)


def page_size(quad: np.ndarray, image_w: int, image_h: int) -> tuple[int, int]:
    """Size of the straightened page in pixels.

    The aspect ratio comes from `aspect_ratio`, the scale from the longest
    measured side (capped at A4 / 300 dpi). A ratio close to A4 is snapped to A4,
    since most letters are A4.
    """
    ratio = aspect_ratio(quad, image_w, image_h)  # height / width
    long_side = min(max(side_lengths(quad)), MAX_PAGE_SIDE)
    longer = max(ratio, 1 / ratio)
    if abs(longer - A4_RATIO) / A4_RATIO <= A4_TOLERANCE:
        longer = A4_RATIO
    short_side = long_side / longer
    if ratio < 1:
        return round(long_side), round(short_side)
    return round(short_side), round(long_side)


def warp(image: np.ndarray, corners: Corners) -> np.ndarray:
    """Cut out the sheet given by normalised corners and straighten it."""
    h, w = image.shape[:2]
    quad = order_corners(np.array([(x * w, y * h) for x, y in corners], np.float32))
    out_w, out_h = page_size(quad, w, h)
    target = np.array([[0, 0], [out_w - 1, 0], [out_w - 1, out_h - 1], [0, out_h - 1]], np.float32)
    matrix = cv2.getPerspectiveTransform(quad, target)
    return cv2.warpPerspective(
        image, matrix, (out_w, out_h), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE
    )


def enhance(page: np.ndarray) -> np.ndarray:
    """Even out shadows and lift the paper to white ("Verbessert").

    The background (paper with its shadows) is estimated on a small copy by
    closing out the text and blurring; every channel is divided by it. Then the
    paper is lifted to white.
    """
    h, w = page.shape[:2]
    # Shadows change slowly: a small copy is enough and keeps this fast. The
    # closing removes dark marks up to about a tenth of the page (text, logos).
    small = shrink(page, 240)
    k = max(3, (min(small.shape[:2]) // 9) | 1)
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k))
    background = cv2.morphologyEx(small, cv2.MORPH_CLOSE, kernel)
    background = cv2.GaussianBlur(background, (0, 0), k / 4)
    background = cv2.resize(background, (w, h), interpolation=cv2.INTER_LINEAR)
    flat = cv2.divide(page, background, scale=255)
    # Paper (98th percentile) to white; the black point moves only half way, so
    # coloured logos and stamps keep their colour.
    sample = shrink(flat, 400)
    high = float(np.percentile(sample, 98))
    low = 0.5 * float(np.percentile(sample, 1))
    if high - low < 30:
        return flat
    lut = np.clip((np.arange(256) - low) * 255.0 / (high - low), 0, 255).astype(np.uint8)
    return cv2.LUT(flat, lut)


def process(image: np.ndarray, corners: Corners | None, enhanced: bool) -> np.ndarray:
    """Final page: crop when corners are given, otherwise the whole photo."""
    page = warp(image, corners) if corners is not None else shrink(image, MAX_PAGE_SIDE)
    return enhance(page) if enhanced else page


def valid_corners(corners: Corners) -> bool:
    """Four points inside the image forming a convex quadrilateral of some size."""
    if len(corners) != 4 or any(not (0 <= c <= 1) for p in corners for c in p):
        return False
    quad = order_corners(np.array(corners, np.float32))
    return bool(
        cv2.isContourConvex(quad.reshape(-1, 1, 2))
        and cv2.contourArea(quad.reshape(-1, 1, 2)) > 0.01
    )
