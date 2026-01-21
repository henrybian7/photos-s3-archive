"""State tracking for resume capability."""

import json
from pathlib import Path
from typing import Dict, Any, List, Optional
from datetime import datetime


class StateError(Exception):
    """State-related errors."""
    pass


class UploadState:
    """Manages upload state for a snapshot."""
    
    def __init__(self, snapshot_id: str, state_file: str):
        """Initialize upload state.
        
        Args:
            snapshot_id: Snapshot ID
            state_file: Path to state file
        """
        self.snapshot_id = snapshot_id
        self.state_file = Path(state_file).expanduser()
        self.state_file.parent.mkdir(parents=True, exist_ok=True)
        self._state: Dict[str, Any] = {}
    
    def load(self) -> None:
        """Load state from file."""
        if not self.state_file.exists():
            self._state = {
                "snapshot_id": self.snapshot_id,
                "created_at": datetime.now().isoformat(),
                "uploaded_chunks": [],
                "failed_chunks": [],
                "completed": False
            }
            return
        
        try:
            with open(self.state_file, "r", encoding="utf-8") as f:
                self._state = json.load(f)
            
            # Verify snapshot ID matches
            if self._state.get("snapshot_id") != self.snapshot_id:
                # Different snapshot, reset state
                self._state = {
                    "snapshot_id": self.snapshot_id,
                    "created_at": datetime.now().isoformat(),
                    "uploaded_chunks": [],
                    "failed_chunks": [],
                    "completed": False
                }
        except (json.JSONDecodeError, KeyError):
            # Invalid state file, reset
            self._state = {
                "snapshot_id": self.snapshot_id,
                "created_at": datetime.now().isoformat(),
                "uploaded_chunks": [],
                "failed_chunks": [],
                "completed": False
            }
    
    def save(self) -> None:
        """Save state to file."""
        self._state["updated_at"] = datetime.now().isoformat()
        
        with open(self.state_file, "w", encoding="utf-8") as f:
            json.dump(self._state, f, indent=2, sort_keys=False)
    
    def mark_uploaded(self, chunk_filename: str) -> None:
        """Mark a chunk as successfully uploaded.
        
        Args:
            chunk_filename: Name of chunk file
        """
        if chunk_filename not in self._state.get("uploaded_chunks", []):
            if "uploaded_chunks" not in self._state:
                self._state["uploaded_chunks"] = []
            self._state["uploaded_chunks"].append(chunk_filename)
        
        # Remove from failed if present
        if chunk_filename in self._state.get("failed_chunks", []):
            self._state["failed_chunks"].remove(chunk_filename)
        
        self.save()
    
    def mark_failed(self, chunk_filename: str) -> None:
        """Mark a chunk as failed to upload.
        
        Args:
            chunk_filename: Name of chunk file
        """
        if chunk_filename not in self._state.get("failed_chunks", []):
            if "failed_chunks" not in self._state:
                self._state["failed_chunks"] = []
            self._state["failed_chunks"].append(chunk_filename)
        
        self.save()
    
    def is_uploaded(self, chunk_filename: str) -> bool:
        """Check if a chunk has been uploaded.
        
        Args:
            chunk_filename: Name of chunk file
        
        Returns:
            True if chunk is uploaded, False otherwise
        """
        return chunk_filename in self._state.get("uploaded_chunks", [])
    
    def get_uploaded_chunks(self) -> List[str]:
        """Get list of uploaded chunk filenames.
        
        Returns:
            List of chunk filenames
        """
        return self._state.get("uploaded_chunks", [])
    
    def get_failed_chunks(self) -> List[str]:
        """Get list of failed chunk filenames.
        
        Returns:
            List of chunk filenames
        """
        return self._state.get("failed_chunks", [])
    
    def get_pending_chunks(self, all_chunks: List[str]) -> List[str]:
        """Get list of chunks that need to be uploaded.
        
        Args:
            all_chunks: List of all chunk filenames
        
        Returns:
            List of chunk filenames that need uploading
        """
        uploaded = set(self.get_uploaded_chunks())
        return [chunk for chunk in all_chunks if chunk not in uploaded]
    
    def mark_completed(self) -> None:
        """Mark snapshot as completed."""
        self._state["completed"] = True
        self._state["completed_at"] = datetime.now().isoformat()
        self.save()
    
    def is_completed(self) -> bool:
        """Check if snapshot is completed.
        
        Returns:
            True if completed, False otherwise
        """
        return self._state.get("completed", False)
    
    def get_state(self) -> Dict[str, Any]:
        """Get full state dictionary.
        
        Returns:
            State dictionary
        """
        return self._state.copy()
    
    def clear(self) -> None:
        """Clear state (for new snapshot)."""
        self._state = {
            "snapshot_id": self.snapshot_id,
            "created_at": datetime.now().isoformat(),
            "uploaded_chunks": [],
            "failed_chunks": [],
            "completed": False
        }
        self.save()
    
    def delete(self) -> None:
        """Delete state file."""
        if self.state_file.exists():
            self.state_file.unlink()


def load_state(snapshot_id: str, state_file: str) -> UploadState:
    """Load state for a snapshot.
    
    Args:
        snapshot_id: Snapshot ID
        state_file: Path to state file
    
    Returns:
        UploadState instance
    """
    state = UploadState(snapshot_id, state_file)
    state.load()
    return state
