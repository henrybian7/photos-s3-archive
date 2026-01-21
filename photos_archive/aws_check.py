"""AWS credentials and account verification."""

import boto3
from botocore.exceptions import ClientError, NoCredentialsError, ProfileNotFound
from typing import Dict, Any, Optional


class AWSCheckError(Exception):
    """AWS check-related errors."""
    pass


class AWSChecker:
    """Verifies AWS credentials and account access."""
    
    def __init__(self, profile: str = "default", region: str = "us-east-1"):
        """Initialize AWS checker.
        
        Args:
            profile: AWS profile name
            region: AWS region
        """
        self.profile = profile
        self.region = region
        self._session: Optional[boto3.Session] = None
    
    def get_session(self) -> boto3.Session:
        """Get or create boto3 session.
        
        Returns:
            boto3.Session instance
        
        Raises:
            AWSCheckError: If session cannot be created
        """
        if self._session is None:
            try:
                self._session = boto3.Session(profile_name=self.profile, region_name=self.region)
            except ProfileNotFound:
                raise AWSCheckError(f"AWS profile '{self.profile}' not found. Please configure AWS credentials.")
            except Exception as e:
                raise AWSCheckError(f"Failed to create AWS session: {str(e)}")
        
        return self._session
    
    def check_credentials(self) -> Dict[str, Any]:
        """Check if AWS credentials are configured.
        
        Returns:
            Dictionary with credential check results
        
        Raises:
            AWSCheckError: If credentials are not configured
        """
        result = {
            "configured": False,
            "profile": self.profile,
            "region": self.region,
            "error": None
        }
        
        try:
            session = self.get_session()
            credentials = session.get_credentials()
            
            if credentials is None:
                result["error"] = "No credentials found"
                return result
            
            result["configured"] = True
            return result
        
        except NoCredentialsError:
            result["error"] = "No AWS credentials found"
            return result
        except Exception as e:
            result["error"] = str(e)
            return result
    
    def get_account_id(self) -> str:
        """Get AWS account ID.
        
        Returns:
            AWS account ID
        
        Raises:
            AWSCheckError: If account ID cannot be retrieved
        """
        try:
            session = self.get_session()
            sts = session.client("sts")
            identity = sts.get_caller_identity()
            return identity["Account"]
        except ClientError as e:
            error_code = e.response.get("Error", {}).get("Code", "")
            if error_code == "InvalidClientTokenId":
                raise AWSCheckError("Invalid AWS credentials")
            raise AWSCheckError(f"Failed to get account ID: {str(e)}")
        except Exception as e:
            raise AWSCheckError(f"Failed to get account ID: {str(e)}")
    
    def check_s3_access(self, bucket: str) -> Dict[str, Any]:
        """Check S3 bucket access.
        
        Args:
            bucket: S3 bucket name
        
        Returns:
            Dictionary with access check results
        
        Raises:
            AWSCheckError: If access check fails
        """
        result = {
            "bucket": bucket,
            "exists": False,
            "readable": False,
            "writable": False,
            "error": None
        }
        
        try:
            session = self.get_session()
            s3 = session.client("s3", region_name=self.region)
            
            # Check if bucket exists
            try:
                s3.head_bucket(Bucket=bucket)
                result["exists"] = True
            except ClientError as e:
                error_code = e.response.get("Error", {}).get("Code", "")
                if error_code == "404":
                    result["error"] = f"Bucket '{bucket}' does not exist"
                    return result
                elif error_code == "403":
                    result["error"] = f"Access denied to bucket '{bucket}'"
                    return result
                else:
                    result["error"] = f"Failed to access bucket: {str(e)}"
                    return result
            
            # Test read access
            try:
                s3.list_objects_v2(Bucket=bucket, MaxKeys=1)
                result["readable"] = True
            except ClientError as e:
                result["error"] = f"Cannot read from bucket: {str(e)}"
                return result
            
            # Test write access (try to put a test object)
            test_key = ".photos_archive_test"
            try:
                s3.put_object(
                    Bucket=bucket,
                    Key=test_key,
                    Body=b"test",
                    ServerSideEncryption="AES256"
                )
                # Clean up test object
                try:
                    s3.delete_object(Bucket=bucket, Key=test_key)
                except:
                    pass
                result["writable"] = True
            except ClientError as e:
                result["error"] = f"Cannot write to bucket: {str(e)}"
                return result
            
            return result
        
        except Exception as e:
            result["error"] = f"Failed to check S3 access: {str(e)}"
            return result
    
    def verify_all(self, bucket: str) -> Dict[str, Any]:
        """Perform all verification checks.
        
        Args:
            bucket: S3 bucket name
        
        Returns:
            Dictionary with all check results
        """
        results = {
            "credentials": self.check_credentials(),
            "account_id": None,
            "s3_access": None,
            "all_ok": False
        }
        
        if not results["credentials"]["configured"]:
            return results
        
        try:
            results["account_id"] = self.get_account_id()
        except AWSCheckError as e:
            results["account_error"] = str(e)
            return results
        
        results["s3_access"] = self.check_s3_access(bucket)
        
        results["all_ok"] = (
            results["credentials"]["configured"] and
            results["account_id"] is not None and
            results["s3_access"] is not None and
            results["s3_access"].get("exists") and
            results["s3_access"].get("readable") and
            results["s3_access"].get("writable")
        )
        
        return results


def check_aws(profile: str, region: str, bucket: str) -> Dict[str, Any]:
    """Convenience function to check AWS configuration.
    
    Args:
        profile: AWS profile name
        region: AWS region
        bucket: S3 bucket name
    
    Returns:
        Dictionary with check results
    """
    checker = AWSChecker(profile=profile, region=region)
    return checker.verify_all(bucket)
