"""
Data models for PDF content extraction and Obsidian conversion.

This module defines the core data structures used throughout the multi-agent
pipeline for PDF processing. All models use Pydantic v2 for runtime validation.

Copyright (C) 2024 C Tech Solutions LLC. All rights reserved.
"""

from __future__ import annotations

from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field, field_validator


class ContentType(str, Enum):
    """Enumeration of supported content block types within a PDF."""
    
    TEXT = "text"
    HEADING = "heading"
    PARAGRAPH = "paragraph"
    LIST_ITEM = "list_item"
    TABLE = "table"
    IMAGE = "image"
    FIGURE = "figure"
    CODE_BLOCK = "code_block"
    BLOCKQUOTE = "blockquote"
    HORIZONTAL_RULE = "horizontal_rule"
    PAGE_BREAK = "page_break"


class BoundingBox(BaseModel):
    """Represents a rectangular region on a PDF page."""
    
    model_config = ConfigDict(frozen=True)
    
    x0: float = Field(..., description="Left coordinate")
    y0: float = Field(..., description="Top coordinate")
    x1: float = Field(..., description="Right coordinate")
    y1: float = Field(..., description="Bottom coordinate")
    page_number: int = Field(..., ge=1, description="1-indexed page number")
    
    @property
    def width(self) -> float:
        """Calculate bounding box width."""
        return abs(self.x1 - self.x0)
    
    @property
    def height(self) -> float:
        """Calculate bounding box height."""
        return abs(self.y1 - self.y0)
    
    @property
    def area(self) -> float:
        """Calculate bounding box area."""
        return self.width * self.height
    
    def contains(self, other: BoundingBox) -> bool:
        """Check if this bounding box contains another."""
        return (
            self.x0 <= other.x0
            and self.y0 <= other.y0
            and self.x1 >= other.x1
            and self.y1 >= other.y1
            and self.page_number == other.page_number
        )


class TextBlock(BaseModel):
    """Represents a block of extracted text with positional metadata."""
    
    model_config = ConfigDict(frozen=True)
    
    id: UUID = Field(default_factory=uuid4)
    content: str = Field(..., description="Raw text content")
    content_type: ContentType = Field(default=ContentType.TEXT)
    bbox: BoundingBox = Field(..., description="Position on page")
    font_name: str | None = Field(default=None, description="Font family name")
    font_size: float | None = Field(default=None, ge=0, description="Font size in points")
    is_bold: bool = Field(default=False)
    is_italic: bool = Field(default=False)
    reading_order: int = Field(default=0, ge=0, description="Sequential reading order")
    
    @field_validator("content")
    @classmethod
    def normalize_whitespace(cls, v: str) -> str:
        """Normalize but preserve meaningful whitespace."""
        if not v:
            return v
        # Replace multiple spaces with single, but preserve newlines
        lines = v.split("\n")
        normalized_lines = [" ".join(line.split()) for line in lines]
        return "\n".join(normalized_lines)


class ImageBlock(BaseModel):
    """Represents an extracted image or figure from the PDF."""
    
    model_config = ConfigDict(frozen=True)
    
    id: UUID = Field(default_factory=uuid4)
    bbox: BoundingBox = Field(..., description="Position on page")
    image_data: bytes = Field(..., description="Raw image bytes")
    image_format: str = Field(default="png", description="Image format (png, jpg, etc.)")
    width_px: int = Field(..., ge=1, description="Image width in pixels")
    height_px: int = Field(..., ge=1, description="Image height in pixels")
    dpi: int = Field(default=150, ge=72, description="Resolution in DPI")
    alt_text: str | None = Field(default=None, description="Generated alt text")
    caption: str | None = Field(default=None, description="Detected caption")
    reading_order: int = Field(default=0, ge=0)
    
    @property
    def filename_stem(self) -> str:
        """Generate a unique filename stem for this image."""
        return f"img_{self.bbox.page_number:04d}_{self.id.hex[:8]}"


class TableBlock(BaseModel):
    """Represents an extracted table with cell data."""
    
    model_config = ConfigDict(frozen=True)
    
    id: UUID = Field(default_factory=uuid4)
    bbox: BoundingBox = Field(..., description="Position on page")
    rows: list[list[str]] = Field(..., description="Table data as 2D array")
    has_header: bool = Field(default=True, description="First row is header")
    reading_order: int = Field(default=0, ge=0)
    
    @property
    def num_rows(self) -> int:
        """Number of rows in the table."""
        return len(self.rows)
    
    @property
    def num_cols(self) -> int:
        """Number of columns in the table."""
        return max(len(row) for row in self.rows) if self.rows else 0


class PageContent(BaseModel):
    """Aggregated content from a single PDF page."""
    
    model_config = ConfigDict(frozen=False)
    
    page_number: int = Field(..., ge=1)
    width: float = Field(..., gt=0, description="Page width in points")
    height: float = Field(..., gt=0, description="Page height in points")
    text_blocks: list[TextBlock] = Field(default_factory=list)
    image_blocks: list[ImageBlock] = Field(default_factory=list)
    table_blocks: list[TableBlock] = Field(default_factory=list)
    
    def get_all_blocks_sorted(self) -> list[TextBlock | ImageBlock | TableBlock]:
        """Return all content blocks sorted by reading order."""
        all_blocks: list[TextBlock | ImageBlock | TableBlock] = [
            *self.text_blocks,
            *self.image_blocks,
            *self.table_blocks,
        ]
        return sorted(all_blocks, key=lambda b: b.reading_order)


class DocumentMetadata(BaseModel):
    """Metadata extracted from the PDF document."""
    
    model_config = ConfigDict(frozen=True)
    
    title: str | None = Field(default=None)
    author: str | None = Field(default=None)
    subject: str | None = Field(default=None)
    keywords: list[str] = Field(default_factory=list)
    creator: str | None = Field(default=None)
    producer: str | None = Field(default=None)
    creation_date: datetime | None = Field(default=None)
    modification_date: datetime | None = Field(default=None)
    page_count: int = Field(default=0, ge=0)
    file_size_bytes: int = Field(default=0, ge=0)


class ExtractedDocument(BaseModel):
    """Complete extracted content from a PDF document."""
    
    model_config = ConfigDict(frozen=False)
    
    id: UUID = Field(default_factory=uuid4)
    source_path: Path = Field(..., description="Original PDF file path")
    metadata: DocumentMetadata = Field(...)
    pages: list[PageContent] = Field(default_factory=list)
    extraction_timestamp: datetime = Field(default_factory=datetime.now)
    extraction_errors: list[str] = Field(default_factory=list)
    
    @property
    def total_images(self) -> int:
        """Count total images across all pages."""
        return sum(len(page.image_blocks) for page in self.pages)
    
    @property
    def total_tables(self) -> int:
        """Count total tables across all pages."""
        return sum(len(page.table_blocks) for page in self.pages)
    
    @property
    def total_text_blocks(self) -> int:
        """Count total text blocks across all pages."""
        return sum(len(page.text_blocks) for page in self.pages)


class ProcessedImage(BaseModel):
    """Image that has been processed and saved to the assets folder."""
    
    model_config = ConfigDict(frozen=True)
    
    original_id: UUID = Field(..., description="Original ImageBlock UUID")
    saved_path: Path = Field(..., description="Path where image was saved")
    obsidian_link: str = Field(..., description="Obsidian-compatible link syntax")
    page_number: int = Field(..., ge=1)
    reading_order: int = Field(default=0, ge=0)


class ObsidianNote(BaseModel):
    """Final Obsidian-formatted markdown note."""
    
    model_config = ConfigDict(frozen=False)
    
    id: UUID = Field(default_factory=uuid4)
    source_document_id: UUID = Field(...)
    title: str = Field(...)
    frontmatter: dict[str, Any] = Field(default_factory=dict)
    content: str = Field(default="", description="Markdown content body")
    tags: list[str] = Field(default_factory=list)
    linked_images: list[ProcessedImage] = Field(default_factory=list)
    output_path: Path | None = Field(default=None)
    created_at: datetime = Field(default_factory=datetime.now)
