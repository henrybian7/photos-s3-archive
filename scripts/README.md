# Helper Scripts

## setup_bucket.sh

Sets up an S3 bucket with recommended settings:
- Creates the bucket
- Enables versioning
- Enables encryption (AES256)
- Blocks public access

**Usage:**
```bash
./scripts/setup_bucket.sh [bucket-name] [region]
```

**Example:**
```bash
./scripts/setup_bucket.sh my-photos-archive us-east-1
```

## lifecycle_policy.json

**⚠️ Important: This is optional and only applies if you upload to STANDARD storage class first.**

This lifecycle policy will:
- Transition objects to GLACIER after 30 days
- Transition objects to DEEP_ARCHIVE after 90 days

**When to use:**
- If you configure the tool to upload to `STANDARD` storage class
- You want automatic cost optimization over time
- You're okay with objects being in STANDARD for the first 30 days

**When NOT to use:**
- If you configure the tool to upload directly to `GLACIER` or `DEEP_ARCHIVE`
- The lifecycle policy will not apply to objects already in those storage classes

**To apply:**
```bash
aws s3api put-bucket-lifecycle-configuration \
  --bucket your-bucket-name \
  --lifecycle-configuration file://scripts/lifecycle_policy.json
```

**Note:** The tool uploads directly to your configured storage class. If you set `storage_class: DEEP_ARCHIVE` in your config, objects go directly to Deep Archive and the lifecycle policy won't affect them.
