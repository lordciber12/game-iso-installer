import os
import shutil
import tempfile
import unittest


class TreeCase(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="giitest-")
        self.addCleanup(shutil.rmtree, self.root, True)

    def touch(self, rel, content=b"x"):
        p = os.path.join(self.root, *rel.split("/"))
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "wb") as f:
            f.write(content if isinstance(content, bytes) else content.encode())
        return p
