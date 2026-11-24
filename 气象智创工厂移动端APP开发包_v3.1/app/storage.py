"""对象存储抽象：本地目录 / S3 兼容（腾讯云 COS、MinIO、AWS S3）。

多实例时数据集文件不能只放本机磁盘，设置：
  STORAGE_BACKEND=s3
  S3_ENDPOINT=https://cos.ap-guangzhou.myqcloud.com
  S3_BUCKET=weather-studio-1250000000
  S3_ACCESS_KEY=...
  S3_SECRET_KEY=...
  S3_REGION=ap-guangzhou
"""

from __future__ import annotations

import os

import db


class StorageError(Exception):
    pass


def backend() -> str:
    return (os.environ.get("STORAGE_BACKEND", "local") or "local").strip().lower()


def enabled() -> bool:
    return backend() in ("s3", "cos", "minio")


def _config() -> dict:
    return {
        "endpoint": os.environ.get("S3_ENDPOINT", "").strip(),
        "bucket": os.environ.get("S3_BUCKET", "").strip(),
        "access": os.environ.get("S3_ACCESS_KEY", "").strip(),
        "secret": os.environ.get("S3_SECRET_KEY", "").strip(),
        "region": os.environ.get("S3_REGION", "").strip(),
    }


def _client():
    try:
        import boto3
    except ImportError:
        raise StorageError("缺少 boto3，无法使用对象存储")
    config = _config()
    if not (config["bucket"] and config["access"] and config["secret"]):
        raise StorageError("S3_BUCKET / S3_ACCESS_KEY / S3_SECRET_KEY 未配置")
    return boto3.client(
        "s3",
        endpoint_url=config["endpoint"] or None,
        aws_access_key_id=config["access"],
        aws_secret_access_key=config["secret"],
        region_name=config["region"] or None,
    )


def put_bytes(key: str, data: bytes, content_type: str = "application/octet-stream") -> None:
    if not enabled():
        return
    try:
        _client().put_object(Bucket=_config()["bucket"], Key=key, Body=data,
                             ContentType=content_type)
    except Exception as exc:  # noqa: BLE001
        raise StorageError("上传对象失败：%s" % exc)


def get_bytes(key: str) -> bytes:
    if not enabled():
        raise StorageError("对象存储未启用")
    try:
        response = _client().get_object(Bucket=_config()["bucket"], Key=key)
        return response["Body"].read()
    except Exception as exc:  # noqa: BLE001
        raise StorageError("读取对象失败：%s" % exc)


def delete_prefix(prefix: str) -> None:
    if not enabled():
        return
    client = _client()
    bucket = _config()["bucket"]
    try:
        token = None
        while True:
            kwargs = {"Bucket": bucket, "Prefix": prefix}
            if token:
                kwargs["ContinuationToken"] = token
            listing = client.list_objects_v2(**kwargs)
            items = [{"Key": item["Key"]} for item in listing.get("Contents", [])]
            if items:
                client.delete_objects(Bucket=bucket, Delete={"Objects": items})
            if not listing.get("IsTruncated"):
                break
            token = listing.get("NextContinuationToken")
    except Exception as exc:  # noqa: BLE001
        raise StorageError("删除对象失败：%s" % exc)


def mirror_folder(local_folder: str, prefix: str) -> None:
    if not enabled() or not os.path.isdir(local_folder):
        return
    for name in os.listdir(local_folder):
        path = os.path.join(local_folder, name)
        if not os.path.isfile(path):
            continue
        with open(path, "rb") as fh:
            put_bytes(prefix.rstrip("/") + "/" + name, fh.read())


def restore_folder(key_prefix: str, local_folder: str, names: list) -> None:
    if not enabled():
        return
    os.makedirs(local_folder, exist_ok=True)
    for name in names:
        path = os.path.join(local_folder, name)
        if os.path.isfile(path):
            continue
        data = get_bytes(key_prefix.rstrip("/") + "/" + name)
        with open(path, "wb") as fh:
            fh.write(data)