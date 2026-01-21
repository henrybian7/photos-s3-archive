"""Manifest generation and verification."""

import hashlib
import json
from pathlib import Path
from typing import List, Dict, Any, Optional
from datetime import datetime


class ManifestError(Exception):
    """Manifest-related errors."""
    pass


def calculate_sha256(file_path: str) -> str:
    """Calculate SHA256 checksum of a file.
    
    Args:
        file_path: Path to file
    
    Returns:
        SHA256 hex digest
    """
    sha256_hash = hashlib.sha256()
    with open(file_path, "rb") as f:
        for byte_block in iter(lambda: f.read(4096), b""):
            sha256_hash.update(byte_block)
    return sha256_hash.hexdigest()


def generate_manifest(
    chunk_files: List[str],
    snapshot_id: str,
    library_path: str,
    library_size: Optional[int] = None
) -> Dict[str, Any]:
    """Generate manifest for a snapshot.
    
    Args:
        chunk_files: List of chunk file paths
        snapshot_id: Snapshot ID
        library_path: Original library path
        library_size: Optional library size in bytes
    
    Returns:
        Manifest dictionary
    """
    chunks = []
    total_size = 0
    
    for chunk_file in sorted(chunk_files):
        chunk_path = Path(chunk_file)
        if not chunk_path.exists():
            raise ManifestError(f"Chunk file not found: {chunk_file}")
        
        file_size = chunk_path.stat().st_size
        checksum = calculate_sha256(str(chunk_path))
        total_size += file_size
        
        chunks.append({
            "filename": chunk_path.name,
            "size": file_size,
            "sha256": checksum
        })
    
    if library_size is None:
        library_path_obj = Path(library_path)
        if library_path_obj.exists():
            library_size = library_path_obj.stat().st_size
    
    manifest = {
        "snapshot_id": snapshot_id,
        "created_at": datetime.now().isoformat(),
        "library_path": str(library_path),
        "library_size": library_size,
        "total_chunks": len(chunks),
        "total_size": total_size,
        "chunks": chunks
    }
    
    return manifest


def save_manifest(manifest: Dict[str, Any], output_path: str) -> None:
    """Save manifest to JSON file.
    
    Args:
        manifest: Manifest dictionary
        output_path: Path where manifest will be saved
    """
    output_path = Path(output_path).expanduser()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2, sort_keys=False)


def load_manifest(manifest_path: str) -> Dict[str, Any]:
    """Load manifest from JSON file.
    
    Args:
        manifest_path: Path to manifest file
    
    Returns:
        Manifest dictionary
    
    Raises:
        ManifestError: If manifest cannot be loaded
    """
    manifest_path = Path(manifest_path).expanduser()
    
    if not manifest_path.exists():
        raise ManifestError(f"Manifest not found: {manifest_path}")
    
    try:
        with open(manifest_path, "r", encoding="utf-8") as f:
            return json.load(f)
    except json.JSONDecodeError as e:
        raise ManifestError(f"Invalid manifest JSON: {str(e)}")


def get_manifest_filename(snapshot_id: str) -> str:
    """Get manifest filename for a snapshot.
    
    Args:
        snapshot_id: Snapshot ID
    
    Returns:
        Manifest filename
    """
    return f"snapshot_{snapshot_id}_manifest.json"


def verify_chunk(chunk_path: str, expected_checksum: str) -> bool:
    """Verify a chunk file against expected checksum.
    
    Args:
        chunk_path: Path to chunk file
        expected_checksum: Expected SHA256 checksum
    
    Returns:
        True if checksum matches, False otherwise
    """
    try:
        actual_checksum = calculate_sha256(chunk_path)
        return actual_checksum == expected_checksum
    except Exception:
        return False


def verify_manifest(manifest: Dict[str, Any], chunk_dir: str) -> Dict[str, Any]:
    """Verify all chunks in manifest.
    
    Args:
        manifest: Manifest dictionary
        chunk_dir: Directory containing chunks
    
    Returns:
        Dictionary with verification results
    """
    chunk_dir = Path(chunk_dir).expanduser()
    results = {
        "valid": [],
        "invalid": [],
        "missing": []
    }
    
    for chunk_info in manifest.get("chunks", []):
        chunk_filename = chunk_info["filename"]
        chunk_path = chunk_dir / chunk_filename
        expected_checksum = chunk_info["sha256"]
        
        if not chunk_path.exists():
            results["missing"].append(chunk_filename)
        elif verify_chunk(str(chunk_path), expected_checksum):
            results["valid"].append(chunk_filename)
        else:
            results["invalid"].append(chunk_filename)
    
    return results
