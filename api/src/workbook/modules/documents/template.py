"""The built-in extraction method for fixed forms (what Azure calls a "template" model).

Training remembers the form's printed words (`anchors`) and where each labelled field sits relative to
them. To analyse a page, its printed words are matched with the anchors, which gives the shift, scale and
rotation of this scan; the words that fall inside a field's box are its value.

Positions are normalised as x / width and y / width, so distances are the same in both directions.
"""

import math
import random
import re
from collections import Counter, defaultdict
from collections.abc import Callable
from dataclasses import dataclass
from itertools import combinations
from statistics import median

import numpy as np

from workbook.infrastructure.textnorm import normalize
from workbook.modules.documents.values import typed_value, western_digits

Box = tuple[float, float, float, float]  # left, top, right, bottom
Ink = Callable[[int, Box], float]  # (page, box in 0..1 of the page) -> share of dark pixels
ON_STATES = {"selectionMark": ("selected", "unselected"), "signature": ("signed", "unsigned")}
_TOLERANCE = 0.02  # how far a printed word may be from its expected place, in page widths


@dataclass
class Sample:
    pages: dict[int, dict]  # page number -> PageRead as a dict
    labels: list[dict]  # [{"field", "row", "column", "value", "regions"}]
    ink: Ink


@dataclass
class Extraction:
    fields: dict[str, dict]
    regions: dict[int, list[Box]]  # page -> boxes of everything that was found, in 0..1 of the page
    warnings: list[dict]


def _bbox(polygon: list[float]) -> Box:
    return min(polygon[::2]), min(polygon[1::2]), max(polygon[::2]), max(polygon[1::2])


def _polygon(box: Box) -> list[float]:
    left, top, right, bottom = box
    return [left, top, right, top, right, bottom, left, bottom]


def _union(boxes: list[Box]) -> Box:
    return min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes)


def _centers(page: dict) -> np.ndarray:
    boxes = [_bbox(w["polygon"]) for w in page["words"]]
    return np.array([[(b[0] + b[2]) / 2, (b[1] + b[3]) / 2] for b in boxes]).reshape(-1, 2) / page["width"]


def _keys(page: dict) -> list[str]:
    """Comparable form of each word; empty for words that cannot be anchors (numbers, single letters)."""
    keys = [normalize(w["content"]).strip() for w in page["words"]]
    return [k if len(k) >= 2 and not re.search(r"\d", k) else "" for k in keys]


def _unique(page: dict) -> dict[str, int]:
    keys = _keys(page)
    counts = Counter(keys)
    return {k: i for i, k in enumerate(keys) if k and counts[k] == 1}


def _apply(m: np.ndarray, points: np.ndarray) -> np.ndarray:
    return points @ m[:, :2].T + m[:, 2]


def _map_box(m: np.ndarray, box: Box) -> Box:
    points = _apply(m, np.array(_polygon(box)).reshape(4, 2))
    return _bbox(points.ravel().tolist())


def _invert(m: np.ndarray) -> np.ndarray:
    return np.linalg.inv(np.vstack([m, [0, 0, 1]]))[:2]


def _similarity(src: np.ndarray, dst: np.ndarray) -> np.ndarray:
    """Least-squares shift + scale + rotation."""
    a = np.zeros((2 * len(src), 4))
    a[::2] = np.column_stack([src[:, 0], -src[:, 1], np.ones(len(src)), np.zeros(len(src))])
    a[1::2] = np.column_stack([src[:, 1], src[:, 0], np.zeros(len(src)), np.ones(len(src))])
    p, q, tx, ty = np.linalg.lstsq(a, dst.ravel(), rcond=None)[0]
    return np.array([[p, -q, tx], [q, p, ty]])


def align(page: dict, anchors: dict[str, list[float]]) -> np.ndarray | None:
    """The 2x3 matrix from this page to the reference page, or None when the form is not recognisable."""
    found = [(i, anchors[k]) for k, i in _unique(page).items() if k in anchors]
    if len(found) < 3:
        return None
    src = _centers(page)[[i for i, _ in found]]
    dst = np.array([p for _, p in found])
    pairs = list(combinations(range(len(found)), 2))
    if len(pairs) > 300:
        pairs = random.Random(0).sample(pairs, 300)  # noqa: S311 (repeatable sampling, not security)
    best = np.zeros(len(found), dtype=bool)
    for i, j in pairs:
        if math.dist(src[i], src[j]) < 0.05:
            continue  # too close together to measure scale and rotation
        m = _similarity(src[[i, j]], dst[[i, j]])
        inliers = np.linalg.norm(_apply(m, src) - dst, axis=1) < _TOLERANCE
        if inliers.sum() > best.sum():
            best = inliers
    if best.sum() < 3:
        return None
    return _similarity(src[best], dst[best])


def _labelled_words(number: int, sample: Sample) -> set[str]:
    """Words inside labelled boxes: these are values, even if several people share them (e.g. a first name)."""
    page = sample.pages[number]
    boxes = [_bbox(r["polygon"]) for label in sample.labels for r in label["regions"] if r["page"] == number]
    points = _centers(page) * [1, page["width"] / page["height"]]
    return {k for k, p in zip(_keys(page), points, strict=True) if k and any(_inside(p, b) for b in boxes)}


def _learn_page(number: int, samples: list[Sample]) -> dict | None:
    """Printed words shared by at least half of the samples, placed as on the most typical sample."""
    values = {k for s in samples if number in s.pages for k in _labelled_words(number, s)}
    pages = [s.pages[number] for s in samples if number in s.pages]
    uniques = [_unique(p) for p in pages]
    counts = Counter(k for u in uniques for k in u)
    printed = {k for k, n in counts.items() if n >= max(2, math.ceil(len(pages) / 2))} - values
    if len(printed) < 3:
        return None
    reference = max(range(len(pages)), key=lambda i: len(printed & uniques[i].keys()))
    centers = _centers(pages[reference])
    return {"anchors": {k: centers[i].tolist() for k, i in uniques[reference].items() if k in printed}}


def train(fields: list[dict], samples: list[Sample]) -> tuple[dict, list[dict]]:
    """Returns (artifact, warnings). `fields` is the schema: name, kind, value_type, columns."""
    warnings: list[dict] = []
    numbers = {r["page"] for s in samples for label in s.labels for r in label["regions"]}
    pages = {n: learned for n in sorted(numbers) if (learned := _learn_page(n, samples))}
    for n in sorted(numbers - pages.keys()):
        warnings.append({"code": "no_common_text", "page": n})

    # Where every label sits on the reference page.
    placed: dict[tuple[str, str | None], list[tuple[int, Box, Sample, dict]]] = defaultdict(list)
    for sample in samples:
        transforms = {n: align(sample.pages[n], pages[n]["anchors"]) for n in pages if n in sample.pages}
        for label in sample.labels:
            by_page = defaultdict(list)
            for region in label["regions"]:
                by_page[region["page"]].append(_bbox(region["polygon"]))
            for n, boxes in by_page.items():
                if (m := transforms.get(n)) is None:
                    continue
                left, top, right, bottom = _union(boxes)
                ratio = sample.pages[n]["height"] / sample.pages[n]["width"]
                box = _map_box(m, (left, top * ratio, right, bottom * ratio))
                placed[label["field"], label["column"]].append((n, box, sample, label))

    learned = []
    for field in fields:
        entry = {k: field[k] for k in ("name", "kind", "value_type", "columns")}
        if field["kind"] == "table":
            cells = {c["name"]: placed.get((field["name"], c["name"]), []) for c in field["columns"]}
            found = [p for v in cells.values() for p in v]
        else:
            found = placed.get((field["name"], None), [])
        if not found:
            warnings.append({"code": "field_not_learned", "field": field["name"]})
            learned.append(entry)
            continue
        page = Counter(n for n, *_ in found).most_common(1)[0][0]
        found = [p for p in found if p[0] == page]
        entry["page"] = page
        entry["box"] = _union([box for _, box, *_ in found])
        height = median(b[3] - b[1] for _, b, *_ in found)
        if field["kind"] == "table":
            entry["row_height"] = height
            entry["column_boxes"] = {
                name: [min(b[0] for n, b, *_ in v if n == page), max(b[2] for n, b, *_ in v if n == page)]
                for name, v in cells.items()
                if any(n == page for n, *_ in v)
            }
        elif field["kind"] in ON_STATES:
            entry["threshold"] = _learn_mark(field, found, warnings)
        learned.append(entry)
    return {"pages": {str(n): p for n, p in pages.items()}, "fields": learned}, warnings


def _learn_mark(field: dict, found: list, warnings: list[dict]) -> float | None:
    """The amount of ink that separates marked from empty. Needs examples of both."""
    on, off = ON_STATES[field["kind"]]
    ink: dict[str, list[float]] = {on: [], off: []}
    for page, _, sample, label in found:
        if label["value"] in ink:
            box = _union([_bbox(r["polygon"]) for r in label["regions"] if r["page"] == page])
            ink[label["value"]].append(sample.ink(page, box))
    if not ink[on] or not ink[off]:
        warnings.append({"code": "mark_needs_both_states", "field": field["name"]})
        return None
    if min(ink[on]) <= max(ink[off]):
        warnings.append({"code": "mark_not_separable", "field": field["name"]})
        return None
    return (min(ink[on]) + max(ink[off])) / 2


def _json_type(value_type: str) -> str:
    return "string" if value_type == "nationalId" else value_type


def _pad(box: Box, x: float, y: float) -> Box:
    return box[0] - x, box[1] - y, box[2] + x, box[3] + y


def _inside(point: np.ndarray, box: Box) -> bool:
    return box[0] <= point[0] <= box[2] and box[1] <= point[1] <= box[3]


def _text_field(value_type: str, page: dict, number: int, picked: list[int]) -> tuple[dict, str | None]:
    words = [page["words"][i] for i in sorted(picked)]  # the engine's order is the reading order
    content = " ".join(w["content"] for w in words)
    value, problem = typed_value(value_type, content)
    boxes = [_bbox(w["polygon"]) for w in words]
    left, top, right, bottom = _union(boxes)
    w, h = page["width"], page["height"]
    known = [word["confidence"] for word in words if word.get("confidence") is not None]
    return {
        **value,
        "content": content,
        # The least certain word decides. Unknown when the reading model reports no confidence.
        "confidence": min(known) if len(known) == len(words) else None,
        "page": number,
        "box": (left / w, top / h, right / w, bottom / h),
        "words": sorted(picked),
    }, problem


def extract(artifact: dict, pages: dict[int, dict], ink: Ink) -> Extraction:
    out = Extraction({}, defaultdict(list), [])
    transforms: dict[int, np.ndarray] = {}
    for key, learned in artifact["pages"].items():
        n = int(key)
        if n not in pages:
            out.warnings.append({"code": "page_missing", "page": n})
        elif (m := align(pages[n], learned["anchors"])) is None:
            out.warnings.append({"code": "form_not_recognised", "page": n})
        else:
            transforms[n] = m

    # Give every word that is not printed form text to the closest field box that contains it.
    owned: dict[tuple[str, int], list[int]] = defaultdict(list)
    points: dict[int, np.ndarray] = {}
    text_fields = [f for f in artifact["fields"] if "box" in f and f["kind"] in ("field", "table")]
    for n, m in transforms.items():
        anchors = artifact["pages"][str(n)]["anchors"]
        points[n] = _apply(m, _centers(pages[n]))
        for i, (key, point) in enumerate(zip(_keys(pages[n]), points[n], strict=True)):
            if key in anchors and math.dist(point, anchors[key]) < 2 * _TOLERANCE:
                continue
            inside = [f for f in text_fields if f["page"] == n and _inside(point, _pad(f["box"], 0.01, 0.006))]
            if inside:
                nearest = min(inside, key=lambda f: abs((f["box"][1] + f["box"][3]) / 2 - point[1]))
                owned[nearest["name"], n].append(i)

    for field in artifact["fields"]:
        name, n = field["name"], field.get("page")
        kinds = {"table": "array", "selectionMark": "selectionMark", "signature": "signature"}
        out.fields[name] = {"type": kinds.get(field["kind"]) or _json_type(field["value_type"])}
        if n not in transforms:
            continue
        page, picked = pages[n], owned.get((name, n), [])
        if field["kind"] == "field" and picked:
            value, problem = _text_field(field["value_type"], page, n, picked)
            out.fields[name] = value
            out.regions[n].append(value["box"])
            if problem:
                out.warnings.append({"code": "invalid_value", "field": name, "message": problem})
        elif field["kind"] in ON_STATES and field.get("threshold") is not None:
            left, top, right, bottom = _map_box(_invert(transforms[n]), field["box"])
            ratio = page["width"] / page["height"]
            box = (left, top * ratio, right, bottom * ratio)
            on, off = ON_STATES[field["kind"]]
            state = on if ink(n, box) > field["threshold"] else off
            key = "valueSelectionMark" if field["kind"] == "selectionMark" else "valueSignature"
            out.fields[name] = {"type": field["kind"], key: state, "confidence": None, "page": n, "box": box}
            out.regions[n].append(box)
        elif field["kind"] == "table" and picked:
            rows = _table_rows(field, page, n, picked, points[n], out)
            out.fields[name] = {"type": "array", "valueArray": rows}
    return out


def _table_rows(field: dict, page: dict, number: int, picked: list[int], points: np.ndarray, out: Extraction) -> list:
    rows: list[list[int]] = []
    for i in sorted(picked, key=lambda i: points[i][1]):
        if rows and points[i][1] - points[rows[-1][-1]][1] < 0.6 * field["row_height"]:
            rows[-1].append(i)
        else:
            rows.append([i])
    result = []
    for number_in_table, row in enumerate(rows):
        cells: dict[str, list[int]] = defaultdict(list)
        for i in row:
            distance = {
                c: max(left - points[i][0], points[i][0] - right, 0)
                for c, (left, right) in field["column_boxes"].items()
            }
            cells[min(distance, key=distance.__getitem__)].append(i)
        values = {}
        for column in field["columns"]:
            if not cells.get(column["name"]):
                values[column["name"]] = {"type": _json_type(column["value_type"])}
                continue
            value, problem = _text_field(column["value_type"], page, number, cells[column["name"]])
            values[column["name"]] = value
            out.regions[number].append(value["box"])
            if problem:
                out.warnings.append(
                    {
                        "code": "invalid_value",
                        "field": f"{field['name']}[{number_in_table}].{column['name']}",
                        "message": problem,
                    }
                )
        result.append({"type": "object", "valueObject": values})
    return result


def _comparable(text: str) -> str:
    return " ".join(western_digits(text).split())


def _answer(label: dict, extraction: Extraction) -> str:
    value = extraction.fields.get(label["field"], {})
    if label["row"] is not None:
        rows = value.get("valueArray", [])
        value = rows[label["row"]]["valueObject"].get(label["column"], {}) if label["row"] < len(rows) else {}
    return value.get("content") or value.get("valueSelectionMark") or value.get("valueSignature") or ""


def evaluate(artifact: dict, samples: list[Sample]) -> dict[str, list[int]]:
    """field -> [exactly right, labelled] on samples the artifact was not trained on."""
    score: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    for sample in samples:
        extraction = extract(artifact, sample.pages, sample.ink)
        for label in (x for x in sample.labels if x["value"].strip()):
            score[label["field"]][1] += 1
            score[label["field"]][0] += _comparable(_answer(label, extraction)) == _comparable(label["value"])
    return dict(score)
