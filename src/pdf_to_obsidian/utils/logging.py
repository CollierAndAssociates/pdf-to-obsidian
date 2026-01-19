"""
Structured logging configuration with Rich console output.

Provides enterprise-grade logging with contextual information,
structured output, and optional JSON formatting for log aggregation.

Copyright (C) 2024 C Tech Solutions LLC. All rights reserved.
"""

from __future__ import annotations

import logging
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

import structlog
from rich.console import Console
from rich.logging import RichHandler
from rich.progress import (
    BarColumn,
    MofNCompleteColumn,
    Progress,
    SpinnerColumn,
    TaskProgressColumn,
    TextColumn,
    TimeElapsedColumn,
    TimeRemainingColumn,
)
from rich.theme import Theme

# Custom theme for console output
CUSTOM_THEME = Theme({
    "info": "cyan",
    "warning": "yellow",
    "error": "bold red",
    "success": "bold green",
    "agent": "bold magenta",
    "path": "blue underline",
    "metric": "bold cyan",
})

# Global console instance
console = Console(theme=CUSTOM_THEME)


def configure_logging(
    level: str = "INFO",
    json_format: bool = False,
    log_file: Path | None = None,
) -> structlog.stdlib.BoundLogger:
    """
    Configure structured logging for the application.
    
    Args:
        level: Logging level (DEBUG, INFO, WARNING, ERROR, CRITICAL)
        json_format: If True, output logs in JSON format
        log_file: Optional file path for log output
    
    Returns:
        Configured structlog logger
    """
    # Determine processors based on output format
    shared_processors: list[structlog.types.Processor] = [
        structlog.contextvars.merge_contextvars,
        structlog.stdlib.add_log_level,
        structlog.stdlib.add_logger_name,
        structlog.stdlib.PositionalArgumentsFormatter(),
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.processors.StackInfoRenderer(),
        structlog.processors.UnicodeDecoder(),
    ]
    
    if json_format:
        # JSON output for log aggregation systems
        shared_processors.append(structlog.processors.format_exc_info)
        shared_processors.append(structlog.processors.JSONRenderer())
        
        handler = logging.StreamHandler(sys.stdout)
        handler.setFormatter(logging.Formatter("%(message)s"))
    else:
        # Rich console output for development
        shared_processors.append(structlog.dev.ConsoleRenderer(
            colors=True,
            exception_formatter=structlog.dev.plain_traceback,
        ))
        
        handler = RichHandler(
            console=console,
            show_time=True,
            show_path=False,
            rich_tracebacks=True,
            tracebacks_show_locals=True,
        )
    
    # Configure structlog
    structlog.configure(
        processors=shared_processors,
        wrapper_class=structlog.stdlib.BoundLogger,
        context_class=dict,
        logger_factory=structlog.stdlib.LoggerFactory(),
        cache_logger_on_first_use=True,
    )
    
    # Configure stdlib logging
    logging.basicConfig(
        format="%(message)s",
        level=getattr(logging, level.upper()),
        handlers=[handler],
        force=True,
    )
    
    # Add file handler if specified
    if log_file:
        file_handler = logging.FileHandler(log_file, encoding="utf-8")
        file_handler.setFormatter(
            logging.Formatter("%(asctime)s - %(name)s - %(levelname)s - %(message)s")
        )
        logging.getLogger().addHandler(file_handler)
    
    return structlog.get_logger()


def get_logger(name: str | None = None) -> structlog.stdlib.BoundLogger:
    """Get a logger instance with optional name."""
    return structlog.get_logger(name)


class AgentLogger:
    """
    Specialized logger for agent operations with contextual binding.
    
    Provides consistent logging patterns for multi-agent workflows.
    """
    
    def __init__(self, agent_name: str, agent_id: str | None = None):
        self.agent_name = agent_name
        self.agent_id = agent_id
        self._logger = get_logger(agent_name).bind(
            agent=agent_name,
            agent_id=agent_id,
        )
    
    def info(self, message: str, **kwargs: Any) -> None:
        """Log info message with agent context."""
        self._logger.info(message, **kwargs)
    
    def debug(self, message: str, **kwargs: Any) -> None:
        """Log debug message with agent context."""
        self._logger.debug(message, **kwargs)
    
    def warning(self, message: str, **kwargs: Any) -> None:
        """Log warning message with agent context."""
        self._logger.warning(message, **kwargs)
    
    def error(self, message: str, **kwargs: Any) -> None:
        """Log error message with agent context."""
        self._logger.error(message, **kwargs)
    
    def task_start(self, task: str, **kwargs: Any) -> None:
        """Log task start with structured context."""
        self._logger.info(f"Starting: {task}", task=task, status="started", **kwargs)
    
    def task_complete(self, task: str, duration_ms: float | None = None, **kwargs: Any) -> None:
        """Log task completion with optional duration."""
        extra = {"task": task, "status": "completed"}
        if duration_ms is not None:
            extra["duration_ms"] = round(duration_ms, 2)
        self._logger.info(f"Completed: {task}", **extra, **kwargs)
    
    def task_failed(self, task: str, error: str, **kwargs: Any) -> None:
        """Log task failure with error details."""
        self._logger.error(f"Failed: {task}", task=task, status="failed", error=error, **kwargs)
    
    def metric(self, name: str, value: float | int, unit: str = "", **kwargs: Any) -> None:
        """Log a metric value."""
        self._logger.info(f"Metric: {name}={value}{unit}", metric_name=name, metric_value=value, **kwargs)


def create_progress_bar(description: str = "Processing") -> Progress:
    """
    Create a Rich progress bar for batch operations.
    
    Returns:
        Configured Progress instance
    """
    return Progress(
        SpinnerColumn(),
        TextColumn("[bold blue]{task.description}"),
        BarColumn(bar_width=40),
        TaskProgressColumn(),
        MofNCompleteColumn(),
        TimeElapsedColumn(),
        TimeRemainingColumn(),
        console=console,
        transient=False,
    )


def print_banner() -> None:
    """Print application banner."""
    banner = """
╔═══════════════════════════════════════════════════════════════════╗
║                 PDF-to-Obsidian Agentic Converter                 ║
║                    Enterprise Edition v1.0.0                      ║
║                  © 2024 C Tech Solutions LLC                      ║
╚═══════════════════════════════════════════════════════════════════╝
"""
    console.print(banner, style="bold cyan")


def print_config_summary(
    input_folder: Path,
    processed_folder: Path,
    assets_folder: Path,
    notes_folder: Path,
    pdf_count: int,
) -> None:
    """Print configuration summary before processing."""
    from rich.panel import Panel
    from rich.table import Table
    
    table = Table(show_header=False, box=None, padding=(0, 2))
    table.add_column("Label", style="bold")
    table.add_column("Value", style="path")
    
    table.add_row("Input PDFs:", str(input_folder))
    table.add_row("Processed Output:", str(processed_folder))
    table.add_row("Assets Output:", str(assets_folder))
    table.add_row("Notes Output:", str(notes_folder))
    table.add_row("PDFs to Process:", f"[metric]{pdf_count}[/metric]")
    
    panel = Panel(table, title="[bold]Configuration Summary[/bold]", border_style="cyan")
    console.print(panel)


def print_agent_status(agent_name: str, status: str, detail: str = "") -> None:
    """Print agent status update."""
    status_styles = {
        "starting": "yellow",
        "processing": "cyan",
        "completed": "green",
        "failed": "red",
    }
    style = status_styles.get(status.lower(), "white")
    
    msg = f"[agent]{agent_name}[/agent] → [{style}]{status.upper()}[/{style}]"
    if detail:
        msg += f" | {detail}"
    console.print(msg)


def print_summary_stats(
    total_pdfs: int,
    successful: int,
    failed: int,
    total_images: int,
    total_notes: int,
    duration_seconds: float,
) -> None:
    """Print final processing summary statistics."""
    from rich.panel import Panel
    from rich.table import Table
    
    table = Table(show_header=False, box=None, padding=(0, 2))
    table.add_column("Metric", style="bold")
    table.add_column("Value", style="metric")
    
    table.add_row("Total PDFs Processed:", str(total_pdfs))
    table.add_row("Successful:", f"[green]{successful}[/green]")
    table.add_row("Failed:", f"[red]{failed}[/red]" if failed > 0 else "0")
    table.add_row("Images Extracted:", str(total_images))
    table.add_row("Notes Created:", str(total_notes))
    table.add_row("Total Duration:", f"{duration_seconds:.1f}s")
    table.add_row("Avg Time/PDF:", f"{duration_seconds/max(total_pdfs, 1):.2f}s")
    
    panel = Panel(table, title="[bold]Processing Summary[/bold]", border_style="green")
    console.print(panel)
