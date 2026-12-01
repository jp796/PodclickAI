"""Storage backends for hosted podcast files: local disk now, Cloudflare R2 later."""
import os
import shutil
import tempfile
from typing import Optional

from config import settings

DEFAULT_BASE_DIR = os.path.join("data", "hosting")
DEFAULT_LOCAL_URL = "http://127.0.0.1:8765/hosting/public"


def _setting(name: str) -> str:
    value = getattr(settings, name, "")
    return str(value).strip() if value else ""


def validate_key(key: str) -> str:
    if not key or not isinstance(key, str):
        raise ValueError("Storage key is required.")
    if key.startswith("/") or key.startswith("\\") or ".." in key:
        raise ValueError("Invalid storage key: %r" % key)
    return key


class LocalStorage(object):
    name = "local"

    def __init__(self, base_dir: Optional[str] = None, public_base_url: Optional[str] = None):
        self.base_dir = base_dir or DEFAULT_BASE_DIR
        self.root = os.path.abspath(os.path.join(self.base_dir, "public"))
        self.public_base_url = (public_base_url or _setting("hosting_public_base_url") or DEFAULT_LOCAL_URL).rstrip("/")

    def _path(self, key: str) -> str:
        validate_key(key)
        path = os.path.abspath(os.path.join(self.root, key))
        if not path.startswith(self.root + os.sep):
            raise ValueError("Invalid storage key: %r" % key)
        return path

    def _atomic(self, path: str, writer) -> None:
        directory = os.path.dirname(path)
        os.makedirs(directory, exist_ok=True)
        fd, temporary = tempfile.mkstemp(prefix=".upload-", dir=directory)
        try:
            with os.fdopen(fd, "wb") as stream:
                writer(stream)
                stream.flush()
                os.fsync(stream.fileno())
            os.chmod(temporary, 0o644)  # public files; mkstemp defaults to 0600
            os.replace(temporary, path)
        finally:
            if os.path.exists(temporary):
                os.unlink(temporary)

    def put_file(self, key: str, path: str, content_type: str, cache_control: str = "") -> None:
        target = self._path(key)

        def write(stream):
            with open(path, "rb") as source:
                shutil.copyfileobj(source, stream)

        self._atomic(target, write)

    def put_bytes(self, key: str, data: bytes, content_type: str, cache_control: str = "") -> None:
        self._atomic(self._path(key), lambda stream: stream.write(data))

    def public_url(self, key: str) -> str:
        validate_key(key)
        return "%s/%s" % (self.public_base_url, key)

    def exists(self, key: str) -> bool:
        return os.path.isfile(self._path(key))


class R2Storage(object):
    name = "r2"

    def __init__(self, account_id: str, access_key_id: str, secret_access_key: str, bucket: str, public_base_url: str):
        self.account_id = account_id
        self.access_key_id = access_key_id
        self.secret_access_key = secret_access_key
        self.bucket = bucket
        self.public_base_url = public_base_url.rstrip("/")
        self.endpoint_url = "https://%s.r2.cloudflarestorage.com" % account_id
        self._client = None

    @property
    def client(self):
        if self._client is None:
            import boto3  # lazy: only needed when R2 is configured

            self._client = boto3.client(
                "s3",
                endpoint_url=self.endpoint_url,
                aws_access_key_id=self.access_key_id,
                aws_secret_access_key=self.secret_access_key,
                region_name="auto",
            )
        return self._client

    def _extra(self, content_type: str, cache_control: str) -> dict:
        extra = {"ContentType": content_type}
        if cache_control:
            extra["CacheControl"] = cache_control
        return extra

    def put_file(self, key: str, path: str, content_type: str, cache_control: str = "") -> None:
        validate_key(key)
        self.client.upload_file(path, self.bucket, key, ExtraArgs=self._extra(content_type, cache_control))

    def put_bytes(self, key: str, data: bytes, content_type: str, cache_control: str = "") -> None:
        validate_key(key)
        self.client.put_object(Bucket=self.bucket, Key=key, Body=data, **self._extra(content_type, cache_control))

    def public_url(self, key: str) -> str:
        validate_key(key)
        return "%s/%s" % (self.public_base_url, key)

    def exists(self, key: str) -> bool:
        validate_key(key)
        try:
            self.client.head_object(Bucket=self.bucket, Key=key)
            return True
        except Exception:
            return False


def get_storage(base_dir: Optional[str] = None):
    values = {name: _setting(name) for name in (
        "r2_account_id", "r2_access_key_id", "r2_secret_access_key", "r2_bucket", "hosting_public_base_url",
    )}
    if all(values.values()):
        return R2Storage(
            values["r2_account_id"], values["r2_access_key_id"], values["r2_secret_access_key"],
            values["r2_bucket"], values["hosting_public_base_url"],
        )
    return LocalStorage(base_dir=base_dir)
