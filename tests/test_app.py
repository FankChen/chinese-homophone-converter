"""在隐藏的 Tk 容器内走完整转换流程，系统文件对话框用测试路径替代。"""
import sys
import tempfile
import time
import tkinter as tk
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from app import App, EXAMPLE, LIMIT, marked
from homophone import reading_guide


class DesktopTests(unittest.TestCase):
    def setUp(self):
        try:
            self.root = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(str(exc))
        self.root.withdraw()
        self.addCleanup(self.root.destroy)
        with patch.object(sys, "argv", ["app.py"]):
            self.app = App(self.root, False)
        self.addCleanup(self.app.pool.shutdown)
        self.errors = []
        self.root.report_callback_exception = lambda *err: self.errors.append(err[1])

    def wait_ready(self):
        stop = time.monotonic() + 15
        while time.monotonic() < stop:
            self.root.update()
            if self.errors:
                raise self.errors[0]
            if not self.app.busy and self.app.result is not None:
                return
            time.sleep(0.01)
        self.fail("转换未能及时完成")

    def test_example_and_reroll(self):
        self.app.load(None)
        self.wait_ready()
        self.assertEqual(self.app.source, EXAMPLE)
        before = self.app.result.text
        self.assertEqual(self.app.panes[1].get("1.0", "end-1c"), before)
        self.app.reroll()
        self.wait_ready()
        self.assertNotEqual(before, self.app.result.text)
        self.assertEqual(reading_guide(before), reading_guide(self.app.result.text))
        self.assertEqual([marked(k) for k in ("zhong1", "shui3", "lv4", "de5", "liu2", "ou3")],
                         ["zhōng", "shuǐ", "lǜ", "de（轻声）", "liú", "ǒu"])

    def test_load_drop_and_save_entire_file(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "测试 文件.txt"
            text = "你好！🙂\tABC\r\n" + "清晨，阳光照进房间。\r" * 1300
            path.write_bytes(text.encode("utf-8-sig"))
            with patch("app.filedialog.askopenfilename", return_value=str(path)):
                self.app.open()
            self.wait_ready()
            self.assertEqual(self.app.source, text)
            event = SimpleNamespace(data="{" + path.as_posix() + "}")
            self.assertEqual(self.app.drop(event), "copy")
            self.wait_ready()
            self.assertLessEqual(len(self.app.samples[1]), LIMIT)
            self.assertGreater(len(self.app.result.text), LIMIT)
            output = path.with_name("结果.txt")
            with patch("app.filedialog.asksaveasfilename", return_value=str(output)) as dialog:
                self.app.save()
                self.assertEqual(dialog.call_args.kwargs["initialfile"], "测试 文件_同音字.txt")
            self.assertEqual(output.read_bytes(), self.app.result.text.encode("utf-8"))
            self.assertEqual(path.read_bytes(), text.encode("utf-8-sig"))
            self.assertEqual(reading_guide(text), reading_guide(self.app.result.text))


if __name__ == "__main__":
    unittest.main()
