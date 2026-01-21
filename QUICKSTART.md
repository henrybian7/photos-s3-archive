# Quick Start Guide

Get up and running with Photos S3 Archive in 5 minutes!

## Step 1: Install

```bash
git clone https://github.com/yourusername/photos-s3-archive.git
cd photos-s3-archive
pip install -r requirements.txt
pip install -e .
```

## Step 2: Configure AWS

Make sure you have AWS credentials configured:

```bash
aws configure
```

Or set environment variables:
```bash
export AWS_ACCESS_KEY_ID=your-key
export AWS_SECRET_ACCESS_KEY=your-secret
export AWS_DEFAULT_REGION=us-east-1
```

## Step 3: Run Setup

```bash
photos-archive init
```

This interactive wizard will:
- Find your Photos library
- Verify AWS credentials
- Set up your S3 bucket
- Configure storage options

## Step 4: Verify Setup

```bash
photos-archive aws-check
```

This verifies your AWS configuration is correct.

## Step 5: Create Your First Backup

```bash
photos-archive backup
```

That's it! Your Photos library is now being backed up to S3.

## Common Commands

```bash
# List all backups
photos-archive list-snapshots

# Verify a backup
photos-archive verify

# Restore a backup
photos-archive restore

# Check backup status
photos-archive status
```

## Need Help?

- See [README.md](README.md) for full documentation
- Check [Troubleshooting](README.md#troubleshooting) section
- Open an [issue](https://github.com/yourusername/photos-s3-archive/issues) on GitHub
