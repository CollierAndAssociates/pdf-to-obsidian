"""
Asset Processor Agent - Agent 2 in the processing pipeline.

Responsible for:
- Processing all extracted images from the document
- Saving images to the designated Obsidian assets folder
- Generating Obsidian-compatible links for each image
- Organizing assets with consistent naming conventions

Copyright (C) 2024 C Tech Solutions LLC. All rights reserved.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
from typing import Any

from PIL import Image

from ..config import RuntimeConfig
from ..models.document import (
    ExtractedDocument,
    ImageBlock,
    ProcessedImage,
)
from .base import BaseAgent
from .extractor import ExtractorOutput


@dataclass
class AssetProcessorInput:
    """Input for the asset processor agent."""
    
    extractor_output: ExtractorOutput
    config: RuntimeConfig


@dataclass
class AssetProcessorOutput:
    """Output from the asset processor agent."""
    
    document: ExtractedDocument
    processed_images: list[ProcessedImage]
    assets_folder: Path
    document_assets_subfolder: Path


class AssetProcessorAgent(BaseAgent[AssetProcessorInput, AssetProcessorOutput]):
    """
    Agent 2: Asset Processing and Storage
    
    Processes all images extracted from the PDF:
    - Validates and optimizes images
    - Generates unique, descriptive filenames
    - Saves to the Obsidian assets folder
    - Creates Obsidian-compatible link syntax
    
    Supports both wikilink and standard markdown link formats.
    """
    
    def __init__(self):
        super().__init__(name="AssetProcessor")
        self._supported_formats = {"png", "jpg", "jpeg", "webp", "gif"}
    
    async def process(self, input_data: AssetProcessorInput) -> AssetProcessorOutput:
        """
        Process and save all images from the extracted document.
        
        Args:
            input_data: Contains extracted document and configuration
            
        Returns:
            AssetProcessorOutput with processed image references
        """
        extractor_output = input_data.extractor_output
        config = input_data.config
        document = extractor_output.document
        
        # Create document-specific subfolder in assets
        doc_name = self._sanitize_filename(document.metadata.title or document.source_path.stem)
        assets_subfolder = config.paths.output_assets_folder / doc_name
        assets_subfolder.mkdir(parents=True, exist_ok=True)
        
        self.logger.info(
            f"Processing assets for: {doc_name}",
            total_images=document.total_images,
            assets_folder=str(assets_subfolder),
        )
        
        processed_images: list[ProcessedImage] = []
        images_saved = 0
        images_failed = 0
        
        # Process images from all pages
        for page in document.pages:
            for image_block in page.image_blocks:
                try:
                    processed = await self._process_image(
                        image_block=image_block,
                        document_name=doc_name,
                        assets_folder=assets_subfolder,
                        config=config,
                    )
                    processed_images.append(processed)
                    images_saved += 1
                    
                except Exception as e:
                    self.logger.warning(
                        f"Failed to process image on page {image_block.bbox.page_number}: {e}"
                    )
                    images_failed += 1
        
        # Update metrics
        self.metrics.items_processed = images_saved
        self.metrics.items_failed = images_failed
        self.metrics.record_metric("total_bytes_saved", self._calculate_total_size(processed_images))
        
        self.logger.info(
            f"Asset processing complete",
            saved=images_saved,
            failed=images_failed,
        )
        
        return AssetProcessorOutput(
            document=document,
            processed_images=processed_images,
            assets_folder=config.paths.output_assets_folder,
            document_assets_subfolder=assets_subfolder,
        )
    
    async def _process_image(
        self,
        image_block: ImageBlock,
        document_name: str,
        assets_folder: Path,
        config: RuntimeConfig,
    ) -> ProcessedImage:
        """Process a single image and save to assets folder."""
        # Generate filename
        filename = self._generate_filename(image_block, document_name, config.processing.image_format)
        save_path = assets_folder / filename
        
        # Load and process image
        img = Image.open(BytesIO(image_block.image_data))
        
        # Convert to RGB if necessary (for JPEG output)
        if config.processing.image_format.lower() in ("jpg", "jpeg"):
            if img.mode in ("RGBA", "P"):
                img = img.convert("RGB")
        
        # Optimize and save
        output_format = config.processing.image_format.upper()
        if output_format == "JPG":
            output_format = "JPEG"
        
        save_kwargs: dict[str, Any] = {}
        if output_format == "JPEG":
            save_kwargs["quality"] = 85
            save_kwargs["optimize"] = True
        elif output_format == "PNG":
            save_kwargs["optimize"] = True
        elif output_format == "WEBP":
            save_kwargs["quality"] = 85
        
        img.save(str(save_path), format=output_format, **save_kwargs)
        
        # Generate Obsidian link
        obsidian_link = self._generate_obsidian_link(
            filename=filename,
            document_name=document_name,
            assets_subfolder_name=config.processing.assets_subfolder_name,
            use_wikilinks=config.processing.use_wikilinks,
            alt_text=image_block.alt_text,
        )
        
        self.logger.debug(
            f"Saved image: {filename}",
            size=save_path.stat().st_size,
            dimensions=f"{img.width}x{img.height}",
        )
        
        return ProcessedImage(
            original_id=image_block.id,
            saved_path=save_path,
            obsidian_link=obsidian_link,
            page_number=image_block.bbox.page_number,
            reading_order=image_block.reading_order,
        )
    
    def _generate_filename(
        self,
        image_block: ImageBlock,
        document_name: str,
        output_format: str,
    ) -> str:
        """Generate a unique, descriptive filename for the image."""
        # Create a hash from image data for uniqueness
        content_hash = hashlib.md5(image_block.image_data).hexdigest()[:8]
        
        # Build filename components
        page_num = f"p{image_block.bbox.page_number:03d}"
        order = f"i{image_block.reading_order:02d}"
        
        # Sanitize document name for filename
        safe_doc_name = self._sanitize_filename(document_name)[:30]
        
        filename = f"{safe_doc_name}_{page_num}_{order}_{content_hash}.{output_format}"
        
        return filename
    
    def _generate_obsidian_link(
        self,
        filename: str,
        document_name: str,
        assets_subfolder_name: str,
        use_wikilinks: bool,
        alt_text: str | None = None,
    ) -> str:
        """Generate Obsidian-compatible image link."""
        # Build relative path from notes folder to assets
        # Assumes assets are in: vault/assets/document_name/image.png
        # And notes are in: vault/notes/document_name.md
        relative_path = f"{assets_subfolder_name}/{document_name}/{filename}"
        
        alt = alt_text or filename.rsplit(".", 1)[0]
        
        if use_wikilinks:
            # Obsidian wikilink syntax
            return f"![[{relative_path}]]"
        else:
            # Standard markdown syntax
            return f"![{alt}]({relative_path})"
    
    def _sanitize_filename(self, name: str) -> str:
        """Sanitize a string for use as a filename."""
        # Remove or replace invalid characters
        sanitized = re.sub(r'[<>:"/\\|?*]', '', name)
        sanitized = re.sub(r'\s+', '_', sanitized)
        sanitized = sanitized.strip('._')
        
        # Ensure not empty
        if not sanitized:
            sanitized = "document"
        
        return sanitized
    
    def _calculate_total_size(self, processed_images: list[ProcessedImage]) -> int:
        """Calculate total size of all saved images."""
        total = 0
        for img in processed_images:
            if img.saved_path.exists():
                total += img.saved_path.stat().st_size
        return total
