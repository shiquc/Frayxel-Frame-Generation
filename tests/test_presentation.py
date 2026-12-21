import tempfile
import unittest
from pathlib import Path

from tools.presentation.report import summarize


class PresentationTests(unittest.TestCase):
    def run_case(self, displays):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "run.csv"
            header = ("index,n,fast,batch,slot,present_id,start_qpc,before_qpc,after_qpc,"
                      "hz_qpc,gpu_ms,display_refresh,sync_refresh,sync_qpc\n")
            rows = []
            for i, d in enumerate(displays):
                stats = ",," if d is None else f"{d},{d},{d*16}"
                rows.append(f"{i},2,0,{i//2+1},{i%2+1},{i+1},{i//2*32},0,0,1000,4.2,{stats}\n")
            path.write_text(header+"".join(rows))
            return summarize(path)

    def test_long_refresh_is_not_missing_present(self):
        r = self.run_case([1, 2, 4, 5])
        self.assertEqual((r["extra_refresh"],r["late_first"],r["min_skips"]),(1,1,0))
        self.assertEqual(r["max_ms"],32)
        self.assertEqual(r["batches"],2)
        self.assertEqual(r["first_to_original_p50"],16)

    def test_missing_poll_is_not_a_confirmed_drop(self):
        r = self.run_case([1, None, 3, 4])
        self.assertEqual((r["confirmed"],r["adjacent"],r["min_skips"]),(3,1,0))
        self.assertEqual(r["fps"],"")
        self.assertEqual(r["max_ms"],16)
        self.assertEqual(self.run_case([1, None, 2, 3])["min_skips"],1)

    def test_disjoint_or_incomplete(self):
        for displays in ([1,2,1,2], [1,2,3], [None]*4):
            with self.assertRaises(ValueError):
                self.run_case(displays)
