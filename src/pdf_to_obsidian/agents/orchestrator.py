"""
Agent Orchestrator - Coordinates the multi-agent PDF processing pipeline.

Manages the sequential execution of:
1. PDF Extractor Agent - Reads content from PDFs
2. Asset Processor Agent - Saves images to assets folder
3. Markdown Converter Agent - Generates Obsidian notes

Provides batch processing capabilities with progress tracking,
error handling, and comprehensive metrics collection.

Copyright (C) 2024 C Tech Solutions LLC. All rights reserved.
"""

from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

from ..config import RuntimeConfig
from ..models.document import ObsidianNote
from ..utils.logging import (
    AgentLogger,
    console,
    create_progress_bar,
    print_agent_status,
    print_summary_stats,
)
from .asset_processor import AssetProcessorAgent, AssetProcessorInput
from .base import AgentResult
from .extractor import ExtractorInput, PDFExtractorAgent
from .markdown_converter import MarkdownConverterAgent, MarkdownConverterInput


@dataclass
class ProcessingResult:
    """Result of processing a single PDF."""
    
    pdf_path: Path
    success: bool
    note_path: Path | None = None
    images_extracted: int = 0
    error: str | None = None
    duration_ms: float = 0
    
    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary for reporting."""
        return {
            "file": self.pdf_path.name,
            "success": self.success,
            "note": str(self.note_path) if self.note_path else None,
            "images": self.images_extracted,
            "error": self.error,
            "duration_ms": round(self.duration_ms, 2),
        }


@dataclass
class BatchProcessingResult:
    """Result of processing multiple PDFs."""
    
    total_files: int = 0
    successful: int = 0
    failed: int = 0
    total_images: int = 0
    total_notes: int = 0
    total_duration_seconds: float = 0
    results: list[ProcessingResult] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)


class AgentOrchestrator:
    """
    Orchestrates the multi-agent PDF processing pipeline.
    
    Coordinates three specialized agents:
    - PDFExtractorAgent: Content extraction
    - AssetProcessorAgent: Image processing
    - MarkdownConverterAgent: Note generation
    
    Supports batch processing with progress tracking and detailed metrics.
    """
    
    def __init__(self, config: RuntimeConfig):
        """
        Initialize the orchestrator with configuration.
        
        Args:
            config: Runtime configuration with paths and settings
        """
        self.config = config
        self.logger = AgentLogger("Orchestrator")
        
        # Initialize agents
        self.extractor = PDFExtractorAgent()
        self.asset_processor = AssetProcessorAgent()
        self.markdown_converter = MarkdownConverterAgent()
        
        self._initialized = False
    
    async def initialize(self) -> None:
        """Initialize all agents."""
        if self._initialized:
            return
        
        self.logger.info("Initializing agent pipeline")
        
        print_agent_status("PDFExtractor", "initializing")
        await self.extractor.initialize()
        print_agent_status("PDFExtractor", "completed")
        
        print_agent_status("AssetProcessor", "initializing")
        await self.asset_processor.initialize()
        print_agent_status("AssetProcessor", "completed")
        
        print_agent_status("MarkdownConverter", "initializing")
        await self.markdown_converter.initialize()
        print_agent_status("MarkdownConverter", "completed")
        
        self._initialized = True
        self.logger.info("All agents initialized")
    
    async def process_single(self, pdf_path: Path) -> ProcessingResult:
        """
        Process a single PDF through the full pipeline.
        
        Args:
            pdf_path: Path to the PDF file
            
        Returns:
            ProcessingResult with status and output details
        """
        start_time = time.time()
        
        self.logger.info(f"Processing: {pdf_path.name}")
        
        try:
            # Stage 1: Extract content
            print_agent_status("PDFExtractor", "processing", pdf_path.name)
            extractor_input = ExtractorInput(pdf_path=pdf_path, config=self.config)
            extractor_result = await self.extractor.execute(extractor_input)
            
            if not extractor_result.success:
                return ProcessingResult(
                    pdf_path=pdf_path,
                    success=False,
                    error=f"Extraction failed: {extractor_result.error}",
                    duration_ms=(time.time() - start_time) * 1000,
                )
            
            # Stage 2: Process assets
            print_agent_status("AssetProcessor", "processing", f"{extractor_result.data.document.total_images} images")
            asset_input = AssetProcessorInput(
                extractor_output=extractor_result.data,
                config=self.config,
            )
            asset_result = await self.asset_processor.execute(asset_input)
            
            if not asset_result.success:
                return ProcessingResult(
                    pdf_path=pdf_path,
                    success=False,
                    error=f"Asset processing failed: {asset_result.error}",
                    duration_ms=(time.time() - start_time) * 1000,
                )
            
            # Stage 3: Convert to markdown
            print_agent_status("MarkdownConverter", "processing", "generating note")
            markdown_input = MarkdownConverterInput(
                asset_output=asset_result.data,
                config=self.config,
            )
            markdown_result = await self.markdown_converter.execute(markdown_input)
            
            if not markdown_result.success:
                return ProcessingResult(
                    pdf_path=pdf_path,
                    success=False,
                    error=f"Markdown conversion failed: {markdown_result.error}",
                    duration_ms=(time.time() - start_time) * 1000,
                )
            
            duration_ms = (time.time() - start_time) * 1000
            
            self.logger.info(
                f"Successfully processed: {pdf_path.name}",
                output=markdown_result.data.output_path.name,
                images=len(asset_result.data.processed_images),
                duration_ms=round(duration_ms, 2),
            )
            
            return ProcessingResult(
                pdf_path=pdf_path,
                success=True,
                note_path=markdown_result.data.output_path,
                images_extracted=len(asset_result.data.processed_images),
                duration_ms=duration_ms,
            )
            
        except Exception as e:
            duration_ms = (time.time() - start_time) * 1000
            error_msg = f"{type(e).__name__}: {str(e)}"
            
            self.logger.error(f"Pipeline failed for {pdf_path.name}: {error_msg}")
            
            return ProcessingResult(
                pdf_path=pdf_path,
                success=False,
                error=error_msg,
                duration_ms=duration_ms,
            )
    
    async def process_batch(
        self,
        pdf_paths: list[Path],
        show_progress: bool = True,
    ) -> BatchProcessingResult:
        """
        Process multiple PDFs through the pipeline.
        
        Args:
            pdf_paths: List of PDF file paths
            show_progress: Whether to display progress bar
            
        Returns:
            BatchProcessingResult with aggregate statistics
        """
        await self.initialize()
        
        batch_result = BatchProcessingResult(total_files=len(pdf_paths))
        start_time = time.time()
        
        self.logger.info(f"Starting batch processing of {len(pdf_paths)} PDFs")
        
        if show_progress:
            progress = create_progress_bar()
            task = progress.add_task("[cyan]Processing PDFs...", total=len(pdf_paths))
            progress.start()
        
        for i, pdf_path in enumerate(pdf_paths):
            if show_progress:
                progress.update(task, description=f"[cyan]Processing: {pdf_path.name[:40]}...")
            
            result = await self.process_single(pdf_path)
            batch_result.results.append(result)
            
            if result.success:
                batch_result.successful += 1
                batch_result.total_notes += 1
                batch_result.total_images += result.images_extracted
            else:
                batch_result.failed += 1
                batch_result.errors.append(f"{pdf_path.name}: {result.error}")
            
            if show_progress:
                progress.advance(task)
        
        if show_progress:
            progress.stop()
        
        batch_result.total_duration_seconds = time.time() - start_time
        
        self.logger.info(
            "Batch processing complete",
            successful=batch_result.successful,
            failed=batch_result.failed,
            total_images=batch_result.total_images,
            duration_seconds=round(batch_result.total_duration_seconds, 2),
        )
        
        # Print summary
        print_summary_stats(
            total_pdfs=batch_result.total_files,
            successful=batch_result.successful,
            failed=batch_result.failed,
            total_images=batch_result.total_images,
            total_notes=batch_result.total_notes,
            duration_seconds=batch_result.total_duration_seconds,
        )
        
        # Report errors if any
        if batch_result.errors:
            console.print("\n[bold red]Errors:[/bold red]")
            for error in batch_result.errors[:10]:  # Limit to first 10
                console.print(f"  • {error}")
            if len(batch_result.errors) > 10:
                console.print(f"  ... and {len(batch_result.errors) - 10} more errors")
        
        return batch_result
    
    async def cleanup(self) -> None:
        """Clean up all agent resources."""
        self.logger.info("Cleaning up agents")
        await self.extractor.cleanup()
        await self.asset_processor.cleanup()
        await self.markdown_converter.cleanup()
    
    @staticmethod
    def discover_pdfs(input_folder: Path) -> list[Path]:
        """
        Discover all PDF files in the input folder.
        
        Args:
            input_folder: Folder to search for PDFs
            
        Returns:
            List of PDF file paths sorted by name
        """
        pdf_files = list(input_folder.glob("*.pdf"))
        pdf_files.extend(input_folder.glob("*.PDF"))
        
        # Remove duplicates and sort
        unique_files = list(set(pdf_files))
        return sorted(unique_files, key=lambda p: p.name.lower())
