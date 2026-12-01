"""Beanie ODM document model registry."""

from beanie import Document

# Document models will be registered here in PR 2.
DOCUMENT_MODELS: list[type[Document]] = []

__all__ = ["DOCUMENT_MODELS"]
