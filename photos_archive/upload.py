"""S3 upload functionality with resume support."""

import boto3
from botocore.exceptions import ClientError
from pathlib import Path
from typing import List, Optional, Callable, Dict
import time
import logging

from .state import UploadState
from .manifest import get_manifest_filename

logger = logging.getLogger(__name__)


class UploadError(Exception):
    """Upload-related errors."""
    pass


class S3Uploader:
    """Handles S3 uploads with resume capability."""
    
    def __init__(
        self,
        profile: str,
        region: str,
        bucket: str,
        prefix: str,
        storage_class: str,
        encryption: str = "AES256"
    ):
        """Initialize S3 uploader.
        
        Args:
            profile: AWS profile name
            region: AWS region
            bucket: S3 bucket name
            prefix: S3 prefix/path
            storage_class: S3 storage class
            encryption: Encryption method (AES256 or aws:kms)
        """
        self.profile = profile
        self.region = region
        self.bucket = bucket
        self.prefix = prefix.rstrip("/") + "/" if prefix else ""
        self.storage_class = storage_class
        self.encryption = encryption
        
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
            filename: Local filename
            snapshot_id: Optional snapshot ID for folder structure
        
        Returns:
            S3 key with snapshot folder if snapshot_id provided
        """
        if snapshot_id:
            snapshot_folder = self._get_snapshot_folder(snapshot_id)
            return f"{self.prefix}{snapshot_folder}{filename}"
        return f"{self.prefix}{filename}"
    
    def upload_file(
        self,
        file_path: str,
        s3_key: Optional[str] = None,
        progress_callback: Optional[Callable[[int, int], None]] = None
    ) -> bool:
        """Upload a single file to S3.
        
        Args:
            file_path: Path to file to upload
            s3_key: Optional S3 key (defaults to filename)
            progress_callback: Optional callback for progress (bytes_uploaded, total_bytes)
        
        Returns:
            True if successful, False otherwise
        
        Raises:
            UploadError: If upload fails
        """
        file_path = Path(file_path).expanduser().resolve()
        
        if not file_path.exists():
            raise UploadError(f"File not found: {file_path}")
        
        if s3_key is None:
            s3_key = self._get_s3_key(file_path.name)
        
        file_size = file_path.stat().st_size
        
        try:
            # Use multipart upload for large files (>100MB)
            if file_size > 100 * 1024 * 1024:
                return self._upload_multipart(file_path, s3_key, progress_callback)
            else:
                return self._upload_simple(file_path, s3_key, progress_callback)
        
        except Exception as e:
            raise UploadError(f"Failed to upload {file_path.name}: {str(e)}")
    
    def _upload_simple(
        self,
        file_path: Path,
        s3_key: str,
        progress_callback: Optional[Callable[[int, int], None]] = None
    ) -> bool:
        """Upload file using simple put_object (for smaller files).
        
        Args:
            file_path: Path to file
            s3_key: S3 key
            progress_callback: Optional progress callback
        
        Returns:
            True if successful
        """
        extra_args = {
            "ServerSideEncryption": self.encryption
        }
        
        if self.storage_class != "STANDARD":
            extra_args["StorageClass"] = self.storage_class
        
        try:
            self._s3_client.upload_file(
                str(file_path),
                self.bucket,
                s3_key,
                ExtraArgs=extra_args
            )
            
            if progress_callback:
                file_size = file_path.stat().st_size
                progress_callback(file_size, file_size)
            
            return True
        
        except ClientError as e:
            logger.error(f"Upload failed: {e}")
            return False
    
    def _upload_multipart(
        self,
        file_path: Path,
        s3_key: str,
        progress_callback: Optional[Callable[[int, int], None]] = None
    ) -> bool:
        """Upload file using multipart upload (for larger files).
        
        Args:
            file_path: Path to file
            s3_key: S3 key
            progress_callback: Optional progress callback
        
        Returns:
            True if successful
        """
        file_size = file_path.stat().st_size
        chunk_size = 100 * 1024 * 1024  # 100MB chunks
        part_num = 1
        parts = []
        
        try:
            # Create multipart upload
            extra_args = {
                "ServerSideEncryption": self.encryption
            }
            
            if self.storage_class != "STANDARD":
                extra_args["StorageClass"] = self.storage_class
            
            upload_id = self._s3_client.create_multipart_upload(
                Bucket=self.bucket,
                Key=s3_key,
                **extra_args
            )["UploadId"]
            
            # Upload parts
            with open(file_path, "rb") as f:
                bytes_uploaded = 0
                
                while True:
                    chunk = f.read(chunk_size)
                    if not chunk:
                        break
                    
                    part_response = self._s3_client.upload_part(
                        Bucket=self.bucket,
                        Key=s3_key,
                        PartNumber=part_num,
                        UploadId=upload_id,
                        Body=chunk
                    )
                    
                    parts.append({
                        "ETag": part_response["ETag"],
                        "PartNumber": part_num
                    })
                    
                    bytes_uploaded += len(chunk)
                    if progress_callback:
                        progress_callback(bytes_uploaded, file_size)
                    
                    part_num += 1
            
            # Complete multipart upload
            self._s3_client.complete_multipart_upload(
                Bucket=self.bucket,
                Key=s3_key,
                UploadId=upload_id,
                MultipartUpload={"Parts": parts}
            )
            
            return True
        
        except Exception as e:
            # Abort multipart upload on error
            try:
                self._s3_client.abort_multipart_upload(
                    Bucket=self.bucket,
                    Key=s3_key,
                    UploadId=upload_id
                )
            except:
                pass
            
            logger.error(f"Multipart upload failed: {e}")
            return False
    
    def upload_chunks(
        self,
        chunk_files: List[str],
        snapshot_id: str,
        state: UploadState,
        progress_callback: Optional[Callable[[str, int, int], None]] = None,
        max_retries: int = 3
    ) -> Dict[str, bool]:
        """Upload chunks with resume support.
        
        Args:
            chunk_files: List of chunk file paths
            snapshot_id: Snapshot ID
            state: UploadState instance
            progress_callback: Optional callback (chunk_name, uploaded, total)
            max_retries: Maximum retry attempts for failed chunks
        
        Returns:
            Dictionary mapping chunk filenames to success status
        """
        results = {}
        chunk_filenames = [Path(f).name for f in chunk_files]
        
        # Get chunks that need uploading
        pending_chunks = state.get_pending_chunks(chunk_filenames)
        
        if not pending_chunks:
            logger.info("All chunks already uploaded")
            return {chunk: True for chunk in chunk_filenames}
        
        logger.info(f"Uploading {len(pending_chunks)} chunks (out of {len(chunk_filenames)} total)")
        
        for chunk_file in chunk_files:
            chunk_filename = Path(chunk_file).name
            
            # Skip if already uploaded
            if state.is_uploaded(chunk_filename):
                results[chunk_filename] = True
                if progress_callback:
                    progress_callback(chunk_filename, len(results), len(chunk_files))
                continue
            
            # Upload with retries
            success = False
            for attempt in range(max_retries):
                try:
                    s3_key = self._get_s3_key(chunk_filename, snapshot_id)
                    
                    if self.upload_file(chunk_file, s3_key):
                        state.mark_uploaded(chunk_filename)
                        success = True
                        logger.info(f"Uploaded {chunk_filename}")
                        break
                    else:
                        logger.warning(f"Upload attempt {attempt + 1} failed for {chunk_filename}")
                        if attempt < max_retries - 1:
                            time.sleep(2 ** attempt)  # Exponential backoff
                
                except Exception as e:
                    logger.error(f"Error uploading {chunk_filename}: {e}")
                    if attempt < max_retries - 1:
                        time.sleep(2 ** attempt)
            
            if not success:
                state.mark_failed(chunk_filename)
                logger.error(f"Failed to upload {chunk_filename} after {max_retries} attempts")
            
            results[chunk_filename] = success
            
            if progress_callback:
                progress_callback(chunk_filename, len(results), len(chunk_files))
        
        return results
    
    def upload_manifest(
        self,
        manifest_path: str,
        snapshot_id: str
    ) -> bool:
        """Upload manifest file.
        
        Manifest files are always uploaded with STANDARD storage class
        for quick access, regardless of the configured storage class for chunks.
        
        Args:
            manifest_path: Path to manifest file
            snapshot_id: Snapshot ID
        
        Returns:
            True if successful, False otherwise
        """
        manifest_filename = get_manifest_filename(snapshot_id)
        s3_key = self._get_s3_key(manifest_filename, snapshot_id)
        manifest_path_obj = Path(manifest_path).expanduser().resolve()
        
        if not manifest_path_obj.exists():
            logger.error(f"Manifest file not found: {manifest_path}")
            return False
        
        try:
            # Always use STANDARD storage class for manifest files
            extra_args = {
                "ServerSideEncryption": self.encryption,
                "StorageClass": "STANDARD"  # Always STANDARD for quick access
            }
            
            self._s3_client.upload_file(
                str(manifest_path_obj),
                self.bucket,
                s3_key,
                ExtraArgs=extra_args
            )
            
            logger.info(f"Manifest uploaded to {s3_key} (STANDARD storage class)")
            return True
        
        except Exception as e:
            logger.error(f"Failed to upload manifest: {e}")
            return False
    
    def file_exists(self, filename: str) -> bool:
        """Check if a file exists in S3.
        
        Args:
            filename: Filename to check
        
        Returns:
            True if file exists, False otherwise
        """
        s3_key = self._get_s3_key(filename)
        
        try:
            self._s3_client.head_object(Bucket=self.bucket, Key=s3_key)
            return True
        except ClientError as e:
            if e.response["Error"]["Code"] == "404":
                return False
            raise
