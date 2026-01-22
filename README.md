# Photos S3 Archive

A macOS-native tool for backing up your Apple Photos library to AWS S3 (including Glacier and Deep Archive storage classes). This tool prioritises data integrity, transparency, and long-term maintainability.

## Features

- ✅ **Complete Snapshot Backups**: Each backup creates a full snapshot of your Photos library
- ✅ **Data Integrity**: SHA256 checksums for all chunks with verification
- ✅ **Resume Support**: Interrupted backups can be resumed without re-uploading successful chunks
- ✅ **Configurable Storage Classes**: Support for STANDARD, GLACIER, and DEEP_ARCHIVE
- ✅ **Interactive Setup**: Guided wizard for initial configuration
- ✅ **AWS Verification**: Built-in checks for credentials and S3 access
- ✅ **Transparent Logging**: Detailed logs and progress indicators
- ✅ **Restore Capability**: Download and reconstruct your library from any snapshot
- ✅ **Organised Storage**: Snapshots stored in dedicated folders for easy browsing

## Requirements

- macOS (tested on macOS 10.15+)
- Python 3.9 or higher
- AWS account with S3 access
- AWS CLI configured (or environment variables for credentials)

## Installation

### Option 1: Install from Source (Recommended)

1. **Clone the repository:**
```bash
git clone https://github.com/yourusername/photos-s3-archive.git
cd photos-s3-archive
```

2. **Install dependencies:**
```bash
pip install -r requirements.txt
```

3. **Install the package:**
```bash
pip install -e .
```

### Option 2: Install via pip (when published)

```bash
pip install photos-s3-archive
```

## Quick Start

### 1. Initial Setup

Run the interactive setup wizard to configure the tool:

```bash
photos-archive init
```

This will guide you through:
- Selecting your Photos library location
- Configuring AWS credentials and S3 bucket
- Choosing storage class (STANDARD, GLACIER, or DEEP_ARCHIVE)
- Setting chunk size and compression options

### 2. Verify AWS Configuration

Check that your AWS credentials and S3 access are working:

```bash
photos-archive aws-check
```

### 3. Create Your First Backup

```bash
photos-archive backup
```

This will:
- Compress your Photos library
- Split it into chunks
- Generate checksums
- Upload to S3 with your configured storage class

### 4. Verify Backup

Verify the integrity of your backup:

```bash
photos-archive verify
```

### 5. List Snapshots

See all available backups:

```bash
photos-archive list-snapshots
```

## Usage

### Commands

#### `init` - Interactive Setup
Run the interactive setup wizard to configure the tool:
```bash
photos-archive init
```

#### `backup` - Create Backup
Create a new snapshot backup:
```bash
photos-archive backup [OPTIONS]
```

**Options:**
- `--resume`: Resume an interrupted backup (retry failed chunks only)
- `--snapshot-id <id>`: Use a custom snapshot ID (default: timestamp-based)
- `--dry-run`: Show what would be done without actually doing it
- `--verbose`: Verbose output

**Examples:**
```bash
# Create a backup
photos-archive backup

# Resume an interrupted backup
photos-archive backup --resume

# Dry run to see what would happen
photos-archive backup --dry-run
```

#### `restore` - Restore Library
Restore your library from a snapshot:
```bash
photos-archive restore [OPTIONS]
```

**Options:**
- `--snapshot-id <id>`: Snapshot ID to restore (default: latest)
- `--output-dir <dir>`: Output directory for restored library

**Examples:**
```bash
# Restore latest snapshot
photos-archive restore

# Restore specific snapshot
photos-archive restore --snapshot-id 20240115_143022

# Restore to custom location
photos-archive restore --output-dir ~/Pictures/Restored
```

#### `verify` - Verify Backup
Verify the integrity of a backup:
```bash
photos-archive verify [OPTIONS]
```

**Options:**
- `--snapshot-id <id>`: Snapshot ID to verify (default: latest)
- `--download-sample`: Download and verify sample chunks

**Examples:**
```bash
# Verify latest backup
photos-archive verify

# Verify with sample download
photos-archive verify --download-sample
```

#### `list-snapshots` - List Snapshots
List all available snapshots in S3:
```bash
photos-archive list-snapshots
```

#### `status` - Show Status
Show the status of the current backup:
```bash
photos-archive status
```

#### `aws-check` - Verify AWS Configuration
Verify AWS credentials and S3 access:
```bash
photos-archive aws-check
```

## Configuration

Configuration is stored in `~/.photos_archive_config.yaml` by default. You can specify a custom config file with the `--config` option.

### Configuration File Structure

```yaml
photos:
  library_path: ~/Pictures/Photos Library.photoslibrary

backup:
  chunk_size_gb: 1
  compression: gzip  # or zstd
  temp_dir: ~/.photos_archive_temp
  cleanup_temp: true

aws:
  profile: default
  region: us-east-1
  bucket: my-photos-archive
  prefix: backups/
  storage_class: DEEP_ARCHIVE  # or STANDARD, GLACIER
  encryption: AES256

manifest:
  format: json
  store_in_s3: true
  local_path: ~/.photos_archive_manifests

state:
  file: ~/.photos_archive_state.json
  store_in_s3: false

logging:
  level: INFO
  file: ~/.photos_archive.log
```

See `config.example.yaml` for a complete example.

## AWS Setup

### Prerequisites

1. **AWS Account**: You need an AWS account with S3 access
2. **S3 Bucket**: Create an S3 bucket for storing backups
3. **IAM Permissions**: Your AWS credentials need the following permissions:

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Effect": "Allow",
      "Action": [
        "s3:PutObject",
        "s3:GetObject",
        "s3:ListBucket",
        "s3:HeadObject",
        "s3:DeleteObject"
      ],
      "Resource": [
        "arn:aws:s3:::your-bucket-name/*",
        "arn:aws:s3:::your-bucket-name"
      ]
    },
    {
      "Effect": "Allow",
      "Action": [
        "s3:RestoreObject"
      ],
      "Resource": "arn:aws:s3:::your-bucket-name/*"
    },
    {
      "Effect": "Allow",
      "Action": [
        "sts:GetCallerIdentity"
      ],
      "Resource": "*"
    }
  ]
}
```

### Configuring AWS Credentials

You can configure AWS credentials in several ways:

1. **AWS CLI** (recommended):
```bash
aws configure
```

2. **Environment Variables**:
```bash
export AWS_ACCESS_KEY_ID=your-access-key
export AWS_SECRET_ACCESS_KEY=your-secret-key
export AWS_DEFAULT_REGION=us-east-1
```

3. **Credentials File**: `~/.aws/credentials`

### Storage Classes

The tool supports the following S3 storage classes:

- **STANDARD**: Fast access, highest cost
- **GLACIER**: Lower cost, slower retrieval (90 day minimum)
- **DEEP_ARCHIVE**: Lowest cost, slowest retrieval (180 day minimum)

**Note**: For Glacier and Deep Archive, you'll need to request retrieval before restoring. The tool will handle this automatically, but retrieval can take 12-48 hours for Deep Archive.

### Setting Up S3 Bucket

You can use the provided helper script to set up your S3 bucket:

```bash
chmod +x scripts/setup_bucket.sh
./scripts/setup_bucket.sh your-bucket-name us-east-1
```

Or manually:
```bash
aws s3 mb s3://your-bucket-name --region us-east-1
```

### Lifecycle Policies (Optional)

**⚠️ Important:** The lifecycle policy in `scripts/lifecycle_policy.json` is **optional** and only applies if you upload to `STANDARD` storage class first.

- If you configure the tool to upload directly to `GLACIER` or `DEEP_ARCHIVE`, the lifecycle policy will **not** apply
- The lifecycle policy transitions objects from STANDARD → GLACIER (30 days) → DEEP_ARCHIVE (90 days)
- This is useful if you want to start with STANDARD for quick access, then automatically optimize costs over time

**To apply lifecycle policy** (only if using STANDARD storage class):
```bash
aws s3api put-bucket-lifecycle-configuration \
  --bucket your-bucket-name \
  --lifecycle-configuration file://scripts/lifecycle_policy.json
```

See `scripts/README.md` for more details.

## How It Works

1. **Snapshot Creation**: Each backup creates a complete snapshot with a unique timestamp-based ID
2. **Compression**: The Photos library bundle is compressed (gzip or zstd)
3. **Chunking**: The archive is split into configurable-sized chunks (default: 1GB)
4. **Checksums**: SHA256 checksums are generated for all chunks
5. **Upload**: Chunks are uploaded to S3 with the specified storage class
6. **Manifest**: A manifest file (always in STANDARD storage) containing all checksums and metadata is uploaded
7. **Verification**: Upload integrity is verified

### Folder Structure

Snapshots are organised in S3 as:
```
backups/
  snapshot_20240115_143022/
    snapshot_20240115_143022_chunk001.tar.gz
    snapshot_20240115_143022_chunk002.tar.gz
    snapshot_20240115_143022_manifest.json
  snapshot_20240116_120000/
    ...
```

### Resume Capability

If a backup is interrupted:
- The state is saved after each successful chunk upload
- Running `backup --resume` will skip already-uploaded chunks
- Only failed chunks are retried
- Successfully uploaded chunks are never re-uploaded

## Troubleshooting

### "No configuration found"
Run `photos-archive init` to create a configuration file.

### "AWS credentials not configured"
Configure AWS credentials using `aws configure` or set environment variables.

### "Bucket does not exist"
Create the S3 bucket in the AWS Console or using the AWS CLI:
```bash
aws s3 mb s3://your-bucket-name
```

### "Cannot write to bucket"
Check your IAM permissions and ensure the bucket policy allows write access.

### Glacier Retrieval Required
If restoring from Glacier/Deep Archive, the tool will automatically request retrieval. You may need to wait 12-48 hours for Deep Archive retrieval to complete.

### Large Libraries
For very large libraries:
- Increase chunk size in configuration (e.g., 2GB or 5GB)
- Ensure sufficient disk space for temporary files
- Consider using zstd compression for better compression ratios

## Data Integrity

- All chunks are verified with SHA256 checksums
- Manifests are stored both locally and in S3 (always in STANDARD storage for quick access)
- Verification can be run at any time to check backup integrity
- Sample chunk verification available for additional confidence

## Development

### Running Tests

```bash
# Install test dependencies
pip install -r requirements.txt

# Run all tests
pytest

# Run with coverage
pytest --cov=photos_archive --cov-report=html
```

### Project Structure

```
photos-s3-archive/
├── photos_archive/      # Main package
├── tests/               # Test suite
├── scripts/             # Helper scripts
├── README.md           # This file
├── LICENSE             # MIT License
├── requirements.txt    # Python dependencies
└── setup.py           # Package setup
```

## Contributing

Contributions are welcome! Please feel free to submit a Pull Request.

1. Fork the repository
2. Create a feature branch (`git checkout -b feature/amazing-feature`)
3. Commit your changes (`git commit -m 'Add some amazing feature'`)
4. Push to the branch (`git push origin feature/amazing-feature`)
5. Open a Pull Request

## License

MIT License - see [LICENSE](LICENSE) file for details.

## Support

For issues and questions, please open an issue on [GitHub](https://github.com/yourusername/photos-s3-archive/issues).

## Acknowledgments

Built for users who want full ownership of their photo archive outside Apple's ecosystem.
