"""Tests for state tracking module."""

import pytest
import tempfile
import json
from pathlib import Path

from photos_archive.state import UploadState, load_state


def test_upload_state(tmp_path):
    """Test upload state management."""
    state_file = tmp_path / "state.json"
    state = UploadState("test123", str(state_file))
    
    # Load initial state
    state.load()
    assert not state.is_uploaded("chunk1.tar.gz")
    assert len(state.get_uploaded_chunks()) == 0
    
    # Mark as uploaded
    state.mark_uploaded("chunk1.tar.gz")
    assert state.is_uploaded("chunk1.tar.gz")
    assert len(state.get_uploaded_chunks()) == 1
    
    # Mark as failed
    state.mark_failed("chunk2.tar.gz")
    assert len(state.get_failed_chunks()) == 1
    
    # Get pending chunks
    all_chunks = ["chunk1.tar.gz", "chunk2.tar.gz", "chunk3.tar.gz"]
    pending = state.get_pending_chunks(all_chunks)
    assert "chunk1.tar.gz" not in pending
    assert "chunk2.tar.gz" in pending
    assert "chunk3.tar.gz" in pending


def test_state_persistence(tmp_path):
    """Test state file persistence."""
    state_file = tmp_path / "state.json"
    state = UploadState("test123", str(state_file))
    state.load()
    
    state.mark_uploaded("chunk1.tar.gz")
    state.mark_uploaded("chunk2.tar.gz")
    state.save()
    
    # Load again
    state2 = UploadState("test123", str(state_file))
    state2.load()
    
    assert state2.is_uploaded("chunk1.tar.gz")
    assert state2.is_uploaded("chunk2.tar.gz")
    assert len(state2.get_uploaded_chunks()) == 2


def test_state_completion(tmp_path):
    """Test marking state as completed."""
    state_file = tmp_path / "state.json"
    state = UploadState("test123", str(state_file))
    state.load()
    
    assert not state.is_completed()
    
    state.mark_completed()
    assert state.is_completed()


def test_state_snapshot_mismatch(tmp_path):
    """Test state reset on snapshot ID mismatch."""
    state_file = tmp_path / "state.json"
    
    # Create state with one snapshot
    state1 = UploadState("snapshot1", str(state_file))
    state1.load()
    state1.mark_uploaded("chunk1.tar.gz")
    state1.save()
    
    # Load with different snapshot ID
    state2 = UploadState("snapshot2", str(state_file))
    state2.load()
    
    # Should reset state
    assert len(state2.get_uploaded_chunks()) == 0
    assert state2.snapshot_id == "snapshot2"


def test_load_state(tmp_path):
    """Test load_state convenience function."""
    state_file = tmp_path / "state.json"
    state = load_state("test123", str(state_file))
    
    assert state.snapshot_id == "test123"
    assert isinstance(state, UploadState)
