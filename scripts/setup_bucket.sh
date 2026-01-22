#!/bin/bash
# Helper script for setting up S3 bucket for photos-s3-archive

set -e

BUCKET_NAME="${1:-my-photos-archive}"
REGION="${2:-us-east-1}"

echo "Creating S3 bucket: $BUCKET_NAME in region: $REGION"

# Create bucket
aws s3 mb s3://$BUCKET_NAME --region $REGION

# Enable versioning (optional but recommended)
aws s3api put-bucket-versioning \
    --bucket $BUCKET_NAME \
    --versioning-configuration Status=Enabled

# Enable encryption
aws s3api put-bucket-encryption \
    --bucket $BUCKET_NAME \
    --server-side-encryption-configuration '{
        "Rules": [{
            "ApplyServerSideEncryptionByDefault": {
                "SSEAlgorithm": "AES256"
            }
        }]
    }'

# Block public access
aws s3api put-public-access-block \
    --bucket $BUCKET_NAME \
    --public-access-block-configuration \
    "BlockPublicAcls=true,IgnorePublicAcls=true,BlockPublicPolicy=true,RestrictPublicBuckets=true"

echo ""
echo "Bucket setup complete!"
echo "Bucket name: $BUCKET_NAME"
echo "Region: $REGION"
echo ""
echo "Optional: Apply lifecycle policy for automatic transitions"
echo "  (Only use if uploading to STANDARD storage class)"
echo "  aws s3api put-bucket-lifecycle-configuration \\"
echo "    --bucket $BUCKET_NAME \\"
echo "    --lifecycle-configuration file://scripts/lifecycle_policy.json"