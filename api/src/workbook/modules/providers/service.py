from __future__ import annotations

import uuid
from collections.abc import AsyncIterator
from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from workbook.core.config import get_settings
from workbook.core.db import session_factory
from workbook.core.errors import Conflict, NotFound, UpstreamError, ValidationFailed
from workbook.core.security import decrypt_secret, encrypt_secret
from workbook.infrastructure.llm.base import LLMClient, ProviderError, PullProgress
from workbook.infrastructure.llm.catalog import KINDS, make_client, make_model_manager
from workbook.infrastructure.ocr import OcrEngine, make_ocr_engine
from workbook.modules.audit.models import AuditEvent
from workbook.modules.audit.service import SYSTEM, Actor, AuditService
from workbook.modules.providers.models import AIModel, Provider
from workbook.modules.providers.schemas import ModelOut, ProviderOut

OCR_BOOTSTRAPPED = "provider.ocr_bootstrapped"


def model_out(model: AIModel) -> ModelOut:
    return ModelOut(
        id=model.id,
        created_at=model.created_at,
        provider_id=model.provider_id,
        provider_name=model.provider.name,
        provider_kind=model.provider.kind,
        name=model.name,
        label=model.label,
        type=model.type,
    )


def client_for(provider: Provider) -> LLMClient:
    return make_client(provider.kind, provider.base_url, decrypt_secret(provider.api_key_encrypted))


@dataclass
class ResolvedModel:
    """A model ready to call: the client plus the provider-side model name."""

    client: LLMClient
    name: str
    label: str


def resolve(model: AIModel) -> ResolvedModel:
    return ResolvedModel(client_for(model.provider), model.name, model.label)


@dataclass
class ResolvedOcr:
    engine: OcrEngine
    name: str


def resolve_ocr(model: AIModel) -> ResolvedOcr:
    provider = model.provider
    engine = make_ocr_engine(provider.kind, provider.base_url, decrypt_secret(provider.api_key_encrypted))
    return ResolvedOcr(engine, model.name)


class ProviderService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.audit = AuditService(session)

    # ---------- providers ----------

    async def list(self) -> list[ProviderOut]:
        counts = select(AIModel.provider_id, func.count().label("n")).group_by(AIModel.provider_id).subquery()
        rows = await self.session.execute(
            select(Provider, func.coalesce(counts.c.n, 0))
            .outerjoin(counts, counts.c.provider_id == Provider.id)
            .order_by(Provider.created_at)
        )
        return [self._out(p, n) for p, n in rows]

    async def get(self, provider_id: uuid.UUID) -> Provider:
        provider = await self.session.get(Provider, provider_id)
        if provider is None:
            raise NotFound("Provider")
        return provider

    async def get_out(self, provider_id: uuid.UUID) -> ProviderOut:
        provider = await self.get(provider_id)
        n = await self.session.scalar(
            select(func.count()).select_from(AIModel).where(AIModel.provider_id == provider.id)
        )
        return self._out(provider, n or 0)

    async def create(
        self, name: str, kind: str, base_url: str | None, api_key: str | None, actor: Actor
    ) -> ProviderOut:
        spec = KINDS[kind]
        url = base_url or spec.default_base_url
        if not url:
            raise ValidationFailed("Base URL is required for this provider")
        if spec.requires_api_key and not api_key:
            raise ValidationFailed(f"{spec.label} requires an API key")
        provider = Provider(
            name=name, kind=kind, base_url=url, api_key_encrypted=encrypt_secret(api_key) if api_key else None
        )
        self.session.add(provider)
        await self.session.flush()
        self.audit.record(
            actor, "provider.created", target_type="provider", target_id=provider.id, kind=kind, base_url=url
        )
        await self.session.commit()
        return self._out(provider, 0)

    async def update(
        self, provider_id: uuid.UUID, actor: Actor, *, name: str | None, base_url: str | None, api_key: str | None
    ) -> ProviderOut:
        provider = await self.get(provider_id)
        changed = []
        if name is not None:
            provider.name = name
            changed.append("name")
        if base_url:
            provider.base_url = base_url
            changed.append("base_url")
        if api_key is not None:  # "" clears the stored key
            provider.api_key_encrypted = encrypt_secret(api_key) if api_key else None
            changed.append("api_key")
        self.audit.record(actor, "provider.updated", target_type="provider", target_id=provider.id, fields=changed)
        await self.session.commit()
        return await self.get_out(provider.id)

    async def delete(self, provider_id: uuid.UUID, actor: Actor) -> None:
        provider = await self.get(provider_id)
        await self._ensure_models_unused([m.id for m in await self._models_of(provider.id)])
        await self.session.delete(provider)
        self.audit.record(actor, "provider.deleted", target_type="provider", target_id=provider_id, name=provider.name)
        await self.session.commit()

    async def test(self, provider_id: uuid.UUID) -> tuple[bool, str]:
        provider = await self.get(provider_id)
        try:
            names = await client_for(provider).list_models()
        except ProviderError as exc:
            return False, str(exc)
        return True, f"Connected. {len(names)} model(s) available."

    async def remote_models(self, provider_id: uuid.UUID) -> list[str]:
        provider = await self.get(provider_id)
        try:
            return await client_for(provider).list_models()
        except ProviderError as exc:
            raise UpstreamError(str(exc)) from exc

    # ---------- runtime model management (Ollama) ----------

    async def pull(
        self, provider_id: uuid.UUID, name: str, model_type: str | None, label: str | None, actor: Actor
    ) -> AsyncIterator[PullProgress | ModelOut]:
        """Stream download progress; finally yield the registered model (if a type was given).

        Runs outside the request's DB session because the stream outlives the request handler.
        """
        provider = await self.get(provider_id)
        manager = make_model_manager(provider.kind, provider.base_url)
        if manager is None:
            raise ValidationFailed("This provider does not support downloading models")
        provider_id = provider.id
        self.audit.record(actor, "model.pull_started", target_type="provider", target_id=provider_id, model=name)
        await self.session.commit()

        async def stream() -> AsyncIterator[PullProgress | ModelOut]:
            async for progress in manager.pull(name):
                yield progress
            if model_type:
                async with session_factory()() as session:
                    yield await ProviderService(session).add_model(
                        provider_id, name, label, model_type, actor, exist_ok=True
                    )

        return stream()

    async def delete_local(self, provider_id: uuid.UUID, name: str, actor: Actor) -> None:
        provider = await self.get(provider_id)
        manager = make_model_manager(provider.kind, provider.base_url)
        if manager is None:
            raise ValidationFailed("This provider does not support deleting models")
        registered = list(
            await self.session.scalars(select(AIModel).where(AIModel.provider_id == provider.id, AIModel.name == name))
        )
        await self._ensure_models_unused([m.id for m in registered])
        try:
            await manager.delete(name)
        except ProviderError as exc:
            raise UpstreamError(str(exc)) from exc
        for model in registered:
            await self.session.delete(model)
        self.audit.record(actor, "model.deleted_from_server", target_type="provider", target_id=provider.id, model=name)
        await self.session.commit()

    # ---------- models ----------

    async def list_models(self, model_type: str | None = None) -> list[ModelOut]:
        query = select(AIModel).order_by(AIModel.created_at)
        if model_type:
            query = query.where(AIModel.type == model_type)
        return [model_out(m) for m in await self.session.scalars(query)]

    async def get_model(self, model_id: uuid.UUID, expected_type: str | None = None) -> AIModel:
        model = await self.session.get(AIModel, model_id)
        if model is None:
            raise NotFound("Model")
        if expected_type and model.type != expected_type:
            raise ValidationFailed(f"Please choose a {expected_type} model")
        return model

    async def add_model(
        self,
        provider_id: uuid.UUID,
        name: str,
        label: str | None,
        model_type: str,
        actor: Actor,
        *,
        exist_ok: bool = False,
    ) -> ModelOut:
        provider = await self.get(provider_id)
        if (provider.kind == "ocr_server") != (model_type == "ocr"):
            raise ValidationFailed("OCR models are added to an OCR server, and an OCR server only has OCR models")
        name = name.strip()
        existing = await self.session.scalar(
            select(AIModel).where(AIModel.provider_id == provider.id, AIModel.name == name, AIModel.type == model_type)
        )
        if existing:
            if exist_ok:
                return model_out(existing)
            raise Conflict("This model is already added")
        model = AIModel(provider_id=provider.id, name=name, label=(label or name).strip(), type=model_type)
        self.session.add(model)
        await self.session.flush()
        await self.session.refresh(model, ["provider"])
        self.audit.record(actor, "model.added", target_type="model", target_id=model.id, name=name, type=model_type)
        await self.session.commit()
        return model_out(model)

    async def rename_model(self, model_id: uuid.UUID, label: str) -> ModelOut:
        model = await self.get_model(model_id)
        model.label = label.strip()
        await self.session.commit()
        return model_out(model)

    async def delete_model(self, model_id: uuid.UUID, actor: Actor) -> None:
        model = await self.get_model(model_id)
        await self._ensure_models_unused([model.id])
        await self.session.delete(model)
        self.audit.record(actor, "model.removed", target_type="model", target_id=model_id, name=model.name)
        await self.session.commit()

    # ---------- first-run bootstrap ----------

    async def bootstrap_local(self) -> None:
        """Register the bundled Ollama server and default models on a fresh install."""
        settings = get_settings()
        if not settings.ollama_base_url or await self.session.scalar(select(func.count()).select_from(Provider)):
            return
        provider = Provider(name="Local (Ollama)", kind="ollama", base_url=settings.ollama_base_url)
        self.session.add(provider)
        await self.session.flush()
        for name, model_type in ((settings.local_chat_model, "chat"), (settings.local_embedding_model, "embedding")):
            if name:
                self.session.add(AIModel(provider_id=provider.id, name=name, label=pretty_label(name), type=model_type))
        self.audit.record(SYSTEM, "provider.bootstrapped", target_type="provider", target_id=provider.id)
        await self.session.commit()

    async def bootstrap_local_ocr(self) -> None:
        """Register the bundled OCR server once, when it answers. If an admin deletes it, it stays deleted."""
        settings = get_settings()
        if not settings.local_ocr_url:
            return
        done = select(AuditEvent.id).where(AuditEvent.action == OCR_BOOTSTRAPPED).limit(1)
        if await self.session.scalar(done):
            return
        try:  # not running yet (or its profile is off): try again on the next start
            served = await client_for(Provider(kind="ocr_server", base_url=settings.local_ocr_url)).list_models()
        except ProviderError:
            return
        if settings.local_ocr_model not in served:
            return
        provider = Provider(name="Local OCR", kind="ocr_server", base_url=settings.local_ocr_url)
        self.session.add(provider)
        await self.session.flush()
        self.session.add(
            AIModel(provider_id=provider.id, name=settings.local_ocr_model, label="Arabic + English", type="ocr")
        )
        self.audit.record(SYSTEM, OCR_BOOTSTRAPPED, target_type="provider", target_id=provider.id)
        await self.session.commit()

    async def default_ocr_model(self) -> AIModel | None:
        """The reading model a new document project starts with: the bundled one, else the only one."""
        query = select(AIModel).where(AIModel.type == "ocr").order_by(AIModel.created_at)
        models = list(await self.session.scalars(query))
        local = get_settings().local_ocr_url
        for model in models:
            if local and model.provider.base_url == local and model.name == get_settings().local_ocr_model:
                return model
        return models[0] if len(models) == 1 else None

    # ---------- helpers ----------

    async def _models_of(self, provider_id: uuid.UUID) -> list[AIModel]:
        return list(await self.session.scalars(select(AIModel).where(AIModel.provider_id == provider_id)))

    async def _ensure_models_unused(self, model_ids: list[uuid.UUID]) -> None:
        if not model_ids:
            return
        from workbook.modules.knowledge.models import KnowledgeBase

        used = await self.session.scalar(
            select(func.count()).select_from(KnowledgeBase).where(KnowledgeBase.embedding_model_id.in_(model_ids))
        )
        if used:
            raise Conflict("This model is used by a knowledge base. Delete or re-create that knowledge base first.")
        from workbook.modules.documents.models import DocModel, DocProject

        for column in (DocProject.reading_model_id, DocModel.reading_model_id):
            if await self.session.scalar(select(column).where(column.in_(model_ids)).limit(1)):
                raise Conflict(
                    "This model reads documents for a document project. Change or delete that project first."
                )

    @staticmethod
    def _out(provider: Provider, model_count: int) -> ProviderOut:
        return ProviderOut(
            id=provider.id,
            created_at=provider.created_at,
            name=provider.name,
            kind=provider.kind,
            base_url=provider.base_url,
            has_api_key=bool(provider.api_key_encrypted),
            model_count=model_count,
        )


def pretty_label(name: str) -> str:
    base, _, tag = name.partition(":")
    words = base.replace("-", " ").replace("_", " ").split()
    pretty = " ".join(w[:1].upper() + w[1:] for w in words)
    return f"{pretty} {tag.upper()}" if tag and tag != "latest" else pretty
