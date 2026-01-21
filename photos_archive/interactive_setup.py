"""Interactive setup wizard for configuration."""

import os
from pathlib import Path
from typing import Optional
from rich.console import Console
from rich.prompt import Prompt, Confirm
from rich.panel import Panel
from rich.text import Text

from .config import Config, get_default_config_path
from .aws_check import AWSChecker

console = Console()


def find_photos_library() -> Optional[str]:
    """Try to find Photos library in common locations.
    
    Returns:
        Path to Photos library if found, None otherwise
    """
    common_locations = [
        Path.home() / "Pictures" / "Photos Library.photoslibrary",
        Path.home() / "Pictures" / "Photo Library.photoslibrary",
    ]
    
    for location in common_locations:
        if location.exists():
            return str(location)
    
    return None


def interactive_setup(config_path: Optional[str] = None) -> Config:
    """Run interactive setup wizard.
    
    Args:
        config_path: Optional path to save config (defaults to ~/.photos_archive_config.yaml)
    
    Returns:
        Config instance
    """
    if config_path is None:
        config_path = str(get_default_config_path())
    
    console.print(Panel.fit(
        "[bold cyan]Photos S3 Archive Setup[/bold cyan]\n\n"
        "This wizard will help you configure the backup tool.",
        border_style="cyan"
    ))
    
    # Photos Library Selection
    console.print("\n[bold]Photos Library Selection[/bold]")
    default_library = find_photos_library()
    
    if default_library:
        console.print(f"Found library at: [green]{default_library}[/green]")
        use_default = Confirm.ask("Use this library?", default=True)
        
        if use_default:
            library_path = default_library
        else:
            library_path = Prompt.ask("Enter Photos library path")
    else:
        library_path = Prompt.ask("Enter Photos library path")
    
    # Validate library path
    if not os.path.exists(library_path):
        console.print(f"[red]Warning: Library not found at {library_path}[/red]")
        if not Confirm.ask("Continue anyway?", default=False):
            raise ValueError("Library path validation failed")
    
    # AWS Configuration
    console.print("\n[bold]AWS Configuration[/bold]")
    aws_profile = Prompt.ask("AWS Profile", default="default")
    aws_region = Prompt.ask("AWS Region", default="us-east-1")
    
    # Check AWS credentials
    console.print("\n[dim]Checking AWS credentials...[/dim]")
    checker = AWSChecker(profile=aws_profile, region=aws_region)
    cred_check = checker.check_credentials()
    
    if not cred_check["configured"]:
        console.print(f"[red]AWS credentials not configured for profile '{aws_profile}'[/red]")
        console.print("Please configure AWS credentials using 'aws configure' or environment variables.")
        if not Confirm.ask("Continue anyway?", default=False):
            raise ValueError("AWS credentials required")
    else:
        console.print("[green]✓ AWS credentials found[/green]")
    
    # S3 Bucket
    console.print("\n[bold]S3 Bucket Configuration[/bold]")
    bucket = Prompt.ask("S3 Bucket name")
    prefix = Prompt.ask("S3 Prefix/path", default="backups/")
    
    # Verify bucket access
    console.print("\n[dim]Checking S3 bucket access...[/dim]")
    s3_check = checker.check_s3_access(bucket)
    
    if not s3_check.get("exists"):
        console.print(f"[yellow]Bucket '{bucket}' does not exist or is not accessible[/yellow]")
        if not Confirm.ask("Continue anyway?", default=False):
            raise ValueError("S3 bucket access required")
    elif not s3_check.get("writable"):
        console.print(f"[yellow]Cannot write to bucket '{bucket}'[/yellow]")
        if not Confirm.ask("Continue anyway?", default=False):
            raise ValueError("S3 bucket write access required")
    else:
        console.print("[green]✓ S3 bucket access verified[/green]")
    
    # Storage Class
    console.print("\n[bold]Storage Class Selection[/bold]")
    console.print("[dim]Choose storage class for backups:[/dim]")
    console.print("  [1] DEEP_ARCHIVE (lowest cost, slowest retrieval, 180 day minimum)")
    console.print("  [2] GLACIER (balanced cost/retrieval, 90 day minimum)")
    console.print("  [3] STANDARD (fastest, highest cost)")
    
    storage_choice = Prompt.ask("Select storage class", choices=["1", "2", "3"], default="1")
    
    storage_classes = {
        "1": "DEEP_ARCHIVE",
        "2": "GLACIER",
        "3": "STANDARD"
    }
    storage_class = storage_classes[storage_choice]
    
    # Backup Settings
    console.print("\n[bold]Backup Settings[/bold]")
    
    console.print("[dim]Chunk size options:[/dim]")
    console.print("  [1] 500 MB")
    console.print("  [2] 1 GB (recommended)")
    console.print("  [3] 2 GB")
    console.print("  [4] 5 GB")
    
    chunk_choice = Prompt.ask("Select chunk size", choices=["1", "2", "3", "4"], default="2")
    
    chunk_sizes = {
        "1": 0.5,
        "2": 1.0,
        "3": 2.0,
        "4": 5.0
    }
    chunk_size_gb = chunk_sizes[chunk_choice]
    
    console.print("[dim]Compression options:[/dim]")
    console.print("  [1] gzip (faster)")
    console.print("  [2] zstd (better compression)")
    
    comp_choice = Prompt.ask("Select compression", choices=["1", "2"], default="1")
    compression = "gzip" if comp_choice == "1" else "zstd"
    
    # Advanced Options
    console.print("\n[bold]Advanced Options[/bold]")
    cleanup_temp = Confirm.ask("Clean up temp files after upload?", default=True)
    
    # Create config
    config_dict = {
        "photos": {
            "library_path": library_path
        },
        "backup": {
            "chunk_size_gb": chunk_size_gb,
            "compression": compression,
            "temp_dir": "~/.photos_archive_temp",
            "cleanup_temp": cleanup_temp
        },
        "aws": {
            "profile": aws_profile,
            "region": aws_region,
            "bucket": bucket,
            "prefix": prefix,
            "storage_class": storage_class,
            "encryption": "AES256"
        },
        "manifest": {
            "format": "json",
            "store_in_s3": True,
            "local_path": "~/.photos_archive_manifests"
        },
        "state": {
            "file": "~/.photos_archive_state.json",
            "store_in_s3": False
        },
        "logging": {
            "level": "INFO",
            "file": "~/.photos_archive.log"
        }
    }
    
    config = Config.from_dict(config_dict)
    
    # Save configuration
    console.print(f"\n[dim]Saving configuration to {config_path}...[/dim]")
    config.save(config_path)
    console.print("[green]✓ Configuration saved[/green]")
    
    # Summary
    console.print("\n[bold green]Setup Complete![/bold green]")
    console.print(Panel(
        f"[bold]Configuration Summary:[/bold]\n\n"
        f"Library: [cyan]{library_path}[/cyan]\n"
        f"Bucket: [cyan]{bucket}[/cyan]\n"
        f"Storage Class: [cyan]{storage_class}[/cyan]\n"
        f"Chunk Size: [cyan]{chunk_size_gb} GB[/cyan]\n"
        f"Compression: [cyan]{compression}[/cyan]\n"
        f"Config File: [cyan]{config_path}[/cyan]",
        border_style="green"
    ))
    
    return config
