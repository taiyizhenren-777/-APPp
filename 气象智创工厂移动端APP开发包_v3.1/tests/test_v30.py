import io
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "app"))

import storage  # noqa: E402


class FakeBody:
    def __init__(self, data):
        self.data = data

    def read(self):
        return self.data


class FakeClient:
    def __init__(self):
        self.objects = {}

    def put_object(self, Bucket, Key, Body, ContentType=None):
        self.objects[Key] = Body

    def get_object(self, Bucket, Key):
        return {"Body": FakeBody(self.objects[Key])}

    def list_objects_v2(self, Bucket, Prefix="", ContinuationToken=None):
        keys = [key for key in self.objects if key.startswith(Prefix)]
        return {"Contents": [{"Key": key} for key in keys], "IsTruncated": False}

    def delete_objects(self, Bucket, Delete):
        for item in Delete["Objects"]:
            self.objects.pop(item["Key"], None)


class StorageTest(unittest.TestCase):
    def setUp(self):
        self.client = FakeClient()
        self.env = mock.patch.dict(os.environ, {
            "STORAGE_BACKEND": "s3", "S3_BUCKET": "bucket",
            "S3_ACCESS_KEY": "key", "S3_SECRET_KEY": "secret",
            "S3_ENDPOINT": "https://example.com", "S3_REGION": "test",
        })
        self.env.start()
        self.patch = mock.patch.object(storage, "_client", return_value=self.client)
        self.patch.start()

    def tearDown(self):
        self.patch.stop()
        self.env.stop()

    def test_put_get_delete(self):
        storage.put_bytes("datasets/a/parsed.json", b"{}")
        self.assertEqual(storage.get_bytes("datasets/a/parsed.json"), b"{}")
        storage.delete_prefix("datasets/a/")
        self.assertEqual(self.client.objects, {})

    def test_mirror_folder(self):
        folder = tempfile.mkdtemp()
        try:
            with open(os.path.join(folder, "parsed.json"), "wb") as fh:
                fh.write(b"{}")
            storage.mirror_folder(folder, "datasets/x")
            self.assertIn("datasets/x/parsed.json", self.client.objects)
        finally:
            shutil.rmtree(folder, ignore_errors=True)

    def test_enabled(self):
        self.assertTrue(storage.enabled())


if __name__ == "__main__":
    unittest.main()