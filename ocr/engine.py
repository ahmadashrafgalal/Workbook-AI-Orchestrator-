"""The reading engine: RapidOCR with PaddleOCR models, giving words with positions in typed order.

The recogniser reads each text line from left to right, so for Arabic it returns characters in visual
order and words from left to right. `read` turns that into what docs/DOCUMENTS.md asks for: words in
reading order, each word's characters in logical (typed) order, polygons in image pixels.
"""

import os
import re
import threading

import cv2
import numpy as np
from bidi.algorithm import get_display
from rapidocr import EngineType, LangDet, LangRec, ModelType, OCRVersion, RapidOCR

# The PP-OCRv5 Arabic recogniser also reads Western, Arabic-Indic and Persian digits and Latin letters.
REC = {
    "Rec.engine_type": EngineType.ONNXRUNTIME,
    "Rec.lang_type": LangRec.ARABIC,
    "Rec.model_type": ModelType.MOBILE,
    "Rec.ocr_version": OCRVersion.PPOCRV5,
}
DETECTORS = {
    # Multilingual text detector, shipped inside the rapidocr package. Measured against the PP-OCRv5 mobile
    # detector on Arabic forms rendered at 200 DPI: as good or better, so nothing else is downloaded.
    "v6": {"Det.lang_type": LangDet.CH, "Det.model_type": ModelType.SMALL, "Det.ocr_version": OCRVersion.PPOCRV6},
}
MODEL_NAME = "rapidocr-ppocrv5-arabic"

_ARABIC = re.compile(r"[\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF\uFB50-\uFDFF\uFE70-\uFEFF]")
# The recogniser's alphabet is shared with Persian and Urdu. In Arabic text these letters are always
# the Arabic ones, so they are written as such (keheh → kaf, farsi yeh → yeh).
_PERSIAN_TO_ARABIC = str.maketrans({"\u06a9": "\u0643", "\u06cc": "\u064a"})


def load(detector: str | None = None) -> RapidOCR:
    detector = detector or "v6"
    engine = RapidOCR(
        params={
            "Det.engine_type": EngineType.ONNXRUNTIME,
            **DETECTORS[detector],
            **REC,
            "Global.log_level": "warning",
            # The line-orientation classifier is trained on Chinese and turns many Arabic lines upside
            # down, which makes them unreadable. Lines are read as they stand on the page.
            "Global.use_cls": False,
            "EngineConfig.onnxruntime.intra_op_num_threads": int(os.environ.get("OCR_THREADS", "-1")),
        }
    )
    # RapidOCR loads models on first use. Load them now: at build time this downloads and checks them,
    # at start-up it makes the first page as fast as the rest.
    engine._load_det_model()
    engine._load_rec_model()
    return engine


def _polygon(box) -> list[float]:
    return [round(float(v), 1) for point in box for v in point]


def _logical(visual: str) -> str:
    """One word or line from visual (left-to-right) order to typed order."""
    return get_display(visual).translate(_PERSIAN_TO_ARABIC).strip()


def _order_words(words: list[dict], rtl: bool) -> list[dict]:
    """Words of one line, from left-to-right to reading order (the bidi algorithm at word level)."""
    words = sorted(words, key=lambda w: min(w["polygon"][0::2]))
    if not rtl:
        return words
    words.reverse()
    out: list[dict] = []
    run: list[dict] = []  # consecutive words without Arabic letters keep their left-to-right order
    for w in words:
        if _ARABIC.search(w["content"]):
            out.extend(reversed(run))
            run = []
            out.append(w)
        else:
            run.append(w)
    out.extend(reversed(run))
    return out


def _rows(lines: list[dict]) -> list[list[dict]]:
    """Groups lines whose vertical centres fall within each other's height (one row of the page)."""
    rows: list[list[dict]] = []
    for line in sorted(lines, key=lambda l: l["cy"]):
        if rows and abs(line["cy"] - rows[-1][-1]["cy"]) < 0.5 * min(line["h"], rows[-1][-1]["h"]):
            rows[-1].append(line)
        else:
            rows.append([line])
    return rows


class Reader:
    def __init__(self, detector: str | None = None, **options) -> None:
        self.engine = load(detector)
        self.options = options  # text_score, box_thresh, unclip_ratio for RapidOCR's __call__
        self.lock = threading.Lock()  # one page at a time per process; onnxruntime already uses every core

    def read(self, image: bytes) -> dict:
        img = cv2.imdecode(np.frombuffer(image, np.uint8), cv2.IMREAD_COLOR)
        if img is None:
            raise ValueError("not a PNG or JPEG image")
        height, width = img.shape[:2]
        with self.lock:
            result = self.engine(img, return_word_box=True, **self.options)
        if not result.txts:
            return {"width": width, "height": height, "angle": 0, "words": [], "lines": []}

        lines = []
        for box, text, words in zip(result.boxes, result.txts, result.word_results):
            content = text.translate(_PERSIAN_TO_ARABIC).strip()
            rtl = bool(_ARABIC.search(content))
            items = [
                {"content": _logical(w[0]), "polygon": _polygon(w[2]), "confidence": round(float(w[1]), 4)}
                for w in words
                if w[0].strip()
            ]
            ys = [p[1] for p in box]
            lines.append(
                {
                    "content": content,
                    "polygon": _polygon(box),
                    "words": _order_words([w for w in items if w["content"]], rtl),
                    "cx": sum(p[0] for p in box) / 4,
                    "cy": sum(ys) / 4,
                    "h": max(ys) - min(ys),
                    "rtl": rtl,
                }
            )

        # Reading order: rows from top to bottom; within a row, right to left on an Arabic page.
        page_rtl = sum(l["rtl"] for l in lines) * 2 >= len(lines)
        ordered = [
            line
            for row in _rows(lines)
            for line in sorted(row, key=lambda l: l["cx"], reverse=page_rtl)
        ]
        return {
            "width": width,
            "height": height,
            "angle": 0,
            "words": [w for line in ordered for w in line["words"]],
            "lines": [{"content": l["content"], "polygon": l["polygon"]} for l in ordered],
        }


if __name__ == "__main__":
    for name in DETECTORS:
        load(name)
