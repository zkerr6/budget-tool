"""Auto-discovers and registers all ingestors in the ingestors package."""

import importlib
import logging
import pkgutil
from typing import Optional

from app.ingestors.base import AbstractIngestor

logger = logging.getLogger(__name__)


class IngestorRegistry:
    """Registry that auto-discovers AbstractIngestor subclasses."""

    _ingestors: list[type[AbstractIngestor]] = []

    @classmethod
    def discover(cls) -> None:
        """Import all modules in the ingestors package and register subclasses."""
        cls._ingestors.clear()
        package = importlib.import_module("app.ingestors")

        for _importer, modname, _ispkg in pkgutil.iter_modules(package.__path__):
            if modname in ("base", "registry"):
                continue
            module = importlib.import_module(f"app.ingestors.{modname}")
            for attr_name in dir(module):
                attr = getattr(module, attr_name)
                if (
                    isinstance(attr, type)
                    and issubclass(attr, AbstractIngestor)
                    and attr is not AbstractIngestor
                ):
                    cls._ingestors.append(attr)
                    logger.info("Registered ingestor: %s", attr.display_name())

        logger.info("Discovered %d ingestors", len(cls._ingestors))

    @classmethod
    def detect(cls, pdf_text: str) -> Optional[type[AbstractIngestor]]:
        """Try each registered ingestor's signature() against PDF text.

        Args:
            pdf_text: The raw text extracted from the PDF.

        Returns:
            The matching ingestor class, or None if no match.
        """
        for ingestor_cls in cls._ingestors:
            if ingestor_cls.signature(pdf_text):
                logger.info("Auto-detected ingestor: %s", ingestor_cls.display_name())
                return ingestor_cls
        return None

    @classmethod
    def all(cls) -> list[type[AbstractIngestor]]:
        """Return all registered ingestor classes."""
        return list(cls._ingestors)
