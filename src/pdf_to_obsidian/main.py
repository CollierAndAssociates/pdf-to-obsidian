"""
PDF-to-Obsidian CLI Application

Enterprise-grade command-line interface for the multi-agent PDF to Obsidian
markdown converter. Prompts for four folder paths and orchestrates the
complete processing pipeline.

Usage:
    pdf2obsidian          # Interactive mode with prompts
    pdf2obsidian --help   # Show help

Copyright (C) 2024 C Tech Solutions LLC. All rights reserved.
"""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path
from typing import Optional

import typer
from rich.prompt import Confirm, Prompt

from .agents.orchestrator import AgentOrchestrator
from .config import PathConfig, ProcessingConfig, RuntimeConfig, is_running_in_wsl
from .utils.logging import (
    configure_logging,
    console,
    print_banner,
    print_config_summary,
)

# Create Typer app
app = typer.Typer(
    name="pdf2obsidian",
    help="Convert PDF documents to Obsidian-formatted markdown notes with image extraction.",
    add_completion=False,
    rich_markup_mode="rich",
)


def prompt_for_folder(
    prompt_text: str,
    must_exist: bool = False,
    default: str | None = None,
) -> str:
    """
    Prompt user for a folder path with validation.
    
    Args:
        prompt_text: Text to display in prompt
        must_exist: If True, validate that folder exists
        default: Optional default value
        
    Returns:
        Validated folder path string
    """
    while True:
        if default:
            path_str = Prompt.ask(prompt_text, default=default)
        else:
            path_str = Prompt.ask(prompt_text)
        
        path_str = path_str.strip().strip('"').strip("'")
        
        if not path_str:
            console.print("[red]Path cannot be empty. Please try again.[/red]")
            continue
        
        if must_exist:
            # Convert Windows path to WSL if needed
            test_path = PathConfig.model_validate({"input_folder": path_str, "output_processed_folder": ".", "output_assets_folder": ".", "output_notes_folder": "."}).input_folder
            if not test_path.exists():
                console.print(f"[red]Folder does not exist: {path_str}[/red]")
                console.print("[yellow]Please enter a valid path.[/yellow]")
                continue
        
        return path_str


def validate_configuration(config: RuntimeConfig) -> bool:
    """
    Validate the configuration before processing.
    
    Returns:
        True if configuration is valid
    """
    # Check for PDFs in input folder
    pdf_count = len(AgentOrchestrator.discover_pdfs(config.paths.input_folder))
    
    if pdf_count == 0:
        console.print(f"[red]No PDF files found in: {config.paths.input_folder}[/red]")
        return False
    
    # Check write permissions on output folders
    for folder_name, folder_path in [
        ("Processed Output", config.paths.output_processed_folder),
        ("Assets Output", config.paths.output_assets_folder),
        ("Notes Output", config.paths.output_notes_folder),
    ]:
        try:
            test_file = folder_path / ".write_test"
            test_file.touch()
            test_file.unlink()
        except PermissionError:
            console.print(f"[red]No write permission for {folder_name}: {folder_path}[/red]")
            return False
    
    return True


@app.command()
def convert(
    input_folder: Optional[str] = typer.Option(
        None, "--input", "-i",
        help="Windows folder containing PDFs to process"
    ),
    processed_folder: Optional[str] = typer.Option(
        None, "--processed", "-p",
        help="Windows folder for storing processed PDF files"
    ),
    assets_folder: Optional[str] = typer.Option(
        None, "--assets", "-a",
        help="Windows folder for storing extracted images (Obsidian assets)"
    ),
    notes_folder: Optional[str] = typer.Option(
        None, "--notes", "-n",
        help="Windows folder for storing Obsidian markdown notes"
    ),
    image_dpi: int = typer.Option(
        150, "--dpi",
        help="DPI for image extraction (72-600)",
        min=72, max=600
    ),
    image_format: str = typer.Option(
        "png", "--format", "-f",
        help="Image output format (png, jpg, webp)"
    ),
    use_wikilinks: bool = typer.Option(
        True, "--wikilinks/--markdown-links",
        help="Use Obsidian wikilinks (![[image]]) or standard markdown"
    ),
    auto_tags: bool = typer.Option(
        True, "--auto-tags/--no-auto-tags",
        help="Auto-generate tags from content"
    ),
    verbose: bool = typer.Option(
        False, "--verbose", "-v",
        help="Enable verbose/debug logging"
    ),
):
    """
    Convert PDF documents to Obsidian-formatted markdown notes.
    
    Processes all PDF files from the input folder, extracts images to the
    assets folder, and generates markdown notes in the notes folder.
    Processed PDFs are moved to the processed folder.
    """
    # Print banner
    print_banner()
    
    # Configure logging
    log_level = "DEBUG" if verbose else "INFO"
    configure_logging(level=log_level)
    
    # Check WSL environment
    if is_running_in_wsl():
        console.print("[dim]Running in WSL2 environment - Windows paths will be converted automatically[/dim]\n")
    
    # Interactive prompts if paths not provided
    console.print("[bold cyan]📁 Configure Folder Paths[/bold cyan]\n")
    console.print("[dim]Enter Windows paths (e.g., C:\\Users\\Name\\Documents\\PDFs)[/dim]")
    console.print("[dim]Paths will be automatically converted for WSL2 access[/dim]\n")
    
    if not input_folder:
        input_folder = prompt_for_folder(
            "[bold]1. Input folder[/bold] (contains PDFs to process)",
            must_exist=True
        )
    
    if not processed_folder:
        processed_folder = prompt_for_folder(
            "[bold]2. Processed folder[/bold] (for processed PDF files)",
            must_exist=False
        )
    
    if not assets_folder:
        assets_folder = prompt_for_folder(
            "[bold]3. Assets folder[/bold] (for extracted images)",
            must_exist=False
        )
    
    if not notes_folder:
        notes_folder = prompt_for_folder(
            "[bold]4. Notes folder[/bold] (for Obsidian markdown files)",
            must_exist=False
        )
    
    console.print()
    
    # Build configuration
    try:
        processing_config = ProcessingConfig(
            image_dpi=image_dpi,
            image_format=image_format.lower(),
            use_wikilinks=use_wikilinks,
            auto_generate_tags=auto_tags,
        )
        
        config = RuntimeConfig.from_interactive_prompts(
            input_folder=input_folder,
            processed_folder=processed_folder,
            assets_folder=assets_folder,
            notes_folder=notes_folder,
            processing=processing_config.model_dump(),
        )
        
    except Exception as e:
        console.print(f"[red]Configuration error: {e}[/red]")
        raise typer.Exit(1)
    
    # Discover PDFs
    pdf_files = AgentOrchestrator.discover_pdfs(config.paths.input_folder)
    
    # Print configuration summary
    print_config_summary(
        input_folder=config.paths.input_folder,
        processed_folder=config.paths.output_processed_folder,
        assets_folder=config.paths.output_assets_folder,
        notes_folder=config.paths.output_notes_folder,
        pdf_count=len(pdf_files),
    )
    
    # Validate configuration
    if not validate_configuration(config):
        raise typer.Exit(1)
    
    # Confirm before processing
    console.print()
    if not Confirm.ask(f"[bold]Process {len(pdf_files)} PDF files?[/bold]", default=True):
        console.print("[yellow]Operation cancelled.[/yellow]")
        raise typer.Exit(0)
    
    console.print()
    
    # Run the processing pipeline
    try:
        orchestrator = AgentOrchestrator(config)
        result = asyncio.run(orchestrator.process_batch(pdf_files))
        
        # Exit with appropriate code
        if result.failed > 0:
            raise typer.Exit(1)
        
    except KeyboardInterrupt:
        console.print("\n[yellow]Processing interrupted by user.[/yellow]")
        raise typer.Exit(130)
    
    except Exception as e:
        console.print(f"\n[red]Fatal error: {e}[/red]")
        raise typer.Exit(1)


@app.command()
def version():
    """Show version information."""
    from . import __version__
    console.print(f"PDF-to-Obsidian Converter v{__version__}")
    console.print("Copyright (C) 2024 C Tech Solutions LLC")


@app.command()
def check():
    """Check system requirements and dependencies."""
    console.print("[bold]Checking system requirements...[/bold]\n")
    
    checks_passed = True
    
    # Check Python version
    py_version = sys.version_info
    if py_version >= (3, 11):
        console.print(f"✅ Python {py_version.major}.{py_version.minor}.{py_version.micro}")
    else:
        console.print(f"❌ Python {py_version.major}.{py_version.minor} (requires 3.11+)")
        checks_passed = False
    
    # Check PyMuPDF
    try:
        import fitz
        console.print(f"✅ PyMuPDF {fitz.version[0]}")
    except ImportError:
        console.print("❌ PyMuPDF not installed")
        checks_passed = False
    
    # Check Pillow
    try:
        from PIL import Image
        console.print(f"✅ Pillow {Image.__version__}")
    except ImportError:
        console.print("❌ Pillow not installed")
        checks_passed = False
    
    # Check pdfplumber
    try:
        import pdfplumber
        console.print(f"✅ pdfplumber {pdfplumber.__version__}")
    except ImportError:
        console.print("❌ pdfplumber not installed")
        checks_passed = False
    
    # Check WSL environment
    console.print()
    if is_running_in_wsl():
        console.print("✅ Running in WSL2 environment")
        console.print("  Windows paths will be automatically converted")
    else:
        console.print("⚠️  Not running in WSL2")
        console.print("  Windows path conversion may not work")
    
    console.print()
    
    if checks_passed:
        console.print("[green]All requirements satisfied![/green]")
    else:
        console.print("[red]Some requirements are missing.[/red]")
        console.print("Run: pip install -e . to install dependencies")


def main():
    """Entry point for the CLI application."""
    app()


if __name__ == "__main__":
    main()
