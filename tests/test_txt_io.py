import codecs
import errno
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from txt_io import read_txt, suggest_output, write_txt


class TxtIOTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "章节 1.开场.TXT"

    def test_unicode_text_and_line_endings(self):
        text = "你好，\t世界！\r\n 𠀀、🙂\n\r尾声…\r"
        for bom, codec, label in (
            (b"", "utf-8", "UTF-8"),
            (codecs.BOM_UTF8, "utf-8", "UTF-8 BOM"),
            (codecs.BOM_UTF16_LE, "utf-16-le", "UTF-16 LE"),
            (codecs.BOM_UTF16_BE, "utf-16-be", "UTF-16 BE"),
            (codecs.BOM_UTF32_LE, "utf-32-le", "UTF-32 LE"),
            (codecs.BOM_UTF32_BE, "utf-32-be", "UTF-32 BE"),
            (b"", "gb18030", "GB18030"),
        ):
            with self.subTest(label=label):
                self.path.write_bytes(bom + text.encode(codec))
                self.assertEqual(read_txt(str(self.path)), (text, label))

    def test_gbk(self):
        text = "你好，朋友！\r\n中文简体、繁體。"
        self.path.write_bytes(text.encode("gbk"))
        self.assertEqual(read_txt(self.path), (text, "GB18030"))

    def test_plain_utf16_without_bom(self):
        for text in ("你好，世界！", "中文\r\n第二行\n", "Text 123", "甲乙🙂𠀀\r\n"):
            for codec, label in (("utf-16-le", "UTF-16 LE"), ("utf-16-be", "UTF-16 BE")):
                with self.subTest(text=text, codec=codec):
                    self.path.write_bytes(text.encode(codec))
                    self.assertEqual(read_txt(self.path), (text, label))

    def test_invalid_binary_and_truncated_bom_text(self):
        for data in (
            b"\x00\x00\x00\x00", b"\x81", b"PK\x03\x04\x00\x00",
            codecs.BOM_UTF8 + b"\xff\xfe", codecs.BOM_UTF16_BE + b"\x12",
        ):
            with self.subTest(data=data):
                self.path.write_bytes(data)
                with self.assertRaisesRegex(ValueError, "UTF-8"):
                    read_txt(self.path)

    def test_empty_and_ascii(self):
        for data in (b"", b"x\r\ny\nz\r", b"  \t "):
            self.path.write_bytes(data)
            self.assertEqual(read_txt(self.path), (data.decode("ascii"), "UTF-8"))

    def test_unique_output_names_and_no_overwrite(self):
        self.path.write_bytes(b"original")
        for suffix in ("", "_2", "_3"):
            dest = suggest_output(self.path)
            self.assertEqual(dest.name, f"章节 1.开场_同音字{suffix}.txt")
            text = "甲乙🙂\n丙\r丁\r\n"
            self.assertEqual(write_txt(str(dest), text), dest)
            self.assertEqual(dest.read_bytes(), text.encode("utf-8"))
        with self.assertRaisesRegex(FileExistsError, "已存在"):
            write_txt(self.path, "新内容")
        self.assertEqual(self.path.read_bytes(), b"original")

    def test_failed_write_cleanup(self):
        original_open = Path.open

        def disk_full(path, mode):
            stream = original_open(path, mode)
            stream.write(b"partial")
            stream.write = Mock(side_effect=OSError(errno.ENOSPC, "空间不足"))
            return stream

        with patch.object(Path, "open", disk_full):
            with self.assertRaisesRegex(OSError, "无法保存"):
                write_txt(self.path, "正文")
        self.assertFalse(self.path.exists())

    def test_missing_file(self):
        with self.assertRaisesRegex(FileNotFoundError, "无法读取"):
            read_txt(self.path)


if __name__ == "__main__":
    unittest.main()
