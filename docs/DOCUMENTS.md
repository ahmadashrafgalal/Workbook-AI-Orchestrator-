# OCR: document classification and extraction

Recognise which paper form a file is, reject the wrong ones, then read its fields. The steps follow Azure
Document Intelligence Studio (custom classification and custom extraction); everything runs on your own server.

```
file ─► read the page (OCR model) ─► classify ─┬─ expected type        ─► extract with the project linked to that type
                                               ├─ another type         ─► rejected, nothing is extracted
                                               └─ uncertain / unknown  ─► waits for a person (Review tab)
```

**Local OCR** ships with Workbook as the `ocr` service (profile `ocr`, see below). On its first start it is
registered as the provider *Local OCR*, and new projects use it as their reading model. Without any reading model,
projects, files, types, fields and labels can still be prepared; training and testing answer `409 no_reading_model`
until one is linked, and no result is ever simulated.

## Using it

1. **OCR** (in the sidebar, under Models) **→ New project → Classification.** Add at least two types and five training files per type.
   Add a type called `other` with unrelated papers if strangers are likely.
2. **New project → Extraction**, one per fixed form. Add fields, label at least five files by drawing boxes.
3. **Link a reading model** (below) in each project's Settings, then **Models → Train**. Every training is a version;
   the first ready one is used automatically, later ones after *Use this version*.
4. In the classification project's **Settings**, choose the extraction project for each type.
5. **Test**, then create a key in **API** and call the workflow address.

Files marked *Test only* are never trained on; the Models tab reports them separately.

## Local OCR (bundled)

- Turn it on with `COMPOSE_PROFILES=local-models,ocr` in `.env` (or `docker compose --profile ocr up -d`).
- Engine: [RapidOCR](https://github.com/RapidAI/RapidOCR) 3.10 on ONNX Runtime, CPU only, with PaddleOCR models:
  the multilingual PP-OCRv6 small detector (inside the rapidocr package) and the PP-OCRv5 Arabic recogniser (also reads
  digits and Latin letters; downloaded and checked when the image is built). The container never downloads anything
  and has no published port. Source: `ocr/`.
- Model name `rapidocr-ppocrv5-arabic`. A different engine or model is a new reading model: train again after switching.
- It is registered once. An admin who deletes *Local OCR* from Models does not get it back on restart.
  `LOCAL_OCR_URL=` (blank) turns registration off.
- Arabic is returned in typed order: the recogniser reads lines left to right, so `ocr/engine.py` reorders each word's
  characters and the words of each line (bidi). Persian forms of kaf and yeh, which the shared alphabet produces, are
  written as the Arabic letters.
- The line-orientation classifier is off: trained on Chinese, it turned many Arabic lines upside down. Whole pages
  turned 90° or 180° (beyond EXIF) are not straightened.
- Speed on a 2-core laptop CPU: about 3–6 s per page. RAM: about 150 MB while reading.

## Linking another reading model

**Models → Add provider → OCR server**, enter its address, add its model, then choose it in the project's Settings.
Any server with these two endpoints works; an API key, if set, is sent as `Authorization: Bearer …`.

`POST {base_url}/read` — multipart form with `image` (PNG or JPEG, one page) and `model` (name). Answer `200`:

```json
{
  "width": 1654, "height": 2339, "angle": 0,
  "words": [{"content": "محمد", "polygon": [x1, y1, x2, y2, x3, y3, x4, y4], "confidence": 0.98}],
  "lines": [{"content": "…", "polygon": [x1, y1, "…"]}]
}
```

- `polygon`: four corners in image pixels, clockwise from the text's top-left corner.
- Words are in reading order; characters are in logical order (as typed), never reversed for display.
- `confidence` is 0..1, or `null` when the model does not report one. Do not invent it.
- `lines` may be empty.

`GET {base_url}/models` — `{"data": [{"id": "model-name"}]}`, used by *Test connection* and the model list.

A model that returns text without positions cannot fill this contract alone; pair it with a detector.
A model reads with its own version: change the reading model, then train again.

## How it decides

| Step | Method | Limits |
|---|---|---|
| Classification | Character n-grams (TF-IDF) with softmax regression, trained in seconds on the CPU. A page unlike every sample of its best type is *unrecognised*. | Needs readable text that differs between types. |
| Text fields | Printed words shared by the samples align the page (shift, scale, rotation); words inside the labelled area become the value. | Fixed forms only. Forms that differ per issuer need another approach. |
| Checkbox, signature | Amount of ink compared with labelled examples of both states. | Present or absent only. It does **not** verify whose signature it is. |
| Table | Labelled columns and row spacing. | Same columns in every file. |

- **Quality numbers** come from cross-validation on your own samples and say how many were right, not how the model does elsewhere.
  Five samples are the minimum to start, not enough to prove accuracy.
- **Confidence** of a type is the classifier's probability. Of a field, it is the lowest confidence of its words, or `null`
  if the reading model reports none. Checkboxes and signatures have none.
- **Text is never corrected silently.** `content` is what was read; `valueDate`, `valueNumber`, … is the typed value beside it.
  If it does not parse, the typed value is missing and a warning says so. `nationalId` checks the number's structure only.

## API

Keys belong to one project and start with `wbd-`. Analysis is asynchronous, as in Azure.

| Method | Path | Form fields |
|---|---|---|
| POST | `/v1/documents/workflows/{project API name}:analyze` | `file`, `expected_type?`, `pages?` |
| POST | `/v1/documents/models/{model id}:analyze?version=` | `file`, `pages?`, and for classifiers `expected_type?`, `split?` = `none` \| `auto` \| `perPage` |
| GET | `/v1/documents/results/{operation_id}` | – |

`POST` answers `202` with `{ operation_id, status, result_url }` and an `Operation-Location` header.
Ask for the result until `status` is neither `queued` nor `running`:

| `status` | Meaning | `fields` |
|---|---|---|
| `succeeded` | Type accepted, and extraction done if one is linked | the fields, or `null` with `reason: "no_extraction_linked"` |
| `rejected` | `document_type_mismatch` or `rejected_by_reviewer` | `null` |
| `needs_review` | `low_confidence`, `unrecognised_document`, `no_text`, … A person decides, then the same result continues | `null` |
| `failed` | `analysis_failed`, `extraction_model_not_trained`, `form_not_recognised`, `no_fields_found` (see `error`) | `null` |

```json
{"status": "rejected", "reason": "document_type_mismatch",
 "expected_type": "birth_certificate", "detected_type": "national_id", "confidence": 0.99, "fields": null}
```

`analyzeResult` holds the details with Azure's names (`content`, `pages`, `documents[].docType`, `fields[].valueString`,
`boundingRegions`, `spans`). It is shaped like Azure's answer but is not a drop-in replacement for the Azure SDK.

## Privacy and limits

- Page images leave Workbook only for the OCR server an admin configured. There is no other external call.
- Only editors and admins can open document projects (`documents:manage`), because files hold personal data.
- Logs and audit events never contain document text. Page images are served with `no-store`.
- Analysed files and results are deleted after `DOCUMENT_RESULT_TTL_HOURS` (24), or `DOCUMENT_REVIEW_TTL_DAYS` (30)
  while waiting for a review. Training files stay until deleted.
- Accepted: PDF, PNG, JPEG, TIFF, checked by content, not by name. Limits: `MAX_UPLOAD_MB` (50),
  `DOCUMENT_MAX_PAGES` (50), `DOCUMENT_MAX_MEGAPIXELS` (60 per page), `OCR_TIMEOUT_SECONDS` (300 per page).

## Not included

Composed and neural models, query fields, audio and video, and label import from Azure.
