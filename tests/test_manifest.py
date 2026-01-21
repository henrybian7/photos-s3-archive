"""Tests for manifest module."""

import pytest
import tempfile
import json
from pathlib import Path

from photos_archive.manifest import (
    calculate_sha256,
    generate_manifest,
    save_manifest,
    load_manifest,
    get_manifest_filename,
    verify_chunk
)


def test_calculate_sha256(tmp_path):
    """Test SHA256 calculation."""
    test_file = tmp_path / "test.txt"
    test_file.write_text("test content")
    
    checksum = calculate_sha256(str(test_file))
    assert len(checksum) == 64  # SHA256 hex digest length
    assert isinstance(checksum, str)


def test_generate_manifest(tmp_path):
    """Test manifest generation."""
    # Create test chunks
    chunk1 = tmp_path / "chunk1.tar.gz"
    chunk2 = tmp_path / "chunk2.tar.gz"
    
    chunk1.write_bytes(b"chunk 1 content")
    chunk2.write_bytes(b"chunk 2 content")
    
    manifest = generate_manifest(
        chunk_files=[str(chunk1), str(chunk2)],
        snapshot_id="test123",
        library_path="/test/library.photoslibrary"
    )
    
    assert manifest["snapshot_id"] == "test123"
    assert manifest["total_chunks"] == 2
    assert len(manifest["chunks"]) == 2
    assert all("filename" in c for c in manifest["chunks"])
    assert all("sha256" in c for c in manifest["chunks"])
    assert all("size" in c for c in manifest["chunks"])


def test_save_and_load_manifest(tmp_path):
    """Test saving and loading manifest."""
    manifest = {
        "snapshot_id": "test123",
        "total_chunks": 2,
        "chunks": [
            {"filename": "chunk1.tar.gz", "sha256": "abc123", "size": 100}
        ]
    }
    
    manifest_path = tmp_path / "manifest.json"
    save_manifest(manifest, str(manifest_path))
    
    assert manifest_path.exists()
    
    loaded = load_manifest(str(manifest_path))
    assert loaded["snapshot_id"] == "test123"
    assert loaded["total_chunks"] == 2


def test_get_manifest_filename():
    """Test manifest filename generation."""
    filename = get_manifest_filename("test123")
    assert filename == "snapshot_test123_manifest.json"


def test_verify_chunk(tmp_path):
    """Test chunk verification."""
    test_file = tmp_path / "test.txt"
    test_file.write_text("test content")
    
    checksum = calculate_sha256(str(test_file))
    
    # Should verify correctly
    assert verify_chunk(str(test_file), checksum) is True
    
    # Should fail with wrong checksum
    assert verify_chunk(str(test_file), "wrong_checksum") is False
