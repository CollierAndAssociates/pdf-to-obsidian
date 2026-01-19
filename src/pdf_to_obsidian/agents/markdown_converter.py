"""
Markdown Converter Agent - Agent 3 in the processing pipeline.

Responsible for:
- Converting extracted text to well-formatted markdown
- Integrating image links at correct positions
- Generating Obsidian frontmatter with metadata
- Auto-generating relevant tags from content
- Preserving document structure and hierarchy

Copyright (C) 2024 C Tech Solutions LLC. All rights reserved.
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any
from uuid import UUID

import yaml

from ..config import RuntimeConfig
from ..models.document import (
    ContentType,
    ExtractedDocument,
    ImageBlock,
    ObsidianNote,
    PageContent,
    ProcessedImage,
    TableBlock,
    TextBlock,
)
from .asset_processor import AssetProcessorOutput
from .base import BaseAgent


@dataclass
class MarkdownConverterInput:
    """Input for the markdown converter agent."""
    
    asset_output: AssetProcessorOutput
    config: RuntimeConfig


@dataclass
class MarkdownConverterOutput:
    """Output from the markdown converter agent."""
    
    note: ObsidianNote
    output_path: Path


class MarkdownConverterAgent(BaseAgent[MarkdownConverterInput, MarkdownConverterOutput]):
    """
    Agent 3: Markdown Conversion and Note Generation
    
    Converts extracted PDF content into Obsidian-formatted markdown:
    - YAML frontmatter with document metadata
    - Proper heading hierarchy
    - Table formatting
    - Image link insertion at original positions
    - Auto-generated tags from content analysis
    """
    
    # Common stop words to exclude from tag generation
    STOP_WORDS = {
        "the", "a", "an", "and", "or", "but", "in", "on", "at", "to", "for",
        "of", "with", "by", "from", "as", "is", "was", "are", "were", "been",
        "be", "have", "has", "had", "do", "does", "did", "will", "would",
        "could", "should", "may", "might", "must", "shall", "can", "need",
        "it", "its", "this", "that", "these", "those", "there", "here",
        "what", "which", "who", "whom", "whose", "when", "where", "why", "how",
        "all", "each", "every", "both", "few", "more", "most", "other", "some",
        "such", "no", "not", "only", "own", "same", "than", "too", "very",
        "just", "also", "now", "then", "so", "if", "because", "while", "although",
    }
    
    def __init__(self):
        super().__init__(name="MarkdownConverter")
    
    async def process(self, input_data: MarkdownConverterInput) -> MarkdownConverterOutput:
        """
        Convert extracted document to Obsidian markdown note.
        
        Args:
            input_data: Contains asset processor output and configuration
            
        Returns:
            MarkdownConverterOutput with the generated note
        """
        asset_output = input_data.asset_output
        config = input_data.config
        document = asset_output.document
        processed_images = asset_output.processed_images
        
        # Build image lookup by reading order and page
        image_lookup = self._build_image_lookup(processed_images)
        
        self.logger.info(
            f"Converting to markdown: {document.metadata.title}",
            pages=len(document.pages),
            images_to_link=len(processed_images),
        )
        
        # Generate auto tags if enabled
        tags = []
        if config.processing.auto_generate_tags:
            tags = self._generate_tags(document, config.processing.max_auto_tags)
            self.logger.debug(f"Generated tags: {tags}")
        
        # Build frontmatter
        frontmatter = self._build_frontmatter(document, config, tags)
        
        # Convert content to markdown
        content_sections: list[str] = []
        
        # Add title if not in frontmatter
        if document.metadata.title:
            content_sections.append(f"# {document.metadata.title}\n")
        
        # Process each page
        for page in document.pages:
            page_content = self._convert_page_to_markdown(
                page=page,
                image_lookup=image_lookup,
                config=config,
            )
            if page_content.strip():
                content_sections.append(page_content)
        
        # Combine all content
        markdown_content = "\n".join(content_sections)
        
        # Clean up excessive whitespace
        markdown_content = self._clean_markdown(markdown_content)
        
        # Create note object
        note = ObsidianNote(
            source_document_id=document.id,
            title=document.metadata.title or document.source_path.stem,
            frontmatter=frontmatter,
            content=markdown_content,
            tags=tags,
            linked_images=processed_images,
            created_at=datetime.now(),
        )
        
        # Generate output path
        safe_filename = self._sanitize_filename(note.title)
        output_path = config.paths.output_notes_folder / f"{safe_filename}.md"
        
        # Handle filename conflicts
        if output_path.exists():
            counter = 1
            while output_path.exists():
                output_path = config.paths.output_notes_folder / f"{safe_filename}_{counter}.md"
                counter += 1
        
        # Write the note file
        full_content = self._render_full_note(note)
        output_path.write_text(full_content, encoding="utf-8")
        
        note.output_path = output_path
        
        # Update metrics
        self.metrics.items_processed = 1
        self.metrics.bytes_processed = len(full_content.encode("utf-8"))
        self.metrics.record_metric("content_length", len(markdown_content))
        self.metrics.record_metric("tag_count", len(tags))
        
        self.logger.info(
            f"Note saved: {output_path.name}",
            content_length=len(markdown_content),
            tags=len(tags),
        )
        
        return MarkdownConverterOutput(
            note=note,
            output_path=output_path,
        )
    
    def _build_image_lookup(
        self,
        processed_images: list[ProcessedImage],
    ) -> dict[tuple[int, int], ProcessedImage]:
        """Build lookup dictionary for images by page and reading order."""
        lookup = {}
        for img in processed_images:
            key = (img.page_number, img.reading_order)
            lookup[key] = img
        return lookup
    
    def _build_frontmatter(
        self,
        document: ExtractedDocument,
        config: RuntimeConfig,
        tags: list[str],
    ) -> dict[str, Any]:
        """Build YAML frontmatter dictionary."""
        frontmatter: dict[str, Any] = {}
        
        meta = document.metadata
        
        # Core metadata
        if meta.title:
            frontmatter["title"] = meta.title
        if meta.author:
            frontmatter["author"] = meta.author
        if meta.subject:
            frontmatter["description"] = meta.subject
        
        # Dates
        if meta.creation_date:
            frontmatter["created"] = meta.creation_date.strftime("%Y-%m-%d")
        
        frontmatter["converted"] = datetime.now().strftime("%Y-%m-%d %H:%M")
        
        # Source information
        if config.processing.add_source_link:
            frontmatter["source_file"] = document.source_path.name
            frontmatter["source_pages"] = meta.page_count
        
        # Tags
        if tags:
            frontmatter["tags"] = tags
        
        # Additional keywords from PDF
        if meta.keywords:
            existing_tags = set(frontmatter.get("tags", []))
            for kw in meta.keywords[:5]:  # Limit to 5
                clean_kw = self._sanitize_tag(kw)
                if clean_kw and clean_kw not in existing_tags:
                    if "tags" not in frontmatter:
                        frontmatter["tags"] = []
                    frontmatter["tags"].append(clean_kw)
        
        return frontmatter
    
    def _generate_tags(self, document: ExtractedDocument, max_tags: int) -> list[str]:
        """Auto-generate tags from document content."""
        # Collect all text content
        all_text = []
        for page in document.pages:
            for block in page.text_blocks:
                all_text.append(block.content)
        
        full_text = " ".join(all_text).lower()
        
        # Extract words
        words = re.findall(r'\b[a-z]{4,}\b', full_text)
        
        # Filter and count
        filtered_words = [
            w for w in words
            if w not in self.STOP_WORDS and not w.isdigit()
        ]
        
        word_counts = Counter(filtered_words)
        
        # Get most common as tags
        tags = []
        for word, count in word_counts.most_common(max_tags * 2):
            if len(tags) >= max_tags:
                break
            tag = self._sanitize_tag(word)
            if tag and tag not in tags:
                tags.append(tag)
        
        return tags
    
    def _sanitize_tag(self, tag: str) -> str:
        """Sanitize a string for use as an Obsidian tag."""
        # Remove special characters, keep alphanumeric and hyphens
        sanitized = re.sub(r'[^a-zA-Z0-9-]', '', tag.lower())
        return sanitized if len(sanitized) >= 3 else ""
    
    def _convert_page_to_markdown(
        self,
        page: PageContent,
        image_lookup: dict[tuple[int, int], ProcessedImage],
        config: RuntimeConfig,
    ) -> str:
        """Convert a single page to markdown."""
        sections: list[str] = []
        
        # Get all blocks sorted by reading order
        all_blocks = page.get_all_blocks_sorted()
        
        current_heading_level = 1
        in_list = False
        
        for block in all_blocks:
            if isinstance(block, TextBlock):
                md_text = self._convert_text_block(
                    block,
                    current_heading_level,
                    config.processing.max_heading_depth,
                )
                
                # Track list state
                if block.content_type == ContentType.LIST_ITEM:
                    in_list = True
                elif in_list:
                    sections.append("")  # End list with blank line
                    in_list = False
                
                # Track heading level
                if block.content_type == ContentType.HEADING:
                    current_heading_level = min(current_heading_level + 1, config.processing.max_heading_depth)
                
                sections.append(md_text)
                
            elif isinstance(block, ImageBlock):
                # Find processed image
                img_key = (page.page_number, block.reading_order)
                processed_img = image_lookup.get(img_key)
                
                if processed_img:
                    sections.append(f"\n{processed_img.obsidian_link}\n")
                
            elif isinstance(block, TableBlock):
                md_table = self._convert_table_block(block)
                sections.append(f"\n{md_table}\n")
        
        return "\n".join(sections)
    
    def _convert_text_block(
        self,
        block: TextBlock,
        current_level: int,
        max_depth: int,
    ) -> str:
        """Convert a text block to markdown."""
        content = block.content.strip()
        
        if not content:
            return ""
        
        if block.content_type == ContentType.HEADING:
            # Determine heading level based on font size
            level = 2  # Default to h2
            if block.font_size:
                if block.font_size >= 24:
                    level = 1
                elif block.font_size >= 18:
                    level = 2
                elif block.font_size >= 14:
                    level = 3
                else:
                    level = 4
            
            level = min(level, max_depth)
            return f"\n{'#' * level} {content}\n"
        
        elif block.content_type == ContentType.LIST_ITEM:
            # Clean up list markers
            cleaned = re.sub(r'^[•●○◦\-–—*]\s*', '', content)
            cleaned = re.sub(r'^\d+[.)]\s*', '', cleaned)
            return f"- {cleaned}"
        
        elif block.content_type == ContentType.BLOCKQUOTE:
            return f"> {content}"
        
        else:
            # Regular paragraph
            # Apply formatting if detected
            if block.is_bold and block.is_italic:
                return f"***{content}***"
            elif block.is_bold:
                return f"**{content}**"
            elif block.is_italic:
                return f"*{content}*"
            
            return content
    
    def _convert_table_block(self, table: TableBlock) -> str:
        """Convert a table block to markdown table."""
        if not table.rows:
            return ""
        
        lines = []
        
        # Header row
        header = table.rows[0]
        header_cells = [cell if cell else "" for cell in header]
        lines.append("| " + " | ".join(header_cells) + " |")
        
        # Separator
        lines.append("| " + " | ".join(["---"] * len(header)) + " |")
        
        # Data rows
        for row in table.rows[1:]:
            # Ensure row has same number of columns as header
            cells = list(row) + [""] * (len(header) - len(row))
            cells = cells[:len(header)]
            cells = [cell if cell else "" for cell in cells]
            lines.append("| " + " | ".join(cells) + " |")
        
        return "\n".join(lines)
    
    def _clean_markdown(self, content: str) -> str:
        """Clean up markdown content."""
        # Remove excessive blank lines (more than 2 consecutive)
        content = re.sub(r'\n{4,}', '\n\n\n', content)
        
        # Ensure headings have space before them
        content = re.sub(r'([^\n])\n(#{1,6} )', r'\1\n\n\2', content)
        
        # Fix list formatting
        content = re.sub(r'\n{3,}(- )', r'\n\n\1', content)
        
        return content.strip()
    
    def _render_full_note(self, note: ObsidianNote) -> str:
        """Render the complete note with frontmatter."""
        parts = []
        
        # YAML frontmatter
        if note.frontmatter:
            frontmatter_yaml = yaml.dump(
                note.frontmatter,
                default_flow_style=False,
                allow_unicode=True,
                sort_keys=False,
            )
            parts.append(f"---\n{frontmatter_yaml}---\n")
        
        # Main content
        parts.append(note.content)
        
        return "\n".join(parts)
    
    def _sanitize_filename(self, name: str) -> str:
        """Sanitize a string for use as a filename."""
        # Remove or replace invalid characters
        sanitized = re.sub(r'[<>:"/\\|?*]', '', name)
        sanitized = re.sub(r'\s+', '_', sanitized)
        sanitized = sanitized.strip('._')
        
        # Truncate if too long
        if len(sanitized) > 100:
            sanitized = sanitized[:100]
        
        # Ensure not empty
        if not sanitized:
            sanitized = "untitled"
        
        return sanitized
