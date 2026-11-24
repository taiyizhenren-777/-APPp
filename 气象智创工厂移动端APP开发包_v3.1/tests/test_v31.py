import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "app"))

import db  # noqa: E402
import pdfdoc  # noqa: E402
import push  # noqa: E402


class OptionalDependencyTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="ws-v31-")
        db.set_data_dir(self.tmp)
        db.init_db()
        db.set_current_user("")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_pdf_without_pypdf_is_friendly(self):
        with mock.patch.dict(sys.modules, {"pypdf": None}):
            with self.assertRaises(pdfdoc.PdfError) as ctx:
                pdfdoc.extract_text("whatever.pdf")
        self.assertIn("pypdf", str(ctx.exception))

    def test_push_without_pyvapid_is_friendly(self):
        with mock.patch.dict(sys.modules, {"py_vapid": None}):
            with self.assertRaises(push.PushError) as ctx:
                push.public_key()
        self.assertIn("py-vapid", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()