"""Tests for configuration module."""

import pytest
import tempfile
import yaml
from pathlib import Path

from photos_archive.config import Config, find_config_file, get_default_config_path


def test_config_from_dict():
    """Test creating config from dictionary."""
    config_dict = {
        "photos": {
            "library_path": "~/Pictures/Photos Library.photoslibrary"
        },
        "backup": {
            "chunk_size_gb": 1.0,
            "compression": "gzip",
            "temp_dir": "~/.temp",
            "cleanup_temp": True
        },
        "aws": {
            "profile": "default",
            "region": "us-east-1",
            "bucket": "test-bucket",
            "prefix": "backups/",
            "storage_class": "DEEP_ARCHIVE",
            "encryption": "AES256"
        },
        "manifest": {
            "format": "json",
            "store_in_s3": True,
            "local_path": "~/.manifests"
        },
        "state": {
            "file": "~/.state.json",
            "store_in_s3": False
        },
        "logging": {
            "level": "INFO",
            "file": "~/.log"
        }
    }
    
    config = Config.from_dict(config_dict)
    
    assert config.photos.library_path
    assert config.backup.chunk_size_gb == 1.0
    assert config.aws.bucket == "test-bucket"
    assert config.aws.storage_class == "DEEP_ARCHIVE"


def test_config_save_and_load(tmp_path):
    """Test saving and loading config."""
    config_dict = {
        "photos": {"library_path": "~/test/library.photoslibrary"},
        "backup": {
            "chunk_size_gb": 1.0,
            "compression": "gzip",
            "temp_dir": "~/.temp",
            "cleanup_temp": True
        },
        "aws": {
            "profile": "default",
            "region": "us-east-1",
            "bucket": "test-bucket",
            "prefix": "backups/",
            "storage_class": "DEEP_ARCHIVE",
            "encryption": "AES256"
        },
        "manifest": {
            "format": "json",
            "store_in_s3": True,
            "local_path": "~/.manifests"
        },
        "state": {
            "file": "~/.state.json",
            "store_in_s3": False
        },
        "logging": {
            "level": "INFO",
            "file": "~/.log"
        }
    }
    
    config = Config.from_dict(config_dict)
    
    config_path = tmp_path / "config.yaml"
    config.save(str(config_path))
    
    assert config_path.exists()
    
    loaded_config = Config.from_file(str(config_path))
    assert loaded_config.aws.bucket == "test-bucket"
    assert loaded_config.backup.chunk_size_gb == 1.0


def test_config_validation(tmp_path):
    """Test config validation."""
    config_dict = {
        "photos": {"library_path": str(tmp_path / "nonexistent.photoslibrary")},
        "backup": {
            "chunk_size_gb": 1.0,
            "compression": "gzip",
            "temp_dir": "~/.temp",
            "cleanup_temp": True
        },
        "aws": {
            "profile": "default",
            "region": "us-east-1",
            "bucket": "test-bucket",
            "prefix": "backups/",
            "storage_class": "DEEP_ARCHIVE",
            "encryption": "AES256"
        },
        "manifest": {
            "format": "json",
            "store_in_s3": True,
            "local_path": "~/.manifests"
        },
        "state": {
            "file": "~/.state.json",
            "store_in_s3": False
        },
        "logging": {
            "level": "INFO",
            "file": "~/.log"
        }
    }
    
    config = Config.from_dict(config_dict)
    
    # Should raise validation error for nonexistent library
    with pytest.raises(ValueError):
        config.validate()


def test_get_default_config_path():
    """Test default config path."""
    path = get_default_config_path()
    assert "photos_archive_config.yaml" in str(path)
