"""S3/MinIO wrapper used by the KB pipeline.

Two implementations:

* `S3ObjectStore` — production wrapper over `aioboto3`, targets the endpoint from
  settings (MinIO in dev, real S3 in prod).
* `InMemoryObjectStore` — plain dict used in tests and by the ai-worker's
  in-process pipeline mode.

Both share the same `ObjectStore` protocol so the KB pipeline can be swapped without
touching business logic.
"""

from __future__ import annotations

from typing import Any, Protocol


class ObjectStore(Protocol):
    async def put(self, key: str, body: bytes, *, content_type: str | None = None) -> None: ...

    async def get(self, key: str) -> bytes: ...

    async def delete(self, key: str) -> None: ...


class InMemoryObjectStore:
    """Thread-unsafe but async-safe in-memory store. Tests only."""

    def __init__(self) -> None:
        self._objects: dict[str, bytes] = {}

    async def put(self, key: str, body: bytes, *, content_type: str | None = None) -> None:
        self._objects[key] = body

    async def get(self, key: str) -> bytes:
        if key not in self._objects:
            raise KeyError(key)
        return self._objects[key]

    async def delete(self, key: str) -> None:
        self._objects.pop(key, None)

    def keys(self) -> list[str]:
        return list(self._objects.keys())


class S3ObjectStore:
    """`aioboto3`-backed store. Instantiated at process startup with a bucket + creds."""

    def __init__(
        self,
        *,
        bucket: str,
        endpoint_url: str,
        access_key: str,
        secret_key: str,
        region: str = "us-east-1",
    ) -> None:
        self._bucket = bucket
        self._endpoint_url = endpoint_url
        self._access_key = access_key
        self._secret_key = secret_key
        self._region = region

    def _client(self) -> Any:
        # Late import: aioboto3 has a heavy import cost we'd rather pay only in
        # processes that actually use S3.
        import aioboto3

        session = aioboto3.Session()
        return session.client(
            "s3",
            endpoint_url=self._endpoint_url,
            aws_access_key_id=self._access_key,
            aws_secret_access_key=self._secret_key,
            region_name=self._region,
        )

    async def put(self, key: str, body: bytes, *, content_type: str | None = None) -> None:
        kwargs: dict[str, Any] = {"Bucket": self._bucket, "Key": key, "Body": body}
        if content_type is not None:
            kwargs["ContentType"] = content_type
        async with self._client() as s3:
            await s3.put_object(**kwargs)

    async def get(self, key: str) -> bytes:
        async with self._client() as s3:
            response = await s3.get_object(Bucket=self._bucket, Key=key)
            body = response["Body"]
            data = await body.read()
        assert isinstance(data, bytes)
        return data

    async def delete(self, key: str) -> None:
        async with self._client() as s3:
            await s3.delete_object(Bucket=self._bucket, Key=key)


__all__ = ["InMemoryObjectStore", "ObjectStore", "S3ObjectStore"]
