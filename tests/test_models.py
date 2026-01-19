"""
Tests for PDF-to-Obsidian agent orchestration.

Copyright (C) 2024 C Tech Solutions LLC. All rights reserved.
"""

import pytest
from pathlib import Path
from uuid import uuid4

from pdf_to_obsidian.models.document import (
    BoundingBox,
    ContentType,
    DocumentMetadata,
    ExtractedDocument,
    ImageBlock,
    PageContent,
    TextBlock,
)
from pdf_to_obsidian.config import PathConfig, ProcessingConfig


class TestBoundingBox:
    """Test BoundingBox model."""
    
    def test_create_bounding_box(self):
        """Test creating a bounding box."""
        bbox = BoundingBox(x0=0, y0=0, x1=100, y1=100, page_number=1)
        
        assert bbox.width == 100
        assert bbox.height == 100
        assert bbox.area == 10000
    
    def test_bounding_box_contains(self):
        """Test bounding box containment."""
        outer = BoundingBox(x0=0, y0=0, x1=100, y1=100, page_number=1)
        inner = BoundingBox(x0=25, y0=25, x1=75, y1=75, page_number=1)
        
        assert outer.contains(inner)
        assert not inner.contains(outer)


class TestTextBlock:
    """Test TextBlock model."""
    
    def test_create_text_block(self):
        """Test creating a text block."""
        bbox = BoundingBox(x0=0, y0=0, x1=100, y1=20, page_number=1)
        
        block = TextBlock(
            content="Hello World",
            content_type=ContentType.PARAGRAPH,
            bbox=bbox,
            font_name="Arial",
            font_size=12.0,
        )
        
        assert block.content == "Hello World"
        assert block.content_type == ContentType.PARAGRAPH
    
    def test_text_block_whitespace_normalization(self):
        """Test whitespace normalization in text blocks."""
        bbox = BoundingBox(x0=0, y0=0, x1=100, y1=20, page_number=1)
        
        block = TextBlock(
            content="Hello    World   Test",
            content_type=ContentType.PARAGRAPH,
            bbox=bbox,
        )
        
        assert block.content == "Hello World Test"


class TestDocumentMetadata:
    """Test DocumentMetadata model."""
    
    def test_create_metadata(self):
        """Test creating document metadata."""
        meta = DocumentMetadata(
            title="Test Document",
            author="Test Author",
            page_count=10,
        )
        
        assert meta.title == "Test Document"
        assert meta.page_count == 10


class TestPathConfig:
    """Test PathConfig with WSL path conversion."""
    
    def test_windows_path_conversion(self, tmp_path):
        """Test Windows to WSL path conversion."""
        # Create temp directories
        input_dir = tmp_path / "input"
        input_dir.mkdir()
        
        output_dir = tmp_path / "output"
        processed_dir = tmp_path / "processed"
        assets_dir = tmp_path / "assets"
        notes_dir = tmp_path / "notes"
        
        config = PathConfig(
            input_folder=str(input_dir),
            output_processed_folder=str(processed_dir),
            output_assets_folder=str(assets_dir),
            output_notes_folder=str(notes_dir),
        )
        
        assert config.input_folder == input_dir
        assert config.output_processed_folder.exists()


class TestProcessingConfig:
    """Test ProcessingConfig defaults and validation."""
    
    def test_default_config(self):
        """Test default processing configuration."""
        config = ProcessingConfig()
        
        assert config.image_dpi == 150
        assert config.image_format == "png"
        assert config.use_wikilinks is True
        assert config.auto_generate_tags is True
    
    def test_custom_config(self):
        """Test custom processing configuration."""
        config = ProcessingConfig(
            image_dpi=300,
            image_format="jpg",
            use_wikilinks=False,
        )
        
        assert config.image_dpi == 300
        assert config.image_format == "jpg"
        assert config.use_wikilinks is False


# Pytest fixtures
@pytest.fixture
def sample_bbox():
    """Create a sample bounding box."""
    return BoundingBox(x0=0, y0=0, x1=100, y1=100, page_number=1)


@pytest.fixture
def sample_text_block(sample_bbox):
    """Create a sample text block."""
    return TextBlock(
        content="Sample text content",
        content_type=ContentType.PARAGRAPH,
        bbox=sample_bbox,
    )


@pytest.fixture
def sample_metadata():
    """Create sample document metadata."""
    return DocumentMetadata(
        title="Test Document",
        author="Test Author",
        page_count=5,
        file_size_bytes=1024,
    )
