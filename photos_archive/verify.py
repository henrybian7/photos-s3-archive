"""Verification functionality for backups."""

import boto3
from botocore.exceptions import ClientError
from typing import Dict, Any, List, Optional
import logging

from .manifest import load_manifest, get_manifest_filename, calculate_sha256
from .upload import S3Uploader

logger = logging.getLogger(__name__)


class VerifyError(Exception):
    """Verification-related errors."""
    pass


class BackupVerifier:
    """Verifies backup integrity."""
    
    def __init__(
        self,
        profile: str,
        region: str,
        bucket: str,
        prefix: str
    ):
        """Initialize backup verifier.
        
        Args:
            profile: AWS profile name
            region: AWS region
            bucket: S3 bucket name
            prefix: S3 prefix/path
        """
        self.profile = profile
        self.region = region
        self.bucket = bucket
        self.prefix = prefix.rstrip("/") + "/" if prefix else ""
        
        self._session = boto3.Session(profile_name=profile, region_name=region)
        self._s3_client = self._session.client("s3", region_name=region)
    
    def _get_snapshot_folder(self, snapshot_id: str) -> str:
        """Get folder path for a snapshot.
        
        Args:
            snapshot_id: Snapshot ID in format YYYYMMDD_HHMMSS
        
        Returns:
            Folder path using snapshot ID: snapshot_YYYYMMDD_HHMMSS/
        """
        return f"snapshot_{snapshot_id}/"
    
    def _get_s3_key(self, filename: str, snapshot_id: Optional[str] = None) -> str:
        """Get S3 key for a file.
        
        Args:
            filename: Filename
            snapshot_id: Optional snapshot ID for folder structure
        
        Returns:
            S3 key with snapshot folder if snapshot_id provided
        """
        if snapshot_id:
            snapshot_folder = self._get_snapshot_folder(snapshot_id)
            return f"{self.prefix}{snapshot_folder}{filename}"
        return f"{self.prefix}{filename}"
    
    def download_manifest(self, snapshot_id: str, local_path: str) -> Dict[str, Any]:
        """Download manifest from S3.
        
        Args:
            snapshot_id: Snapshot ID
            local_path: Local path to save manifest
        
        Returns:
            Manifest dictionary
        
        Raises:
            VerifyError: If manifest cannot be downloaded
        """
        manifest_filename = get_manifest_filename(snapshot_id)
        s3_key = self._get_s3_key(manifest_filename)
        
        try:
            self._s3_client.download_file(self.bucket, s3_key, local_path)
            return load_manifest(local_path)
        except ClientError as e:
            if e.response["Error"]["Code"] == "404":
                raise VerifyError(f"Manifest not found for snapshot {snapshot_id}")
            raise VerifyError(f"Failed to download manifest: {str(e)}")
    
    def verify_chunk_exists(self, chunk_filename: str, snapshot_id: Optional[str] = None) -> Dict[str, Any]:
        """Verify if a chunk exists in S3 and get its metadata.
        
        Args:
            chunk_filename: Chunk filename
            snapshot_id: Optional snapshot ID for date-based folder structure
        
        Returns:
            Dictionary with verification results
        """
        s3_key = self._get_s3_key(chunk_filename, snapshot_id)
        result = {
            "filename": chunk_filename,
            "exists": False,
            "size": None,
            "etag": None,
            "storage_class": None,
            "error": None
        }
        
        try:
            response = self._s3_client.head_object(Bucket=self.bucket, Key=s3_key)
            result["exists"] = True
            result["size"] = response.get("ContentLength")
            result["etag"] = response.get("ETag", "").strip('"')
            result["storage_class"] = response.get("StorageClass", "STANDARD")
        except ClientError as e:
            if e.response["Error"]["Code"] == "404":
                result["error"] = "Chunk not found"
            else:
                result["error"] = str(e)
        
        return result
    
    def verify_snapshot(
        self,
        snapshot_id: str,
        manifest: Optional[Dict[str, Any]] = None,
        download_sample: bool = False,
        sample_size: int = 3
    ) -> Dict[str, Any]:
        """Verify a snapshot backup.
        
        Args:
            snapshot_id: Snapshot ID
            manifest: Optional manifest dictionary (will download if not provided)
            download_sample: Whether to download and verify sample chunks
            sample_size: Number of sample chunks to verify
        
        Returns:
            Dictionary with verification results
        """
        result = {
            "snapshot_id": snapshot_id,
            "manifest_found": False,
            "chunks_verified": [],
            "chunks_missing": [],
            "chunks_size_mismatch": [],
            "chunks_checksum_mismatch": [],
            "sample_verified": [],
            "sample_failed": [],
            "all_valid": False
        }
        
        # Download manifest if not provided
        if manifest is None:
            import tempfile
            with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as f:
                temp_manifest_path = f.name
            
            try:
                manifest = self.download_manifest(snapshot_id, temp_manifest_path)
                result["manifest_found"] = True
            except VerifyError as e:
                result["error"] = str(e)
                return result
            finally:
                import os
                try:
                    os.unlink(temp_manifest_path)
                except:
                    pass
        else:
            result["manifest_found"] = True
        
        # Verify each chunk
        chunks = manifest.get("chunks", [])
        for chunk_info in chunks:
            chunk_filename = chunk_info["filename"]
            expected_size = chunk_info["size"]
            expected_checksum = chunk_info["sha256"]
            
            chunk_result = self.verify_chunk_exists(chunk_filename, snapshot_id)
            
            if not chunk_result["exists"]:
                result["chunks_missing"].append(chunk_filename)
            elif chunk_result["size"] != expected_size:
                result["chunks_size_mismatch"].append({
                    "filename": chunk_filename,
                    "expected": expected_size,
                    "actual": chunk_result["size"]
                })
            else:
                result["chunks_verified"].append(chunk_filename)
        
        # Download and verify sample chunks if requested
        if download_sample and result["chunks_verified"]:
            import tempfile
            import random
            
            sample_chunks = random.sample(
                result["chunks_verified"],
                min(sample_size, len(result["chunks_verified"]))
            )
            
            for chunk_filename in sample_chunks:
                chunk_info = next(
                    (c for c in chunks if c["filename"] == chunk_filename),
                    None
                )
                
                if chunk_info:
                    expected_checksum = chunk_info["sha256"]
                    
                    # Download chunk
                    with tempfile.NamedTemporaryFile(delete=False) as f:
                        temp_chunk_path = f.name
                    
                    try:
                        s3_key = self._get_s3_key(chunk_filename, snapshot_id)
                        self._s3_client.download_file(
                            self.bucket,
                            s3_key,
                            temp_chunk_path
                        )
                        
                        # Verify checksum
                        actual_checksum = calculate_sha256(temp_chunk_path)
                        
                        if actual_checksum == expected_checksum:
                            result["sample_verified"].append(chunk_filename)
                        else:
                            result["sample_failed"].append({
                                "filename": chunk_filename,
                                "expected": expected_checksum,
                                "actual": actual_checksum
                            })
                    except Exception as e:
                        result["sample_failed"].append({
                            "filename": chunk_filename,
                            "error": str(e)
                        })
                    finally:
                        import os
                        try:
                            os.unlink(temp_chunk_path)
                        except:
                            pass
        
        # Determine if all valid
        result["all_valid"] = (
            result["manifest_found"] and
            len(result["chunks_missing"]) == 0 and
            len(result["chunks_size_mismatch"]) == 0 and
            (not download_sample or len(result["sample_failed"]) == 0)
        )
        
        return result
    
    def list_snapshots(self) -> List[Dict[str, Any]]:
        """List all available snapshots in S3.
        
        Returns:
            List of snapshot information dictionaries
        """
        snapshots = []
        prefix = self.prefix
        
        try:
            paginator = self._s3_client.get_paginator("list_objects_v2")
            pages = paginator.paginate(Bucket=self.bucket, Prefix=prefix)
            
            for page in pages:
                for obj in page.get("Contents", []):
                    key = obj["Key"]
                    if key.endswith("_manifest.json"):
                        # Extract snapshot ID from manifest filename
                        filename = key.split("/")[-1]
                        snapshot_id = filename.replace("snapshot_", "").replace("_manifest.json", "")
                        
                        snapshots.append({
                            "snapshot_id": snapshot_id,
                            "manifest_key": key,
                            "created": obj.get("LastModified"),
                            "size": obj.get("Size")
                        })
        
        except Exception as e:
            logger.error(f"Failed to list snapshots: {e}")
        
        # Sort by creation time (newest first)
        snapshots.sort(key=lambda x: x.get("created", ""), reverse=True)
        
        return snapshots
