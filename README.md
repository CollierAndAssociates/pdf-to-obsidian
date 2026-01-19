# PDF-to-Obsidian Agentic Converter

**Enterprise-grade multi-agent system for converting PDF documents to Obsidian-formatted markdown notes.**

[![Python 3.11+](https://img.shields.io/badge/python-3.11+-blue.svg)](https://www.python.org/downloads/)
[![License: Proprietary](https://img.shields.io/badge/License-Proprietary-red.svg)](LICENSE)

## Overview

This application provides a sophisticated, commercial-grade solution for batch converting PDF documents to Obsidian-compatible markdown notes. It uses a multi-agent architecture where each agent has a specialized responsibility:

| Agent | Responsibility |
|-------|----------------|
| **PDFExtractorAgent** | Reads all text and images from PDFs with positional information |
| **AssetProcessorAgent** | Processes and saves images to the Obsidian assets folder |
| **MarkdownConverterAgent** | Converts content to Obsidian note format with frontmatter and tags |

## Features

- **Multi-Agent Architecture**: Clean separation of concerns with specialized agents
- **WSL2/Windows Integration**: Automatic path conversion between Windows and WSL
- **Image Extraction**: Extracts and saves images with position-aware linking
- **Table Detection**: Automatic table detection and markdown conversion
- **Auto-Tagging**: Intelligent tag generation from document content
- **Obsidian Integration**: YAML frontmatter, wikilinks, and asset organization
- **Batch Processing**: Process entire folders of PDFs with progress tracking
- **Enterprise Logging**: Structured logging with Rich console output

## System Requirements

- **OS**: Windows 11 Pro with WSL2/Ubuntu (recommended) or native Linux
- **Python**: 3.11 or higher
- **Memory**: 4GB RAM minimum (8GB recommended for large PDFs)
- **Storage**: Sufficient space for extracted assets

## Installation

### 1. Clone or Copy the Project

```bash
# Copy to your WSL2 home directory
cd ~
# The project should be in ~/pdf-to-obsidian/
```

### 2. Create Virtual Environment

```bash
cd ~/pdf-to-obsidian

# Create virtual environment
python3 -m venv .venv

# Activate virtual environment
source .venv/bin/activate
```

### 3. Install Dependencies

```bash
# Install the package in editable mode
pip install -e .

# Or install dependencies directly
pip install pymupdf pdfplumber pillow pydantic pydantic-settings rich structlog typer python-dotenv aiofiles tenacity
```

### 4. Verify Installation

```bash
# Check system requirements
pdf2obsidian check

# Should show:
# ✅ Python 3.11.x
# ✅ PyMuPDF x.x.x
# ✅ Pillow x.x.x
# ✅ pdfplumber x.x.x
# ✅ Running in WSL2 environment
```

## Usage

### Interactive Mode (Recommended)

Simply run the command and follow the prompts:

```bash
pdf2obsidian
```

You will be prompted for four folder paths:

1. **Input folder**: Windows folder containing PDFs to process
2. **Processed folder**: Where processed PDFs will be moved
3. **Assets folder**: Where extracted images will be saved
4. **Notes folder**: Where Obsidian markdown notes will be created

Example paths:
```
1. Input folder: C:\Users\Andy\Documents\PDFs\ToProcess
2. Processed folder: C:\Users\Andy\Documents\PDFs\Processed
3. Assets folder: C:\Users\Andy\Obsidian\Vault\assets
4. Notes folder: C:\Users\Andy\Obsidian\Vault\notes
```

### Command-Line Mode

Provide paths directly via command-line options:

```bash
pdf2obsidian convert \
  --input "C:\Users\Andy\Documents\PDFs\ToProcess" \
  --processed "C:\Users\Andy\Documents\PDFs\Processed" \
  --assets "C:\Users\Andy\Obsidian\Vault\assets" \
  --notes "C:\Users\Andy\Obsidian\Vault\notes" \
  --dpi 150 \
  --format png \
  --wikilinks \
  --auto-tags
```

### Options

| Option | Default | Description |
|--------|---------|-------------|
| `--dpi` | 150 | Image extraction resolution (72-600) |
| `--format` | png | Image format (png, jpg, webp) |
| `--wikilinks` | true | Use Obsidian wikilinks for images |
| `--auto-tags` | true | Auto-generate tags from content |
| `--verbose` | false | Enable debug logging |

## Output Structure

After processing, your Obsidian vault will contain:

```
Obsidian Vault/
├── assets/
│   └── Document_Name/
│       ├── Document_Name_p001_i00_abc12345.png
│       ├── Document_Name_p001_i01_def67890.png
│       └── ...
└── notes/
    └── Document_Name.md
```

### Generated Markdown Note

```markdown
---
title: Document Title
author: Original Author
created: 2024-01-15
converted: 2024-01-20 14:30
source_file: original.pdf
source_pages: 25
tags:
  - technology
  - analysis
  - report
---

# Document Title

This is the extracted content with proper formatting...

![[assets/Document_Name/Document_Name_p001_i00_abc12345.png]]

More content continues here...

| Column 1 | Column 2 | Column 3 |
| --- | --- | --- |
| Data | Data | Data |
```

## Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                      Agent Orchestrator                          │
│  ┌─────────────┐    ┌─────────────┐    ┌─────────────────────┐ │
│  │   Agent 1   │───▶│   Agent 2   │───▶│      Agent 3        │ │
│  │  Extractor  │    │   Asset     │    │     Markdown        │ │
│  │             │    │  Processor  │    │     Converter       │ │
│  └─────────────┘    └─────────────┘    └─────────────────────┘ │
└─────────────────────────────────────────────────────────────────┘
        │                    │                      │
        ▼                    ▼                      ▼
   ┌─────────┐        ┌───────────┐          ┌───────────┐
   │   PDF   │        │  Images   │          │ Markdown  │
   │  Input  │        │  (PNG)    │          │  Notes    │
   └─────────┘        └───────────┘          └───────────┘
```

## Troubleshooting

### WSL Path Issues

If you see path errors, ensure you're using proper Windows paths:
- ✅ Correct: `C:\Users\Andy\Documents`
- ❌ Incorrect: `/mnt/c/Users/Andy/Documents`

The application automatically converts Windows paths to WSL paths.

### Permission Denied

Ensure the WSL user has write access to Windows folders:
```bash
# Check access
ls -la /mnt/c/Users/Andy/Documents/
```

### Missing Dependencies

```bash
# Reinstall all dependencies
pip install -e ".[dev]"
```

### Large PDF Processing

For very large PDFs (100+ pages), consider:
- Increasing available memory
- Processing in smaller batches
- Reducing image DPI

## Development

### Running Tests

```bash
# Install dev dependencies
pip install -e ".[dev]"

# Run tests
pytest tests/ -v

# Run with coverage
pytest tests/ --cov=pdf_to_obsidian
```

### Code Quality

```bash
# Format code
black src/

# Lint
ruff check src/

# Type checking
mypy src/
```

## License

Proprietary - Copyright (C) 2024 C Tech Solutions LLC. All rights reserved.

## Author

**Andrew S. Collier**  
Principal, C Tech Solutions LLC (dba Collier & Associates)  
AI/ML Engineer | Enterprise Transformation Consultant

---

*Built with the PARA™ Framework methodology*
