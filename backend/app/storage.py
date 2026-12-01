from pathlib import Path
from uuid import uuid4

import boto3

from .config import settings


def _s3_client():
    if not settings.s3_bucket:
        raise RuntimeError("S3 storage was requested without S3_BUCKET configured")
    options = {
        "region_name": settings.s3_region,
        "endpoint_url": settings.s3_endpoint_url,
    }
    if settings.s3_access_key_id and settings.s3_secret_access_key:
        options["aws_access_key_id"] = settings.s3_access_key_id
        options["aws_secret_access_key"] = settings.s3_secret_access_key
    return boto3.client("s3", **options)


def save_image(contents: bytes, extension: str) -> str:
    key = f"complaints/{uuid4().hex}{extension}"
    if settings.s3_bucket:
        _s3_client().put_object(
            Bucket=settings.s3_bucket,
            Key=key,
            Body=contents,
            ServerSideEncryption="AES256",
        )
    else:
        path = Path(settings.upload_dir) / key
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(contents)
    return key


def read_image(key: str) -> bytes:
    if settings.s3_bucket:
        response = _s3_client().get_object(Bucket=settings.s3_bucket, Key=key)
        return response["Body"].read()
    return (Path(settings.upload_dir) / key).read_bytes()


def delete_image(key: str) -> None:
    if settings.s3_bucket:
        _s3_client().delete_object(Bucket=settings.s3_bucket, Key=key)
    else:
        (Path(settings.upload_dir) / key).unlink(missing_ok=True)
