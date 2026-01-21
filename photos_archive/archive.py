"""Archive and chunking functionality for Photos library."""

import os
import tarfile
import subprocess
from pathlib import Path
from typing import List, Optional
from datetime import datetime


class ArchiveError(Exception):
    """Archive-related errors."""
    pass


def generate_snapshot_id(custom_id: Optional[str] = None) -> str:
    """Generate a unique snapshot ID.
    
    Args:
        custom_id: Optional custom snapshot ID. If not provided, uses timestamp.
    
    Returns:
        Snapshot ID in format YYYYMMDD_HHMMSS
    """
    if custom_id:
        return custom_id
    
    now = datetime.now()
    return now.strftime("%Y%m%d_%H%M%S")


def compress_library(
    library_path: str,
    output_path: str,
    compression: str = "gzip",
    snapshot_id: Optional[str] = None
) -> str:
    """Compress the Photos library bundle.
    
    Args:
        library_path: Path to .photoslibrary bundle
        output_path: Directory where archive will be created
        compression: Compression method ('gzip' or 'zstd')
        snapshot_id: Optional snapshot ID for naming
    
    Returns:
        Path to created archive file
    
    Raises:
        ArchiveError: If compression fails
    """
    library_path = Path(library_path).expanduser().resolve()
    output_path = Path(output_path).expanduser()
    output_path.mkdir(parents=True, exist_ok=True)
    
    if not library_path.exists():
        raise ArchiveError(f"Library not found: {library_path}")
    
    if snapshot_id is None:
        snapshot_id = generate_snapshot_id()
    
    # Determine compression and extension
    if compression == "gzip":
        mode = "w:gz"
        ext = ".tar.gz"
    elif compression == "zstd":
        mode = "w"
        ext = ".tar.zst"
    else:
        raise ArchiveError(f"Unsupported compression: {compression}")
    
    archive_name = f"snapshot_{snapshot_id}{ext}"
    archive_path = output_path / archive_name
    
    try:
        if compression == "zstd":
            # Use external zstd command for better compression
            tar_path = output_path / f"snapshot_{snapshot_id}.tar"
            with tarfile.open(tar_path, "w") as tar:
                tar.add(library_path, arcname=library_path.name)
            
            # Compress with zstd
            result = subprocess.run(
                ["zstd", "-f", str(tar_path)],
                capture_output=True,
                text=True,
                check=True
            )
            
            # Rename .tar.zst to .tar.zst (zstd adds .zst extension)
            zst_path = Path(str(tar_path) + ".zst")
            if zst_path.exists():
                zst_path.rename(archive_path)
            
            # Clean up uncompressed tar
            if tar_path.exists():
                tar_path.unlink()
        else:
            # Use tarfile for gzip
            with tarfile.open(archive_path, mode) as tar:
                tar.add(library_path, arcname=library_path.name)
        
        return str(archive_path)
    
    except subprocess.CalledProcessError as e:
        raise ArchiveError(f"Compression failed: {e.stderr}")
    except Exception as e:
        raise ArchiveError(f"Failed to create archive: {str(e)}")


def split_archive(
    archive_path: str,
    chunk_size_gb: float,
    output_dir: str,
    snapshot_id: Optional[str] = None
) -> List[str]:
    """Split archive into chunks.
    
    Args:
        archive_path: Path to archive file
        chunk_size_gb: Size of each chunk in GB
        output_dir: Directory where chunks will be created
        snapshot_id: Optional snapshot ID for naming
    
    Returns:
        List of chunk file paths
    
    Raises:
        ArchiveError: If splitting fails
    """
    archive_path = Path(archive_path).expanduser().resolve()
    output_dir = Path(output_dir).expanduser()
    output_dir.mkdir(parents=True, exist_ok=True)
    
    if not archive_path.exists():
        raise ArchiveError(f"Archive not found: {archive_path}")
    
    if snapshot_id is None:
        # Extract from filename if not provided
        snapshot_id = archive_path.stem.replace("snapshot_", "").split(".")[0]
    
    chunk_size_bytes = int(chunk_size_gb * 1024 * 1024 * 1024)
    chunk_files = []
    
    try:
        chunk_num = 1
        with open(archive_path, "rb") as infile:
            while True:
                chunk_filename = f"snapshot_{snapshot_id}_chunk{chunk_num:03d}.tar.gz"
                chunk_path = output_dir / chunk_filename
                
                with open(chunk_path, "wb") as outfile:
                    bytes_written = 0
                    while bytes_written < chunk_size_bytes:
                        chunk_data = infile.read(min(1024 * 1024, chunk_size_bytes - bytes_written))
                        if not chunk_data:
                            break
                        outfile.write(chunk_data)
                        bytes_written += len(chunk_data)
                
                if bytes_written == 0:
                    # No more data, remove empty chunk file
                    if chunk_path.exists():
                        chunk_path.unlink()
                    break
                
                chunk_files.append(str(chunk_path))
                chunk_num += 1
        
        return chunk_files
    
    except Exception as e:
        # Clean up partial chunks on error
        for chunk_file in chunk_files:
            try:
                Path(chunk_file).unlink()
            except:
                pass
        raise ArchiveError(f"Failed to split archive: {str(e)}")


def create_archive_and_chunks(
    library_path: str,
    output_dir: str,
    chunk_size_gb: float,
    compression: str = "gzip",
    snapshot_id: Optional[str] = None
) -> tuple[str, List[str]]:
    """Create archive and split into chunks in one operation.
    
    Args:
        library_path: Path to .photoslibrary bundle
        output_dir: Directory where archive and chunks will be created
        chunk_size_gb: Size of each chunk in GB
        compression: Compression method ('gzip' or 'zstd')
        snapshot_id: Optional snapshot ID for naming
    
    Returns:
        Tuple of (archive_path, list of chunk paths)
    
    Raises:
        ArchiveError: If operation fails
    """
    if snapshot_id is None:
        snapshot_id = generate_snapshot_id()
    
    # Create archive
    archive_path = compress_library(
        library_path=library_path,
        output_path=output_dir,
        compression=compression,
        snapshot_id=snapshot_id
    )
    
    # Split into chunks
    chunk_files = split_archive(
        archive_path=archive_path,
        chunk_size_gb=chunk_size_gb,
        output_dir=output_dir,
        snapshot_id=snapshot_id
    )
    
    return archive_path, chunk_files
