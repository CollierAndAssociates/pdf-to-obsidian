"""
PDF Extractor Agent - Agent 1 in the processing pipeline.

Responsible for:
- Reading all text content from PDF with positional information
- Extracting all images and graphics with bounding boxes
- Preserving document structure and reading order
- Moving processed PDFs to output folder

Uses PyMuPDF (fitz) as the primary extraction engine for optimal
text positioning and image extraction capabilities.

Copyright (C) 2024 C Tech Solutions LLC. All rights reserved.
"""

from __future__ import annotations

import shutil
from dataclasses import dataclass
from datetime import datetime
from io import BytesIO
from pathlib import Path
from typing import Any

import fitz  # PyMuPDF

from ..config import RuntimeConfig
from ..models.document import (
    BoundingBox,
    ContentType,
    DocumentMetadata,
    ExtractedDocument,
    ImageBlock,
    PageContent,
    TableBlock,
    TextBlock,
)
from .base import BaseAgent


@dataclass
class ExtractorInput:
    """Input for the extractor agent."""
    
    pdf_path: Path
    config: RuntimeConfig


@dataclass
class ExtractorOutput:
    """Output from the extractor agent."""
    
    document: ExtractedDocument
    original_path: Path
    moved_to_path: Path


class PDFExtractorAgent(BaseAgent[ExtractorInput, ExtractorOutput]):
    """
    Agent 1: PDF Content Extraction
    
    Extracts all content from a PDF file including:
    - Text blocks with font information and positioning
    - Images and graphics with original quality
    - Tables (when detectable)
    - Document metadata
    
    After extraction, moves the original PDF to the processed folder.
    """
    
    def __init__(self):
        super().__init__(name="PDFExtractor")
        self._min_image_size = 50  # Minimum dimension in pixels
        self._image_dpi = 150
    
    async def _on_initialize(self) -> None:
        """Verify PyMuPDF is available."""
        # PyMuPDF is imported at module level, this is just for verification
        self.logger.info(f"PyMuPDF version: {fitz.version}")
    
    async def process(self, input_data: ExtractorInput) -> ExtractorOutput:
        """
        Extract all content from the PDF file.
        
        Args:
            input_data: Contains PDF path and configuration
            
        Returns:
            ExtractorOutput with complete document content
        """
        pdf_path = input_data.pdf_path
        config = input_data.config
        
        self._min_image_size = config.processing.min_image_size_px
        self._image_dpi = config.processing.image_dpi
        
        self.logger.info(f"Opening PDF: {pdf_path.name}", file_size=pdf_path.stat().st_size)
        
        # Open PDF with PyMuPDF
        doc = fitz.open(str(pdf_path))
        
        try:
            # Extract metadata
            metadata = self._extract_metadata(doc, pdf_path)
            self.logger.debug(f"Extracted metadata: title={metadata.title}, pages={metadata.page_count}")
            
            # Extract content from all pages
            pages: list[PageContent] = []
            total_images = 0
            total_text_blocks = 0
            
            for page_num in range(len(doc)):
                page = doc[page_num]
                page_content = await self._extract_page_content(page, page_num + 1, config)
                pages.append(page_content)
                
                total_images += len(page_content.image_blocks)
                total_text_blocks += len(page_content.text_blocks)
                
                self.logger.debug(
                    f"Page {page_num + 1}: {len(page_content.text_blocks)} text blocks, "
                    f"{len(page_content.image_blocks)} images"
                )
            
            # Create extracted document
            extracted_doc = ExtractedDocument(
                source_path=pdf_path,
                metadata=metadata,
                pages=pages,
                extraction_timestamp=datetime.now(),
            )
            
            # Update metrics
            self.metrics.items_processed = len(pages)
            self.metrics.bytes_processed = pdf_path.stat().st_size
            self.metrics.record_metric("total_images", total_images)
            self.metrics.record_metric("total_text_blocks", total_text_blocks)
            
            self.logger.info(
                f"Extraction complete",
                pages=len(pages),
                images=total_images,
                text_blocks=total_text_blocks,
            )
            
        finally:
            doc.close()
        
        # Move PDF to processed folder
        moved_path = await self._move_to_processed(pdf_path, config.paths.output_processed_folder)
        
        return ExtractorOutput(
            document=extracted_doc,
            original_path=pdf_path,
            moved_to_path=moved_path,
        )
    
    def _extract_metadata(self, doc: fitz.Document, pdf_path: Path) -> DocumentMetadata:
        """Extract PDF metadata."""
        meta = doc.metadata or {}
        
        # Parse dates if present
        creation_date = None
        mod_date = None
        
        if meta.get("creationDate"):
            creation_date = self._parse_pdf_date(meta["creationDate"])
        if meta.get("modDate"):
            mod_date = self._parse_pdf_date(meta["modDate"])
        
        # Parse keywords
        keywords = []
        if meta.get("keywords"):
            keywords = [k.strip() for k in meta["keywords"].split(",") if k.strip()]
        
        return DocumentMetadata(
            title=meta.get("title") or pdf_path.stem,
            author=meta.get("author"),
            subject=meta.get("subject"),
            keywords=keywords,
            creator=meta.get("creator"),
            producer=meta.get("producer"),
            creation_date=creation_date,
            modification_date=mod_date,
            page_count=len(doc),
            file_size_bytes=pdf_path.stat().st_size,
        )
    
    def _parse_pdf_date(self, date_str: str) -> datetime | None:
        """Parse PDF date format (D:YYYYMMDDHHmmSS)."""
        try:
            # Remove the D: prefix if present
            if date_str.startswith("D:"):
                date_str = date_str[2:]
            
            # Handle various lengths
            if len(date_str) >= 14:
                return datetime.strptime(date_str[:14], "%Y%m%d%H%M%S")
            elif len(date_str) >= 8:
                return datetime.strptime(date_str[:8], "%Y%m%d")
        except (ValueError, IndexError):
            pass
        return None
    
    async def _extract_page_content(
        self,
        page: fitz.Page,
        page_number: int,
        config: RuntimeConfig,
    ) -> PageContent:
        """Extract all content from a single page."""
        rect = page.rect
        
        page_content = PageContent(
            page_number=page_number,
            width=rect.width,
            height=rect.height,
        )
        
        # Extract text blocks with positioning
        text_blocks = self._extract_text_blocks(page, page_number)
        page_content.text_blocks = text_blocks
        
        # Extract images
        image_blocks = await self._extract_images(page, page_number)
        page_content.image_blocks = image_blocks
        
        # Extract tables if enabled
        if config.processing.extract_tables:
            table_blocks = self._extract_tables(page, page_number)
            page_content.table_blocks = table_blocks
        
        return page_content
    
    def _extract_text_blocks(self, page: fitz.Page, page_number: int) -> list[TextBlock]:
        """Extract text blocks with font and position information."""
        text_blocks: list[TextBlock] = []
        
        # Get text as dictionary with positioning
        blocks = page.get_text("dict", flags=fitz.TEXT_PRESERVE_WHITESPACE)["blocks"]
        
        reading_order = 0
        
        for block in blocks:
            if block["type"] != 0:  # Type 0 is text
                continue
            
            block_bbox = BoundingBox(
                x0=block["bbox"][0],
                y0=block["bbox"][1],
                x1=block["bbox"][2],
                y1=block["bbox"][3],
                page_number=page_number,
            )
            
            # Process each line in the block
            for line in block.get("lines", []):
                line_text_parts = []
                font_name = None
                font_size = None
                is_bold = False
                is_italic = False
                
                for span in line.get("spans", []):
                    text = span.get("text", "")
                    if not text.strip():
                        continue
                    
                    line_text_parts.append(text)
                    
                    # Capture font info from first span
                    if font_name is None:
                        font_name = span.get("font", "")
                        font_size = span.get("size", 0)
                        
                        # Detect bold/italic from font name
                        font_lower = font_name.lower()
                        is_bold = "bold" in font_lower or "heavy" in font_lower
                        is_italic = "italic" in font_lower or "oblique" in font_lower
                
                line_text = "".join(line_text_parts)
                if not line_text.strip():
                    continue
                
                # Determine content type based on font size
                content_type = self._classify_text_block(line_text, font_size, is_bold)
                
                line_bbox = BoundingBox(
                    x0=line["bbox"][0],
                    y0=line["bbox"][1],
                    x1=line["bbox"][2],
                    y1=line["bbox"][3],
                    page_number=page_number,
                )
                
                text_block = TextBlock(
                    content=line_text,
                    content_type=content_type,
                    bbox=line_bbox,
                    font_name=font_name,
                    font_size=font_size,
                    is_bold=is_bold,
                    is_italic=is_italic,
                    reading_order=reading_order,
                )
                text_blocks.append(text_block)
                reading_order += 1
        
        return text_blocks
    
    def _classify_text_block(
        self,
        text: str,
        font_size: float | None,
        is_bold: bool,
    ) -> ContentType:
        """Classify text block type based on content and formatting."""
        if font_size is None:
            return ContentType.PARAGRAPH
        
        # Heading detection heuristics
        if is_bold and font_size >= 14:
            return ContentType.HEADING
        if font_size >= 18:
            return ContentType.HEADING
        
        # List item detection
        stripped = text.strip()
        if stripped and (
            stripped[0] in "•●○◦-–—*" or
            (len(stripped) > 2 and stripped[0].isdigit() and stripped[1] in ".)")
        ):
            return ContentType.LIST_ITEM
        
        return ContentType.PARAGRAPH
    
    async def _extract_images(self, page: fitz.Page, page_number: int) -> list[ImageBlock]:
        """Extract all images from a page."""
        image_blocks: list[ImageBlock] = []
        reading_order = 0
        
        # Get image list from page
        image_list = page.get_images(full=True)
        
        for img_index, img_info in enumerate(image_list):
            try:
                xref = img_info[0]
                
                # Extract image
                base_image = page.parent.extract_image(xref)
                if not base_image:
                    continue
                
                image_bytes = base_image["image"]
                image_ext = base_image.get("ext", "png")
                width = base_image.get("width", 0)
                height = base_image.get("height", 0)
                
                # Skip small images (likely icons or artifacts)
                if width < self._min_image_size or height < self._min_image_size:
                    continue
                
                # Get image position on page
                img_rects = page.get_image_rects(xref)
                if img_rects:
                    rect = img_rects[0]
                    bbox = BoundingBox(
                        x0=rect.x0,
                        y0=rect.y0,
                        x1=rect.x1,
                        y1=rect.y1,
                        page_number=page_number,
                    )
                else:
                    # Fallback: use page dimensions
                    bbox = BoundingBox(
                        x0=0,
                        y0=0,
                        x1=width,
                        y1=height,
                        page_number=page_number,
                    )
                
                # Convert to PNG if needed for consistency
                if image_ext.lower() not in ("png", "jpg", "jpeg"):
                    from PIL import Image
                    img = Image.open(BytesIO(image_bytes))
                    buffer = BytesIO()
                    img.save(buffer, format="PNG")
                    image_bytes = buffer.getvalue()
                    image_ext = "png"
                
                image_block = ImageBlock(
                    bbox=bbox,
                    image_data=image_bytes,
                    image_format=image_ext,
                    width_px=width,
                    height_px=height,
                    dpi=self._image_dpi,
                    reading_order=reading_order,
                )
                image_blocks.append(image_block)
                reading_order += 1
                
            except Exception as e:
                self.logger.warning(f"Failed to extract image {img_index}: {e}")
                continue
        
        # Also capture page regions that might be vector graphics
        # by rendering them as images
        drawings = page.get_drawings()
        if drawings and len(drawings) > 5:  # Likely contains significant graphics
            try:
                # Render the page at high resolution
                mat = fitz.Matrix(self._image_dpi / 72, self._image_dpi / 72)
                pix = page.get_pixmap(matrix=mat, alpha=False)
                
                # Only add if page has significant non-text content
                # (heuristic: many drawings usually means figures/charts)
                if len(drawings) > 20:
                    self.logger.debug(f"Page {page_number} has {len(drawings)} vector drawings")
                    
            except Exception as e:
                self.logger.debug(f"Could not render vector graphics: {e}")
        
        return image_blocks
    
    def _extract_tables(self, page: fitz.Page, page_number: int) -> list[TableBlock]:
        """Extract tables from the page using PyMuPDF's table detection."""
        table_blocks: list[TableBlock] = []
        
        try:
            # PyMuPDF 1.23+ has built-in table detection
            tables = page.find_tables()
            
            for table_index, table in enumerate(tables):
                # Extract table data
                table_data = table.extract()
                
                if not table_data or len(table_data) < 2:
                    continue
                
                # Clean up cell data
                cleaned_rows = []
                for row in table_data:
                    cleaned_row = [
                        (cell or "").strip() if cell else ""
                        for cell in row
                    ]
                    cleaned_rows.append(cleaned_row)
                
                bbox = BoundingBox(
                    x0=table.bbox[0],
                    y0=table.bbox[1],
                    x1=table.bbox[2],
                    y1=table.bbox[3],
                    page_number=page_number,
                )
                
                table_block = TableBlock(
                    bbox=bbox,
                    rows=cleaned_rows,
                    has_header=True,  # Assume first row is header
                    reading_order=table_index,
                )
                table_blocks.append(table_block)
                
        except Exception as e:
            self.logger.debug(f"Table extraction failed: {e}")
        
        return table_blocks
    
    async def _move_to_processed(self, pdf_path: Path, processed_folder: Path) -> Path:
        """Move the processed PDF to the output folder."""
        dest_path = processed_folder / pdf_path.name
        
        # Handle filename conflicts
        if dest_path.exists():
            stem = pdf_path.stem
            suffix = pdf_path.suffix
            counter = 1
            while dest_path.exists():
                dest_path = processed_folder / f"{stem}_{counter}{suffix}"
                counter += 1
        
        shutil.move(str(pdf_path), str(dest_path))
        self.logger.info(f"Moved PDF to: {dest_path}")
        
        return dest_path
