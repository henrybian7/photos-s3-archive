"""Tests for archive module."""

import pytest
import tempfile
import shutil
from pathlib import Path

from photos_archive.archive import generate_snapshot_id, compress_library, split_archive


def test_generate_snapshot_id():
    """Test snapshot ID generation."""
    snapshot_id = generate_snapshot_id()
    assert len(snapshot_id) == 15  # YYYYMMDD_HHMMSS
    assert snapshot_id.count("_") == 1
    
    # Test custom ID
    custom_id = generate_snapshot_id("test123")
    assert custom_id == "test123"


def test_generate_snapshot_id_custom():
    """Test custom snapshot ID."""
    custom_id = generate_snapshot_id("custom_snapshot")
    assert custom_id == "custom_snapshot"


def test_compress_library(tmp_path):
    """Test library compression."""
    # Create a dummy library directory
    library_dir = tmp_path / "Photos Library.photoslibrary"
    library_dir.mkdir()
    
    # Create some dummy files
    (library_dir / "file1.txt").write_text("test content 1")
    (library_dir / "file2.txt").write_text("test content 2")
    
    output_dir = tmp_path / "output"
    output_dir.mkdir()
    
    # Compress
    archive_path = compress_library(
        library_path=str(library_dir),
        output_path=str(output_dir),
        compression="gzip",
        snapshot_id="test123"
    )
    
    assert Path(archive_path).exists()
    assert "test123" in archive_path
    assert archive_path.endswith(".tar.gz")


def test_split_archive(tmp_path):
    """Test archive splitting."""
    # Create a test file to split
    test_file = tmp_path / "test_archive.tar.gz"
    # Create a file larger than chunk size
    with open(test_file, "wb") as f:
        f.write(b"x" * (2 * 1024 * 1024))  # 2MB file
    
    output_dir = tmp_path / "chunks"
    output_dir.mkdir()
    
    # Split into 1MB chunks
    chunks = split_archive(
        archive_path=str(test_file),
        chunk_size_gb=0.001,  # 1MB
        output_dir=str(output_dir),
        snapshot_id="test123"
    )
    
    assert len(chunks) >= 2  # Should create at least 2 chunks
    for chunk in chunks:
        assert Path(chunk).exists()
        assert "test123" in chunk


def test_create_archive_and_chunks(tmp_path):
    """Test creating archive and chunks in one operation."""
    # Create a dummy library
    library_dir = tmp_path / "Photos Library.photoslibrary"
    library_dir.mkdir()
    (library_dir / "test.txt").write_text("test")
    
    output_dir = tmp_path / "output"
    output_dir.mkdir()
    
    from photos_archive.archive import create_archive_and_chunks
    
    archive_path, chunk_files = create_archive_and_chunks(
        library_path=str(library_dir),
        output_dir=str(output_dir),
        chunk_size_gb=0.001,  # 1MB chunks
        compression="gzip",
        snapshot_id="test123"
    )
    
    assert Path(archive_path).exists()
    assert len(chunk_files) > 0
    assert all(Path(f).exists() for f in chunk_files)
