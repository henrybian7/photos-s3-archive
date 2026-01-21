"""Command-line interface for photos-s3-archive."""

import sys
import logging
import signal
from pathlib import Path
from typing import Optional

import click
from rich.console import Console
from rich.progress import Progress, SpinnerColumn, TextColumn, BarColumn, TaskProgressColumn
from rich.table import Table
from rich.panel import Panel

from .config import Config, find_config_file, get_default_config_path
from .interactive_setup import interactive_setup
from .archive import create_archive_and_chunks, generate_snapshot_id
from .manifest import generate_manifest, save_manifest, get_manifest_filename
from .state import load_state
from .upload import S3Uploader
from .aws_check import check_aws
from .verify import BackupVerifier
from .restore import LibraryRestorer

console = Console()
logger = logging.getLogger(__name__)

# Global state for graceful interruption
_interrupted = False


def setup_logging(config: Config, verbose: bool = False):
    """Setup logging configuration."""
    log_level = logging.DEBUG if verbose else getattr(logging, config.logging.level.upper(), logging.INFO)
    
    logging.basicConfig(
        level=log_level,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
        handlers=[
            logging.FileHandler(config.logging.file),
            logging.StreamHandler(sys.stderr) if verbose else logging.NullHandler()
        ]
    )


def signal_handler(signum, frame):
    """Handle interruption signals."""
    global _interrupted
    _interrupted = True
    console.print("\n[yellow]Interruption detected. Saving state...[/yellow]")


signal.signal(signal.SIGINT, signal_handler)
signal.signal(signal.SIGTERM, signal_handler)


@click.group()
@click.version_option(version="0.1.0")
def main():
    """Photos S3 Archive - Backup tool for Apple Photos library to AWS S3."""
    pass


@main.command()
@click.option("--config", "-c", help="Path to config file")
def init(config: Optional[str]):
    """Interactive setup wizard for initial configuration."""
    try:
        config_path = config or str(get_default_config_path())
        interactive_setup(config_path)
    except Exception as e:
        console.print(f"[red]Error: {str(e)}[/red]")
        sys.exit(1)


@main.command()
@click.option("--config", "-c", help="Path to config file")
@click.option("--resume", is_flag=True, help="Resume interrupted backup")
@click.option("--snapshot-id", help="Custom snapshot ID (default: timestamp-based)")
@click.option("--dry-run", is_flag=True, help="Show what would be done without actually doing it")
@click.option("--verbose", "-v", is_flag=True, help="Verbose output")
def backup(config: Optional[str], resume: bool, snapshot_id: Optional[str], dry_run: bool, verbose: bool):
    """Create a new snapshot backup."""
    try:
        # Load configuration
        config_path = config or find_config_file()
        if config_path is None:
            console.print("[red]No configuration found. Run 'photos-archive init' first.[/red]")
            sys.exit(1)
        
        config_path = str(config_path) if isinstance(config_path, Path) else config_path
        cfg = Config.from_file(config_path)
        cfg.validate()
        
        setup_logging(cfg, verbose)
        
        if dry_run:
            console.print("[yellow]DRY RUN MODE - No changes will be made[/yellow]\n")
        
        # Generate snapshot ID
        snapshot_id = snapshot_id or generate_snapshot_id()
        console.print(f"[bold]Creating snapshot: {snapshot_id}[/bold]\n")
        
        # Load state
        state = load_state(snapshot_id, cfg.state.file)
        
        if resume:
            console.print("[cyan]Resuming backup...[/cyan]")
            uploaded = state.get_uploaded_chunks()
            if uploaded:
                console.print(f"Found {len(uploaded)} already uploaded chunks")
        else:
            state.clear()
        
        if dry_run:
            console.print(f"Would backup library: {cfg.photos.library_path}")
            console.print(f"Would create snapshot: {snapshot_id}")
            return
        
        # Create archive and chunks
        console.print("[cyan]Creating archive and chunks...[/cyan]")
        with Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            console=console
        ) as progress:
            task = progress.add_task("Compressing library...", total=None)
            
            archive_path, chunk_files = create_archive_and_chunks(
                library_path=cfg.photos.library_path,
                output_dir=cfg.backup.temp_dir,
                chunk_size_gb=cfg.backup.chunk_size_gb,
                compression=cfg.backup.compression,
                snapshot_id=snapshot_id
            )
            
            progress.update(task, description=f"Created {len(chunk_files)} chunks")
        
        # Generate manifest
        console.print("[cyan]Generating manifest...[/cyan]")
        library_size = Path(cfg.photos.library_path).stat().st_size if Path(cfg.photos.library_path).exists() else None
        
        manifest = generate_manifest(
            chunk_files=chunk_files,
            snapshot_id=snapshot_id,
            library_path=cfg.photos.library_path,
            library_size=library_size
        )
        
        # Save manifest locally
        manifest_dir = Path(cfg.manifest.local_path)
        manifest_dir.mkdir(parents=True, exist_ok=True)
        manifest_path = manifest_dir / get_manifest_filename(snapshot_id)
        save_manifest(manifest, str(manifest_path))
        
        # Upload to S3
        console.print("[cyan]Uploading to S3...[/cyan]")
        uploader = S3Uploader(
            profile=cfg.aws.profile,
            region=cfg.aws.region,
            bucket=cfg.aws.bucket,
            prefix=cfg.aws.prefix,
            storage_class=cfg.aws.storage_class,
            encryption=cfg.aws.encryption
        )
        
        chunk_filenames = [Path(f).name for f in chunk_files]
        
        def progress_callback(chunk_name: str, uploaded: int, total: int):
            if not _interrupted:
                console.print(f"  [{uploaded}/{total}] {chunk_name}")
        
        with Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            BarColumn(),
            TaskProgressColumn(),
            console=console
        ) as progress:
            task = progress.add_task("Uploading chunks...", total=len(chunk_files))
            
            results = uploader.upload_chunks(
                chunk_files=chunk_files,
                snapshot_id=snapshot_id,
                state=state,
                progress_callback=progress_callback
            )
            
            progress.update(task, completed=len(results))
        
        # Check for failures
        failed = [name for name, success in results.items() if not success]
        if failed:
            console.print(f"[red]Failed to upload {len(failed)} chunks[/red]")
            console.print("Run with --resume to retry failed chunks")
            sys.exit(1)
        
        # Upload manifest
        console.print("[cyan]Uploading manifest...[/cyan]")
        if not uploader.upload_manifest(str(manifest_path), snapshot_id):
            console.print("[red]Failed to upload manifest[/red]")
            sys.exit(1)
        
        # Mark as completed
        state.mark_completed()
        
        # Clean up temp files
        if cfg.backup.cleanup_temp:
            console.print("[cyan]Cleaning up temporary files...[/cyan]")
            try:
                Path(archive_path).unlink()
                for chunk_file in chunk_files:
                    Path(chunk_file).unlink()
            except Exception as e:
                logger.warning(f"Failed to clean up temp files: {e}")
        
        console.print(f"\n[bold green]✓ Backup complete: {snapshot_id}[/bold green]")
        
    except KeyboardInterrupt:
        console.print("\n[yellow]Backup interrupted. State saved. Use --resume to continue.[/yellow]")
        sys.exit(1)
    except Exception as e:
        console.print(f"[red]Error: {str(e)}[/red]")
        if verbose:
            import traceback
            console.print(traceback.format_exc())
        sys.exit(1)


@main.command()
@click.option("--config", "-c", help="Path to config file")
@click.option("--snapshot-id", help="Snapshot ID to restore (default: latest)")
@click.option("--output-dir", help="Output directory for restored library")
@click.option("--verbose", "-v", is_flag=True, help="Verbose output")
def restore(config: Optional[str], snapshot_id: Optional[str], output_dir: Optional[str], verbose: bool):
    """Restore library from S3 snapshot."""
    try:
        # Load configuration
        config_path = config or find_config_file()
        if config_path is None:
            console.print("[red]No configuration found. Run 'photos-archive init' first.[/red]")
            sys.exit(1)
        
        config_path = str(config_path) if isinstance(config_path, Path) else config_path
        cfg = Config.from_file(config_path)
        cfg.validate()
        
        setup_logging(cfg, verbose)
        
        # Get snapshot ID
        verifier = BackupVerifier(
            profile=cfg.aws.profile,
            region=cfg.aws.region,
            bucket=cfg.aws.bucket,
            prefix=cfg.aws.prefix
        )
        
        if snapshot_id is None:
            snapshots = verifier.list_snapshots()
            if not snapshots:
                console.print("[red]No snapshots found in S3[/red]")
                sys.exit(1)
            
            snapshot_id = snapshots[0]["snapshot_id"]
            console.print(f"[cyan]Using latest snapshot: {snapshot_id}[/cyan]")
        
        # Determine output directory
        if output_dir is None:
            output_dir = str(Path.home() / "Pictures" / "Restored Photos")
        
        # Restore
        console.print(f"[bold]Restoring snapshot: {snapshot_id}[/bold]\n")
        
        restorer = LibraryRestorer(
            profile=cfg.aws.profile,
            region=cfg.aws.region,
            bucket=cfg.aws.bucket,
            prefix=cfg.aws.prefix
        )
        
        def progress_callback(chunk_name: str, downloaded: int, total: int):
            console.print(f"  [{downloaded}/{total}] {chunk_name}")
        
        library_path = restorer.restore_library(
            snapshot_id=snapshot_id,
            output_dir=output_dir,
            progress_callback=progress_callback,
            verify_checksums=True
        )
        
        console.print(f"\n[bold green]✓ Library restored to: {library_path}[/bold green]")
        
    except Exception as e:
        console.print(f"[red]Error: {str(e)}[/red]")
        if verbose:
            import traceback
            console.print(traceback.format_exc())
        sys.exit(1)


@main.command()
@click.option("--config", "-c", help="Path to config file")
@click.option("--snapshot-id", help="Snapshot ID to verify (default: latest)")
@click.option("--download-sample", is_flag=True, help="Download and verify sample chunks")
@click.option("--verbose", "-v", is_flag=True, help="Verbose output")
def verify(config: Optional[str], snapshot_id: Optional[str], download_sample: bool, verbose: bool):
    """Verify existing backup integrity."""
    try:
        # Load configuration
        config_path = config or find_config_file()
        if config_path is None:
            console.print("[red]No configuration found. Run 'photos-archive init' first.[/red]")
            sys.exit(1)
        
        config_path = str(config_path) if isinstance(config_path, Path) else config_path
        cfg = Config.from_file(config_path)
        cfg.validate()
        
        setup_logging(cfg, verbose)
        
        # Get snapshot ID
        verifier = BackupVerifier(
            profile=cfg.aws.profile,
            region=cfg.aws.region,
            bucket=cfg.aws.bucket,
            prefix=cfg.aws.prefix
        )
        
        if snapshot_id is None:
            snapshots = verifier.list_snapshots()
            if not snapshots:
                console.print("[red]No snapshots found in S3[/red]")
                sys.exit(1)
            
            snapshot_id = snapshots[0]["snapshot_id"]
            console.print(f"[cyan]Verifying latest snapshot: {snapshot_id}[/cyan]")
        
        console.print(f"[bold]Verifying snapshot: {snapshot_id}[/bold]\n")
        
        result = verifier.verify_snapshot(
            snapshot_id=snapshot_id,
            download_sample=download_sample
        )
        
        # Display results
        table = Table(title="Verification Results")
        table.add_column("Item", style="cyan")
        table.add_column("Status", style="green")
        
        table.add_row("Manifest", "✓ Found" if result["manifest_found"] else "✗ Missing")
        table.add_row("Chunks Verified", str(len(result["chunks_verified"])))
        table.add_row("Chunks Missing", str(len(result["chunks_missing"])))
        table.add_row("Size Mismatches", str(len(result["chunks_size_mismatch"])))
        
        if download_sample:
            table.add_row("Sample Verified", str(len(result["sample_verified"])))
            table.add_row("Sample Failed", str(len(result["sample_failed"])))
        
        table.add_row("Overall Status", "✓ Valid" if result["all_valid"] else "✗ Invalid")
        
        console.print(table)
        
        if not result["all_valid"]:
            if result["chunks_missing"]:
                console.print(f"\n[red]Missing chunks: {', '.join(result['chunks_missing'])}[/red]")
            if result["chunks_size_mismatch"]:
                console.print(f"\n[yellow]Size mismatches: {len(result['chunks_size_mismatch'])}[/yellow]")
            sys.exit(1)
        
    except Exception as e:
        console.print(f"[red]Error: {str(e)}[/red]")
        if verbose:
            import traceback
            console.print(traceback.format_exc())
        sys.exit(1)


@main.command()
@click.option("--config", "-c", help="Path to config file")
def list_snapshots(config: Optional[str]):
    """List available snapshots in S3."""
    try:
        # Load configuration
        config_path = config or find_config_file()
        if config_path is None:
            console.print("[red]No configuration found. Run 'photos-archive init' first.[/red]")
            sys.exit(1)
        
        config_path = str(config_path) if isinstance(config_path, Path) else config_path
        cfg = Config.from_file(config_path)
        cfg.validate()
        
        verifier = BackupVerifier(
            profile=cfg.aws.profile,
            region=cfg.aws.region,
            bucket=cfg.aws.bucket,
            prefix=cfg.aws.prefix
        )
        
        snapshots = verifier.list_snapshots()
        
        if not snapshots:
            console.print("[yellow]No snapshots found[/yellow]")
            return
        
        table = Table(title="Available Snapshots")
        table.add_column("Snapshot ID", style="cyan")
        table.add_column("Created", style="green")
        table.add_column("Size", style="yellow")
        
        for snapshot in snapshots:
            created = snapshot.get("created", "")
            size_mb = snapshot.get("size", 0) / (1024 * 1024)
            table.add_row(
                snapshot["snapshot_id"],
                str(created)[:19] if created else "Unknown",
                f"{size_mb:.2f} MB"
            )
        
        console.print(table)
        
    except Exception as e:
        console.print(f"[red]Error: {str(e)}[/red]")
        sys.exit(1)


@main.command()
@click.option("--config", "-c", help="Path to config file")
def status(config: Optional[str]):
    """Show current backup status."""
    try:
        # Load configuration
        config_path = config or find_config_file()
        if config_path is None:
            console.print("[red]No configuration found. Run 'photos-archive init' first.[/red]")
            sys.exit(1)
        
        config_path = str(config_path) if isinstance(config_path, Path) else config_path
        cfg = Config.from_file(config_path)
        
        # Check for state file
        state_file = Path(cfg.state.file)
        if state_file.exists():
            import json
            with open(state_file, "r") as f:
                state = json.load(f)
            
            snapshot_id = state.get("snapshot_id", "Unknown")
            uploaded = len(state.get("uploaded_chunks", []))
            failed = len(state.get("failed_chunks", []))
            completed = state.get("completed", False)
            
            console.print(Panel(
                f"[bold]Current Backup Status[/bold]\n\n"
                f"Snapshot ID: [cyan]{snapshot_id}[/cyan]\n"
                f"Uploaded Chunks: [green]{uploaded}[/green]\n"
                f"Failed Chunks: [red]{failed}[/red]\n"
                f"Status: [{'green' if completed else 'yellow'}]{'Completed' if completed else 'In Progress'}[/{'green' if completed else 'yellow'}]",
                border_style="cyan"
            ))
        else:
            console.print("[yellow]No active backup found[/yellow]")
        
    except Exception as e:
        console.print(f"[red]Error: {str(e)}[/red]")
        sys.exit(1)


@main.command()
@click.option("--config", "-c", help="Path to config file")
def aws_check(config: Optional[str]):
    """Verify AWS credentials and account access."""
    try:
        # Load configuration
        config_path = config or find_config_file()
        if config_path is None:
            console.print("[red]No configuration found. Run 'photos-archive init' first.[/red]")
            sys.exit(1)
        
        config_path = str(config_path) if isinstance(config_path, Path) else config_path
        cfg = Config.from_file(config_path)
        
        console.print("[bold]Checking AWS Configuration[/bold]\n")
        
        results = check_aws(
            profile=cfg.aws.profile,
            region=cfg.aws.region,
            bucket=cfg.aws.bucket
        )
        
        # Display results
        table = Table(title="AWS Check Results")
        table.add_column("Check", style="cyan")
        table.add_column("Status", style="green")
        table.add_column("Details", style="yellow")
        
        # Credentials
        cred_status = "✓ Configured" if results["credentials"]["configured"] else "✗ Not Configured"
        cred_details = results["credentials"].get("error", "OK")
        table.add_row("Credentials", cred_status, cred_details)
        
        # Account ID
        if results["account_id"]:
            table.add_row("Account ID", "✓ Found", results["account_id"])
        else:
            table.add_row("Account ID", "✗ Error", results.get("account_error", "Unknown"))
        
        # S3 Access
        if results["s3_access"]:
            s3 = results["s3_access"]
            exists = "✓" if s3.get("exists") else "✗"
            readable = "✓" if s3.get("readable") else "✗"
            writable = "✓" if s3.get("writable") else "✗"
            
            table.add_row("S3 Bucket Exists", exists, s3.get("error", "OK"))
            table.add_row("S3 Read Access", readable, "OK" if s3.get("readable") else "Denied")
            table.add_row("S3 Write Access", writable, "OK" if s3.get("writable") else "Denied")
        
        console.print(table)
        
        if results["all_ok"]:
            console.print("\n[bold green]✓ All checks passed![/bold green]")
        else:
            console.print("\n[bold red]✗ Some checks failed[/bold red]")
            sys.exit(1)
        
    except Exception as e:
        console.print(f"[red]Error: {str(e)}[/red]")
        sys.exit(1)


if __name__ == "__main__":
    main()
