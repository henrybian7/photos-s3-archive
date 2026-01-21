#!/usr/bin/env python3
"""Setup script for photos-s3-archive."""

from setuptools import setup, find_packages

with open("README.md", "r", encoding="utf-8") as fh:
    long_description = fh.read()

with open("requirements.txt", "r", encoding="utf-8") as fh:
    requirements = [line.strip() for line in fh if line.strip() and not line.startswith("#")]

setup(
    name="photos-s3-archive",
    version="0.1.0",
    author="",
    description="A tool for backing up Apple Photos library to AWS S3",
    long_description=long_description,
    long_description_content_type="text/markdown",
    url="https://github.com/yourusername/photos-s3-archive",
    project_urls={
        "Bug Reports": "https://github.com/yourusername/photos-s3-archive/issues",
        "Source": "https://github.com/yourusername/photos-s3-archive",
        "Documentation": "https://github.com/yourusername/photos-s3-archive#readme",
    },
    packages=find_packages(),
    classifiers=[
        "Development Status :: 3 - Alpha",
        "Intended Audience :: End Users/Desktop",
        "Topic :: System :: Archiving :: Backup",
        "License :: OSI Approved :: MIT License",
        "Programming Language :: Python :: 3",
        "Programming Language :: Python :: 3.9",
        "Programming Language :: Python :: 3.10",
        "Programming Language :: Python :: 3.11",
        "Programming Language :: Python :: 3.12",
    ],
    python_requires=">=3.9",
    install_requires=requirements,
    entry_points={
        "console_scripts": [
            "photos-archive=photos_archive.cli:main",
        ],
    },
)
