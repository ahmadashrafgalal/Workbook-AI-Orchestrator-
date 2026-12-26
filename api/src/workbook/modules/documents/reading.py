"""Reads page images through the linked OCR model, once per page and model."""

import asyncio

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from workbook.core.config import get_settings
from workbook.infrastructure import pages
from workbook.infrastructure.storage import get_storage
from workbook.modules.documents.models import DocFile, DocRead
from workbook.modules.providers.models import AIModel
from workbook.modules.providers.service import resolve_ocr


def max_pixels() -> int:
    return get_settings().document_max_megapixels * 1_000_000


async def page_image(file: DocFile, page: int) -> pages.PageImage:
    """The upright image of a page, rendered once and then kept next to the file."""
    storage = get_storage()
    if file.content_type in ("image/png", "image/jpeg"):
        data = await storage.read(f"{file.storage_prefix}/original")
        return await asyncio.to_thread(pages.render, data, file.content_type, page, max_pixels=max_pixels())
    key = f"{file.storage_prefix}/page-{page}.png"
    try:
        return pages.PageImage(await storage.read(key), "image/png")
    except FileNotFoundError:
        data = await storage.read(f"{file.storage_prefix}/original")
    image = await asyncio.to_thread(pages.render, data, file.content_type, page, max_pixels=max_pixels())
    await storage.write(key, image.data)
    return image


async def cached_read(session: AsyncSession, file: DocFile, page: int, model: AIModel) -> dict | None:
    return await session.scalar(
        select(DocRead.content).where(
            DocRead.file_id == file.id, DocRead.page == page, DocRead.reading_model_id == model.id
        )
    )


async def read_page(session: AsyncSession, file: DocFile, page: int, model: AIModel) -> dict:
    """What the model reads on a page (`PageRead` as a dict)."""
    if (content := await cached_read(session, file, page, model)) is not None:
        return content
    ocr = resolve_ocr(model)
    await session.commit()  # do not hold a database transaction open during a slow model call
    image = await page_image(file, page)
    content = (await ocr.engine.read_page(ocr.name, image.data, image.content_type)).model_dump()
    await session.execute(
        insert(DocRead)
        .values(file_id=file.id, page=page, reading_model_id=model.id, content=content)
        .on_conflict_do_nothing()
    )
    await session.commit()
    return content
