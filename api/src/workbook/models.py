"""Imports every ORM model so `Base.metadata` is complete (used by Alembic and the app)."""

from workbook.core.db import Base
from workbook.infrastructure.queue import Job
from workbook.modules.agents.models import Agent, agent_knowledge
from workbook.modules.apikeys.models import ApiKey
from workbook.modules.audit.models import AuditEvent
from workbook.modules.chat.models import Conversation, Message
from workbook.modules.documents.models import (
    DocApiKey,
    DocField,
    DocFile,
    DocLabel,
    DocModel,
    DocProject,
    DocRead,
    DocRun,
    DocType,
)
from workbook.modules.identity.models import AuthSession, User
from workbook.modules.knowledge.models import Chunk, Document, KnowledgeBase
from workbook.modules.providers.models import AIModel, Provider

__all__ = [
    "AIModel",
    "Agent",
    "ApiKey",
    "AuditEvent",
    "AuthSession",
    "Base",
    "Chunk",
    "Conversation",
    "DocApiKey",
    "DocField",
    "DocFile",
    "DocLabel",
    "DocModel",
    "DocProject",
    "DocRead",
    "DocRun",
    "DocType",
    "Document",
    "Job",
    "KnowledgeBase",
    "Message",
    "Provider",
    "User",
    "agent_knowledge",
]
