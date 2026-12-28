"""Repository maintenance and cross-machine report checks. No GPU required."""
import hashlib
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from tools import sdk_packages as sdk
from tools.gpu_test.summary import spreadsheet_row, summarize


REPORTS = sdk.ROOT / "experiments/fusion081/results/reports"


class PackageTests(unittest.TestCase):
    def test_android_downloads_contain_native_sdk(self):
        folder = sdk.ROOT / "packages" / "android"
        page = (folder / "README.md").read_text(encoding="utf8")
        packages = list(folder.glob("*.zip"))
        self.assertTrue(packages)
        for path in packages:
            with self.subTest(package=path.name):
                digest = hashlib.sha256(path.read_bytes()).hexdigest()
                self.assertEqual(path.with_suffix(".zip.sha256").read_text().split(), [digest, path.name])
                self.assertIn(f"({path.name})", page)
                with ZipFile(path) as z:
                    self.assertIsNone(z.testzip())
                    names = set(z.namelist())
                    self.assertFalse(any(n.lower().endswith((".apk", ".aab", ".jks", ".keystore")) for n in names))
                    for name in ("LICENSE", "NOTICE.toolchain", "FrayxelAndroid.cmake", "include/frayxel_rt_vk.h"):
                        self.assertIn("FrayxelAndroid/" + name, names)
                    for abi, machine in (("arm64-v8a", 183), ("x86_64", 62)):
                        lib = z.read(f"FrayxelAndroid/jniLibs/{abi}/libfrayxel_vk.so")
                        self.assertEqual(lib[:6], b"\x7fELF\x02\x01")
                        self.assertEqual(int.from_bytes(lib[18:20], "little"), machine)

    def test_retained_zips_match_manifests_and_download_page(self):
        folder = sdk.WINDOWS_PACKAGES
        versions, extra = sdk.plan(folder)
        self.assertEqual(extra, [])
        self.assertEqual(set(versions), set(versions[:3]) | sdk.PINNED)
        self.assertGreaterEqual(len(versions), 3)
        page = (folder / "README.md").read_text(encoding="utf8")
        for path in folder.glob("*.zip"):
            self.assertIn(f"({path.name})", page)

    @patch.object(sdk, "verify")
    def test_numeric_order_and_incomplete_release(self, verify):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            for version in ("0.7.5", "0.7.8", "0.7.9", "0.7.10", "0.8.0"):
                for suffix in ("", "-D3D11", "-D3D12", "-Vulkan"):
                    (root / f"Frayxel-SDK-{version}{suffix}-win64.zip").touch()
            (root / "Frayxel-SDK-0.9.0-dev1-win64.zip").touch()
            keep, old = sdk.plan(root)
            self.assertEqual(keep, ["0.8.0", "0.7.10", "0.7.9", "0.7.5"])
            self.assertEqual(verify.call_count, 16)
            self.assertEqual(len(old), 5)
            (root / "Frayxel-SDK-0.8.0-D3D12-win64.zip").unlink()
            with self.assertRaisesRegex(ValueError, "Incomplete"):
                sdk.plan(root)


class ReportTests(unittest.TestCase):
    def test_export_treats_labels_as_text_and_keeps_signed_metrics(self):
        row = ("=1+1", " GPU", "1002-164c", "@driver", "运动", 24, 19, 13, "-1.55%", "-0.55%")
        self.assertEqual(spreadsheet_row(row), ("'=1+1", " GPU", "1002-164c", "'@driver") + row[4:])

    def test_separate_devices_and_scenes(self):
        rows = list(summarize(REPORTS / "03-amd-164c.txt", detail=True))
        self.assertEqual(len(rows), 8)
        self.assertEqual(rows[0][4:], ("运动", 24, 19, 13, "-1.55%", "-0.55%"))
        self.assertEqual(rows[1][4:], ("硬切", 4, 0, 0, "+7.75%", "+7.90%"))
        self.assertEqual(rows[-1][-2:], ("-7.30%", "-1.10%"))
        multi = list(summarize(REPORTS / "02-rtx3050-laptop.txt"))
        self.assertEqual([r[2] for r in multi[::2]], ["10de-25a2", "1002-1681"])

    def test_reject_missing_duplicate_or_failed_runs(self):
        text = (REPORTS / "03-amd-164c.txt").read_text(encoding="utf-8-sig")
        sample = next(s for s in text.splitlines() if "运动 标准 X3" in s)
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "broken.txt"
            for bad in (text.replace(sample, ""), text.replace(sample, sample+"\n"+sample),
                        text.replace("失败 0", "失败 1"), text.split("全部通过")[0]):
                path.write_text(bad, encoding="utf8")
                with self.assertRaises(ValueError):
                    list(summarize(path))


if __name__ == "__main__":
    unittest.main()
