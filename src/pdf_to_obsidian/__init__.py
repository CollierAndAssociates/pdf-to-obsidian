"""
PDF-to-Obsidian Agentic Converter

Enterprise-grade multi-agent system for converting PDF documents
to Obsidian-formatted markdown notes with image extraction.

Copyright (C) 2024 C Tech Solutions LLC. All rights reserved.
"""

__version__ = "1.0.0"
__author__ = "C Tech Solutions LLC"
__email__ = "andy@ctechsolutions.com"

from .config import RuntimeConfig, PathConfig, ProcessingConfig
from .agents.orchestrator import AgentOrchestrator

__all__ = [
    "RuntimeConfig",
    "PathConfig", 
    "ProcessingConfig",
    "AgentOrchestrator",
    "__version__",
]
