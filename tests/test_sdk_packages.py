import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from tools import sdk_packages


class PackageRetention(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        for version in ("0.7.4", "0.7.5", "0.8.0", "0.9.0", "0.10.0"):
            for suffix in ("", "-D3D11", "-D3D12", "-Vulkan"):
                (self.folder / f"Frayxel-SDK-{version}{suffix}-win64.zip").touch()

    @patch.object(sdk_packages, "verify")
    def test_stable_outside_top_three(self, verify):
        keep, old = sdk_packages.plan(self.folder)
        self.assertEqual(keep, ["0.10.0", "0.9.0", "0.8.0", "0.7.5"])
        self.assertEqual(set(old), set(self.folder.glob("*-0.7.4-*.zip")))
        self.assertEqual(verify.call_count, 16)

    @patch.object(sdk_packages, "verify")
    def test_missing_stable_blocks_cleanup(self, verify):
        for path in self.folder.glob("*-0.7.5-*.zip"):
            path.unlink()
            with self.assertRaisesRegex(ValueError, "0.7.5"):
                sdk_packages.plan(self.folder)
