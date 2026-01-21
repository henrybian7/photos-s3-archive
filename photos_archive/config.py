"""Configuration management for photos-s3-archive."""

import os
import yaml
from pathlib import Path
from typing import Optional, Dict, Any
from dataclasses import dataclass


@dataclass
class PhotosConfig:
    """Photos library configuration."""
    library_path: str


@dataclass
class BackupConfig:
    """Backup settings."""
    chunk_size_gb: float
    compression: str
    temp_dir: str
    cleanup_temp: bool


@dataclass
class AWSConfig:
    """AWS configuration."""
    profile: str
    region: str
    bucket: str
    prefix: str
    storage_class: str
    encryption: str


@dataclass
class ManifestConfig:
    """Manifest configuration."""
    format: str
    store_in_s3: bool
    local_path: str


@dataclass
class StateConfig:
    """State tracking configuration."""
    file: str
    store_in_s3: bool


@dataclass
class LoggingConfig:
    """Logging configuration."""
    level: str
    file: str


@dataclass
class Config:
    """Main configuration class."""
    photos: PhotosConfig
    backup: BackupConfig
    aws: AWSConfig
    manifest: ManifestConfig
    state: StateConfig
    logging: LoggingConfig

    @classmethod
    def from_file(cls, config_path: str) -> "Config":
        """Load configuration from YAML file."""
        config_path = Path(config_path).expanduser().resolve()
        
        if not config_path.exists():
            raise FileNotFoundError(f"Configuration file not found: {config_path}")
        
        with open(config_path, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f)
        
        return cls.from_dict(data)
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Config":
        """Create Config from dictionary."""
        # Expand user paths
        def expand_path(path: str) -> str:
            return str(Path(path).expanduser().resolve())
        
        photos_data = data.get("photos", {})
        backup_data = data.get("backup", {})
        aws_data = data.get("aws", {})
        manifest_data = data.get("manifest", {})
        state_data = data.get("state", {})
        logging_data = data.get("logging", {})
        
        return cls(
            photos=PhotosConfig(
                library_path=expand_path(photos_data.get("library_path", "~/Pictures/Photos Library.photoslibrary"))
            ),
            backup=BackupConfig(
                chunk_size_gb=backup_data.get("chunk_size_gb", 1.0),
                compression=backup_data.get("compression", "gzip"),
                temp_dir=expand_path(backup_data.get("temp_dir", "~/.photos_archive_temp")),
                cleanup_temp=backup_data.get("cleanup_temp", True)
            ),
            aws=AWSConfig(
                profile=aws_data.get("profile", "default"),
                region=aws_data.get("region", "us-east-1"),
                bucket=aws_data.get("bucket", ""),
                prefix=aws_data.get("prefix", "backups/"),
                storage_class=aws_data.get("storage_class", "DEEP_ARCHIVE"),
                encryption=aws_data.get("encryption", "AES256")
            ),
            manifest=ManifestConfig(
                format=manifest_data.get("format", "json"),
                store_in_s3=manifest_data.get("store_in_s3", True),
                local_path=expand_path(manifest_data.get("local_path", "~/.photos_archive_manifests"))
            ),
            state=StateConfig(
                file=expand_path(state_data.get("file", "~/.photos_archive_state.json")),
                store_in_s3=state_data.get("store_in_s3", False)
            ),
            logging=LoggingConfig(
                level=logging_data.get("level", "INFO"),
                file=expand_path(logging_data.get("file", "~/.photos_archive.log"))
            )
        )
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert Config to dictionary."""
        return {
            "photos": {
                "library_path": self.photos.library_path
            },
            "backup": {
                "chunk_size_gb": self.backup.chunk_size_gb,
                "compression": self.backup.compression,
                "temp_dir": self.backup.temp_dir,
                "cleanup_temp": self.backup.cleanup_temp
            },
            "aws": {
                "profile": self.aws.profile,
                "region": self.aws.region,
                "bucket": self.aws.bucket,
                "prefix": self.aws.prefix,
                "storage_class": self.aws.storage_class,
                "encryption": self.aws.encryption
            },
            "manifest": {
                "format": self.manifest.format,
                "store_in_s3": self.manifest.store_in_s3,
                "local_path": self.manifest.local_path
            },
            "state": {
                "file": self.state.file,
                "store_in_s3": self.state.store_in_s3
            },
            "logging": {
                "level": self.logging.level,
                "file": self.logging.file
            }
        }
    
    def save(self, config_path: str) -> None:
        """Save configuration to YAML file."""
        config_path = Path(config_path).expanduser().resolve()
        config_path.parent.mkdir(parents=True, exist_ok=True)
        
        with open(config_path, "w", encoding="utf-8") as f:
            yaml.dump(self.to_dict(), f, default_flow_style=False, sort_keys=False)
    
    def validate(self) -> None:
        """Validate configuration."""
        errors = []
        
        # Validate photos library path
        if not os.path.exists(self.photos.library_path):
            errors.append(f"Photos library not found: {self.photos.library_path}")
        
        # Validate compression
        if self.backup.compression not in ["gzip", "zstd"]:
            errors.append(f"Invalid compression: {self.backup.compression}. Must be 'gzip' or 'zstd'")
        
        # Validate chunk size
        if self.backup.chunk_size_gb <= 0:
            errors.append("Chunk size must be greater than 0")
        
        # Validate storage class
        valid_storage_classes = ["STANDARD", "STANDARD_IA", "ONEZONE_IA", "REDUCED_REDUNDANCY", 
                                "GLACIER", "DEEP_ARCHIVE", "INTELLIGENT_TIERING"]
        if self.aws.storage_class not in valid_storage_classes:
            errors.append(f"Invalid storage class: {self.aws.storage_class}")
        
        # Validate bucket name
        if not self.aws.bucket:
            errors.append("AWS bucket name is required")
        
        if errors:
            raise ValueError("Configuration validation failed:\n" + "\n".join(f"  - {e}" for e in errors))


def find_config_file() -> Optional[Path]:
    """Find configuration file in common locations."""
    possible_locations = [
        Path.home() / ".photos_archive_config.yaml",
        Path.home() / ".config" / "photos_archive" / "config.yaml",
        Path.cwd() / "config.yaml",
    ]
    
    for location in possible_locations:
        if location.exists():
            return location
    
    return None


def get_default_config_path() -> Path:
    """Get default configuration file path."""
    return Path.home() / ".photos_archive_config.yaml"
