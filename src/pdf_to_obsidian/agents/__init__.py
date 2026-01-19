"""Multi-agent processing pipeline for PDF to Obsidian conversion."""

from .base import AgentPipeline, AgentResult, AgentStatus, BaseAgent
from .extractor import ExtractorInput, ExtractorOutput, PDFExtractorAgent
from .asset_processor import AssetProcessorAgent, AssetProcessorInput, AssetProcessorOutput
from .markdown_converter import (
    MarkdownConverterAgent,
    MarkdownConverterInput,
    MarkdownConverterOutput,
)
from .orchestrator import AgentOrchestrator, BatchProcessingResult, ProcessingResult

__all__ = [
    # Base
    "BaseAgent",
    "AgentPipeline",
    "AgentResult",
    "AgentStatus",
    # Extractor
    "PDFExtractorAgent",
    "ExtractorInput",
    "ExtractorOutput",
    # Asset Processor
    "AssetProcessorAgent",
    "AssetProcessorInput",
    "AssetProcessorOutput",
    # Markdown Converter
    "MarkdownConverterAgent",
    "MarkdownConverterInput",
    "MarkdownConverterOutput",
    # Orchestrator
    "AgentOrchestrator",
    "ProcessingResult",
    "BatchProcessingResult",
]
