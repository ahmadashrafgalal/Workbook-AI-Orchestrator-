"""Workbook Local OCR: the reading model for document projects.

Implements the contract in docs/DOCUMENTS.md ("Linking a reading model"):
  POST /read    multipart `image` (PNG or JPEG, one page) and `model` -> words and lines with polygons
  GET  /models  {"data": [{"id": ...}]}
Internal only: no published port. Nothing leaves this container, page images are not stored,
and no text is logged.
"""

import asyncio
import logging
import os

from fastapi import FastAPI, File, Form, HTTPException, UploadFile

from engine import MODEL_NAME, Reader

MAX_BYTES = int(os.environ.get("OCR_MAX_IMAGE_MB", "40")) * 1024 * 1024

log = logging.getLogger("ocr")
app = FastAPI(title="Workbook Local OCR", docs_url=None, redoc_url=None, openapi_url=None)
reader = Reader()


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


@app.get("/models")
def models() -> dict:
    return {"object": "list", "data": [{"id": MODEL_NAME, "object": "model"}]}


@app.post("/read")
async def read(image: UploadFile = File(...), model: str = Form(MODEL_NAME)) -> dict:
    if model != MODEL_NAME:
        raise HTTPException(404, f"unknown model {model!r}; this server has {MODEL_NAME!r}")
    data = await image.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise HTTPException(413, "image is too large")
    try:
        return await asyncio.to_thread(reader.read, data)
    except ValueError as exc:
        raise HTTPException(415, str(exc)) from exc
    except Exception:
        log.exception("reading failed")  # the traceback holds no page text
        raise HTTPException(500, "reading failed") from None
