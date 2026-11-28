"""anatomy: a layout-aware, deterministic resume parsing engine."""

__version__ = "0.1.0"

from anatomy.models import Resume
from anatomy.pipeline import parse, parse_document

__all__ = ["Resume", "__version__", "parse", "parse_document"]
