"""
Configuration management for PDF-to-Obsidian converter.

Handles environment variables, WSL2/Windows path conversion, and runtime settings.
Supports both interactive prompts and configuration files.

Copyright (C) 2024 C Tech Solutions LLC. All rights reserved.
"""

from __future__ import annotations

import os
import re
from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import Annotated

from pydantic import BaseModel, Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class PathConfig(BaseModel):
    """Configuration for folder paths with WSL2 support."""
    
    input_folder: Path = Field(..., description="Windows folder containing PDFs to process")
    output_processed_folder: Path = Field(..., description="Windows folder for processed PDFs")
    output_assets_folder: Path = Field(..., description="Windows folder for extracted images")
    output_notes_folder: Path = Field(..., description="Windows folder for Obsidian notes")
    
    @field_validator(
        "input_folder",
        "output_processed_folder",
        "output_assets_folder",
        "output_notes_folder",
        mode="before"
    )
    @classmethod
    def convert_windows_to_wsl_path(cls, v: str | Path) -> Path:
        """Convert Windows paths to WSL2-compatible paths."""
        if v is None:
            return v
        
        path_str = str(v).strip()
        
        # Handle Windows-style paths (C:\Users\... or C:/Users/...)
        windows_path_pattern = r'^([A-Za-z]):[/\\](.*)$'
        match = re.match(windows_path_pattern, path_str)
        
        if match:
            drive_letter = match.group(1).lower()
            remaining_path = match.group(2).replace('\\', '/')
            wsl_path = f"/mnt/{drive_letter}/{remaining_path}"
            return Path(wsl_path)
        
        # Handle UNC paths (\\server\share\...)
        if path_str.startswith('\\\\') or path_str.startswith('//'):
            # UNC paths need special handling - convert to /mnt/
            unc_path = path_str.replace('\\', '/').lstrip('/')
            return Path(f"/mnt/{unc_path}")
        
        # Already a POSIX path
        return Path(path_str)
    
    @model_validator(mode="after")
    def validate_paths_exist_or_create(self) -> "PathConfig":
        """Validate input folder exists and create output folders if needed."""
        # Input folder must exist
        if not self.input_folder.exists():
            raise ValueError(f"Input folder does not exist: {self.input_folder}")
        
        if not self.input_folder.is_dir():
            raise ValueError(f"Input path is not a directory: {self.input_folder}")
        
        # Create output folders if they don't exist
        for folder_attr in ["output_processed_folder", "output_assets_folder", "output_notes_folder"]:
            folder_path: Path = getattr(self, folder_attr)
            if not folder_path.exists():
                folder_path.mkdir(parents=True, exist_ok=True)
        
        return self
    
    def get_wsl_to_windows_path(self, wsl_path: Path) -> str:
        """Convert a WSL path back to Windows path format for display."""
        path_str = str(wsl_path)
        
        # Match /mnt/{drive}/ pattern
        mnt_pattern = r'^/mnt/([a-z])/(.*)$'
        match = re.match(mnt_pattern, path_str)
        
        if match:
            drive_letter = match.group(1).upper()
            remaining = match.group(2).replace('/', '\\')
            return f"{drive_letter}:\\{remaining}"
        
        return path_str


class ProcessingConfig(BaseModel):
    """Configuration for PDF processing behavior."""
    
    image_dpi: int = Field(default=150, ge=72, le=600, description="DPI for image extraction")
    image_format: str = Field(default="png", pattern=r"^(png|jpg|jpeg|webp)$")
    min_image_size_px: int = Field(default=50, ge=10, description="Minimum image dimension")
    extract_tables: bool = Field(default=True, description="Extract tables as markdown")
    preserve_layout: bool = Field(default=True, description="Attempt to preserve document layout")
    generate_toc: bool = Field(default=True, description="Generate table of contents")
    max_heading_depth: int = Field(default=3, ge=1, le=6, description="Maximum heading level")
    
    # Obsidian-specific settings
    use_wikilinks: bool = Field(default=True, description="Use [[wikilink]] syntax for images")
    assets_subfolder_name: str = Field(default="assets", description="Subfolder name in Obsidian")
    add_source_link: bool = Field(default=True, description="Add link to source PDF in frontmatter")
    auto_generate_tags: bool = Field(default=True, description="Auto-generate tags from content")
    max_auto_tags: int = Field(default=5, ge=1, le=20, description="Maximum auto-generated tags")


class LoggingConfig(BaseModel):
    """Logging configuration."""
    
    level: str = Field(default="INFO", pattern=r"^(DEBUG|INFO|WARNING|ERROR|CRITICAL)$")
    json_format: bool = Field(default=False, description="Output logs in JSON format")
    log_file: Path | None = Field(default=None, description="Optional log file path")
    show_progress: bool = Field(default=True, description="Show progress bars in CLI")


class AppSettings(BaseSettings):
    """Main application settings loaded from environment or .env file."""
    
    model_config = SettingsConfigDict(
        env_prefix="PDF2OBS_",
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )
    
    # Application metadata
    app_name: str = Field(default="PDF-to-Obsidian Converter")
    version: str = Field(default="1.0.0")
    
    # Processing defaults
    default_image_dpi: int = Field(default=150)
    default_image_format: str = Field(default="png")
    
    # Concurrency
    max_workers: int = Field(default=4, ge=1, le=16)
    
    # Logging
    log_level: str = Field(default="INFO")
    
    @classmethod
    def get_instance(cls) -> "AppSettings":
        """Get singleton instance of settings."""
        if not hasattr(cls, "_instance"):
            cls._instance = cls()
        return cls._instance


class RuntimeConfig(BaseModel):
    """Complete runtime configuration combining all settings."""
    
    paths: PathConfig
    processing: ProcessingConfig = Field(default_factory=ProcessingConfig)
    logging: LoggingConfig = Field(default_factory=LoggingConfig)
    app: AppSettings = Field(default_factory=AppSettings.get_instance)
    
    @classmethod
    def from_interactive_prompts(
        cls,
        input_folder: str,
        processed_folder: str,
        assets_folder: str,
        notes_folder: str,
        **kwargs
    ) -> "RuntimeConfig":
        """Create configuration from interactive CLI prompts."""
        paths = PathConfig(
            input_folder=input_folder,
            output_processed_folder=processed_folder,
            output_assets_folder=assets_folder,
            output_notes_folder=notes_folder,
        )
        
        processing = ProcessingConfig(**kwargs.get("processing", {}))
        logging_cfg = LoggingConfig(**kwargs.get("logging", {}))
        
        return cls(paths=paths, processing=processing, logging=logging_cfg)


def is_running_in_wsl() -> bool:
    """Detect if running in WSL environment."""
    # Check for WSL-specific indicators
    if os.path.exists("/proc/version"):
        with open("/proc/version", "r") as f:
            version_info = f.read().lower()
            return "microsoft" in version_info or "wsl" in version_info
    return False


def get_windows_username() -> str | None:
    """Get the Windows username when running in WSL."""
    if not is_running_in_wsl():
        return None
    
    # Try to get from environment
    win_user = os.environ.get("WSLENV_USER") or os.environ.get("USER")
    
    # Try to read from Windows environment via cmd.exe
    try:
        import subprocess
        result = subprocess.run(
            ["cmd.exe", "/c", "echo", "%USERNAME%"],
            capture_output=True,
            text=True,
            timeout=5
        )
        if result.returncode == 0:
            username = result.stdout.strip()
            if username and username != "%USERNAME%":
                return username
    except Exception:
        pass
    
    return win_user
