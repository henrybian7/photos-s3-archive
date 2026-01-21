"""Restore functionality for downloading and reconstructing library."""

import boto3
from botocore.exceptions import ClientError
from pathlib import Path
from typing import Optional, Callable, Dict, Any
import tarfile
import logging
import tempfile
import os

from .manifest import load_manifest, get_manifest_filename, verify_chunk
from .verify import BackupVerifier

logger = logging.getLogger(__name__)


class RestoreError(Exception):
    """Restore-related errors."""
    pass


class LibraryRestorer:
    """Handles library restoration from S3."""
    
    def __init__(
        self,
        profile: str,
        region: str,
        bucket: str,
        prefix: str
    ):
        """Initialize library restorer.
        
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
        self._verifier = BackupVerifier(profile, region, bucket, prefix)
    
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
    
    def _check_glacier_retrieval(self, s3_key: str) -> bool:
        """Check if object requires Glacier retrieval.
        
        Args:
            s3_key: S3 key
        
        Returns:
            True if retrieval is needed, False otherwise
        """
        try:
            response = self._s3_client.head_object(Bucket=self.bucket, Key=s3_key)
            storage_class = response.get("StorageClass", "")
            
            if storage_class in ["GLACIER", "DEEP_ARCHIVE"]:
                restore_status = response.get("Restore")
                if restore_status is None or "ongoing-request" in restore_status:
                    return True
        
        except ClientError:
            pass
        
        return False
    
    def _request_glacier_retrieval(self, s3_key: str, tier: str = "Expedited") -> None:
        """Request Glacier retrieval for an object.
        
        Args:
            s3_key: S3 key
            tier: Retrieval tier (Expedited, Standard, Bulk)
        
        Raises:
            RestoreError: If retrieval request fails
        """
        try:
            self._s3_client.restore_object(
                Bucket=self.bucket,
                Key=s3_key,
                RestoreRequest={
                    "Days": 7,
                    "GlacierJobParameters": {
                        "Tier": tier
                    }
                }
            )
            logger.info(f"Requested {tier} retrieval for {s3_key}")
        except ClientError as e:
            if e.response["Error"]["Code"] == "RestoreAlreadyInProgress":
                logger.info(f"Retrieval already in progress for {s3_key}")
            else:
                raise RestoreError(f"Failed to request retrieval: {str(e)}")
    
    def download_chunk(
        self,
        chunk_filename: str,
        output_path: str,
        snapshot_id: Optional[str] = None,
        progress_callback: Optional[Callable[[int, int], None]] = None
    ) -> bool:
        """Download a chunk from S3.
        
        Args:
            chunk_filename: Chunk filename
            output_path: Local path to save chunk
            progress_callback: Optional progress callback
        
        Returns:
            True if successful, False otherwise
        
        Raises:
            RestoreError: If download fails
        """
        # Extract snapshot_id from chunk filename if not provided
        # Format: snapshot_YYYYMMDD_HHMMSS_chunk001.tar.gz
        if snapshot_id is None:
            parts = chunk_filename.split("_")
            if len(parts) >= 3:
                snapshot_id = f"{parts[1]}_{parts[2].split('.')[0]}"
        
        if snapshot_id is None:
            raise RestoreError("snapshot_id is required and could not be extracted from filename")
        
        s3_key = self._get_s3_key(chunk_filename, snapshot_id)
        output_path = Path(output_path).expanduser()
        output_path.parent.mkdir(parents=True, exist_ok=True)
        
        # Check if Glacier retrieval is needed
        if self._check_glacier_retrieval(s3_key):
            logger.warning(f"Chunk {chunk_filename} is in Glacier storage. Requesting retrieval...")
            self._request_glacier_retrieval(s3_key)
            raise RestoreError(
                f"Chunk {chunk_filename} requires Glacier retrieval. "
                "Please wait for retrieval to complete and try again."
            )
        
        try:
            self._s3_client.download_file(
                self.bucket,
                s3_key,
                str(output_path)
            )
            
            if progress_callback:
                file_size = output_path.stat().st_size
                progress_callback(file_size, file_size)
            
            return True
        
        except ClientError as e:
            if e.response["Error"]["Code"] == "InvalidObjectState":
                raise RestoreError(
                    f"Chunk {chunk_filename} is still being retrieved from Glacier. "
                    "Please wait and try again."
                )
            raise RestoreError(f"Failed to download chunk: {str(e)}")
    
    def download_manifest(
        self,
        snapshot_id: str,
        output_path: str
    ) -> Dict[str, Any]:
        """Download manifest for a snapshot.
        
        Args:
            snapshot_id: Snapshot ID
            output_path: Local path to save manifest
        
        Returns:
            Manifest dictionary
        
        Raises:
            RestoreError: If download fails
        """
        manifest_filename = get_manifest_filename(snapshot_id)
        manifest_path = Path(output_path).expanduser()
        manifest_path.parent.mkdir(parents=True, exist_ok=True)
        
        try:
            manifest = self._verifier.download_manifest(snapshot_id, str(manifest_path))
            return manifest
        except Exception as e:
            raise RestoreError(f"Failed to download manifest: {str(e)}")
    
    def restore_library(
        self,
        snapshot_id: str,
        output_dir: str,
        progress_callback: Optional[Callable[[str, int, int], None]] = None,
        verify_checksums: bool = True
    ) -> str:
        """Restore library from snapshot.
        
        Args:
            snapshot_id: Snapshot ID to restore
            output_dir: Directory where library will be restored
            progress_callback: Optional progress callback (chunk_name, downloaded, total)
            verify_checksums: Whether to verify chunk checksums
        
        Returns:
            Path to restored library
        
        Raises:
            RestoreError: If restore fails
        """
        output_dir = Path(output_dir).expanduser()
        output_dir.mkdir(parents=True, exist_ok=True)
        
        # Download manifest
        logger.info(f"Downloading manifest for snapshot {snapshot_id}")
        with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as f:
            temp_manifest_path = f.name
        
        try:
            manifest = self.download_manifest(snapshot_id, temp_manifest_path)
        finally:
            try:
                os.unlink(temp_manifest_path)
            except:
                pass
        
        chunks = manifest.get("chunks", [])
        if not chunks:
            raise RestoreError("Manifest contains no chunks")
        
        # Download chunks
        logger.info(f"Downloading {len(chunks)} chunks")
        chunk_dir = output_dir / f"chunks_{snapshot_id}"
        chunk_dir.mkdir(exist_ok=True)
        
        downloaded_chunks = []
        
        for i, chunk_info in enumerate(chunks, 1):
            chunk_filename = chunk_info["filename"]
            chunk_path = chunk_dir / chunk_filename
            
            logger.info(f"Downloading chunk {i}/{len(chunks)}: {chunk_filename}")
            
            try:
                self.download_chunk(chunk_filename, str(chunk_path), snapshot_id)
                
                # Verify checksum if requested
                if verify_checksums:
                    expected_checksum = chunk_info["sha256"]
                    if not verify_chunk(str(chunk_path), expected_checksum):
                        raise RestoreError(
                            f"Checksum verification failed for {chunk_filename}"
                        )
                
                downloaded_chunks.append(chunk_path)
                
                if progress_callback:
                    progress_callback(chunk_filename, i, len(chunks))
            
            except RestoreError:
                raise
            except Exception as e:
                raise RestoreError(f"Failed to download chunk {chunk_filename}: {str(e)}")
        
        # Reconstruct archive
        logger.info("Reconstructing archive")
        archive_path = output_dir / f"snapshot_{snapshot_id}.tar.gz"
        
        try:
            with open(archive_path, "wb") as outfile:
                for chunk_path in sorted(downloaded_chunks):
                    with open(chunk_path, "rb") as infile:
                        while True:
                            data = infile.read(1024 * 1024)  # 1MB chunks
                            if not data:
                                break
                            outfile.write(data)
        except Exception as e:
            raise RestoreError(f"Failed to reconstruct archive: {str(e)}")
        
        # Extract archive
        logger.info("Extracting archive")
        library_name = Path(manifest.get("library_path", "Photos Library.photoslibrary")).name
        library_path = output_dir / library_name
        
        try:
            with tarfile.open(archive_path, "r:gz") as tar:
                tar.extractall(path=output_dir)
            
            # Find extracted library
            extracted_library = output_dir / library_name
            if not extracted_library.exists():
                # Try to find it in subdirectories
                for item in output_dir.iterdir():
                    if item.is_dir() and item.name.endswith(".photoslibrary"):
                        extracted_library = item
                        break
            
            if not extracted_library.exists():
                raise RestoreError("Failed to find extracted library")
            
            # Move to final location if needed
            if extracted_library != library_path:
                if library_path.exists():
                    import shutil
                    shutil.rmtree(library_path)
                extracted_library.rename(library_path)
        
        except Exception as e:
            raise RestoreError(f"Failed to extract archive: {str(e)}")
        
        # Clean up
        try:
            archive_path.unlink()
            import shutil
            shutil.rmtree(chunk_dir)
        except:
            pass
        
        logger.info(f"Library restored to: {library_path}")
        return str(library_path)
