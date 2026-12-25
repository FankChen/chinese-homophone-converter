import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from homophone import Result, convert, dictionary, reading_guide


HERE = Path(__file__).resolve().parent
CASES = [
    (text, sounds.split())
    for line in (HERE / "reading_cases.tsv").read_text("utf-8").splitlines()
    if line.strip()
    for text, sounds in [line.split("\t")]
]


class HomophoneTests(unittest.TestCase):
    def test_contextual_readings(self):
        self.assertTrue(CASES)
        for source, expected in CASES:
            with self.subTest(source=source):
                self.assertEqual(len(source), len(expected))
                self.assertEqual(reading_guide(source), expected)

    def test_each_replacement_has_the_expected_syllable_and_tone(self):
        lex = dictionary()
        for source, expected in CASES:
            for allow_rare in (True, False):
                for seed in (0, 17, 101):
                    with self.subTest(source=source, allow_rare=allow_rare, seed=seed):
                        result = convert(source, seed, allow_rare=allow_rare)
                        self.assertEqual(len(result.text), len(source))
                        self.assertEqual(result.total, len(source))
                        actual = reading_guide(result.text)
                        self.assertEqual(actual, expected, result.text)
                        changed = 0
                        for i, (old, new) in enumerate(zip(source, result.text)):
                            if old != new:
                                changed += 1
                                # 同时核对候选字的本音和放回整句后的读音。
                                self.assertEqual(lex.sounds[new], expected[i], new)
                                self.assertEqual(actual[i], expected[i], result.text)
                        self.assertEqual(result.changed, changed)

    def test_non_han_characters_keep_their_positions(self):
        parts = ("“", "！”\r\n　\t", "A/B 123…🙂\r", "\n\n끝。")
        source = "音".join(parts)
        result = convert(source, seed=9)
        self.assertEqual((result.total, result.changed), (3, 3))
        self.assertEqual(len(source), len(result.text))
        expected = ["yin1" if ch == "音" else "" for ch in source]
        self.assertEqual(reading_guide(result.text), expected)
        for old, new in zip(source, result.text):
            if old != "音":
                self.assertEqual(new, old)

    def test_empty_and_non_chinese_text(self):
        for source in ("", " \t\r\n", "A — 123.4%！？🙂"):
            self.assertEqual(convert(source), Result(source, 0, 0))
            self.assertEqual(reading_guide(source), [""] * len(source))

    def test_no_alternative_or_unknown_reading(self):
        source = "的，喵，\U0003347f"
        self.assertEqual(convert(source), Result(source, 3, 0))

    def test_random_choice_per_occurrence_and_reproducible_seed(self):
        source = "是" * 32
        first = convert(source, seed=42)
        self.assertEqual(first.changed, len(source))
        self.assertGreater(len(set(first.text)), 1)
        self.assertEqual(first, convert(source, seed=42))
        self.assertNotEqual(first, convert(source, seed=43))

    def test_common_only_does_not_use_rare_fallback(self):
        source = "雪，音"
        limited = convert(source, seed=5, allow_rare=False)
        self.assertEqual(limited.text[0], "雪")
        self.assertEqual(limited.changed, 1)
        full = convert(source, seed=5)
        self.assertEqual(full.changed, 2)
        self.assertEqual(reading_guide(full.text), ["xue3", "", "yin1"])

    def test_long_unpunctuated_run(self):
        source = "音" * 16385
        result = convert(source, seed=17)
        self.assertEqual((result.total, result.changed), (len(source), len(source)))
        self.assertEqual(reading_guide(result.text), ["yin1"] * len(source))


class CommandLineTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.source = Path(folder.name) / "原始 文本.txt"

    def run_cli(self, *args):
        return subprocess.run(
            [sys.executable, "-B", "-X", "utf8", HERE.parent / "homophone.py", self.source, *args],
            cwd=self.source.parent, capture_output=True, encoding="utf-8", timeout=30,
        )

    def test_gbk_input_unique_output_and_no_overwrite(self):
        source = "清晨的阳光照进房间。\r\n雪，音！\t2026\n"
        self.source.write_bytes(source.encode("gbk"))
        old_output = self.source.with_name("原始 文本_同音字.txt")
        old_output.write_bytes(b"existing")
        run = self.run_cli("--seed", "37", "--common-only")
        self.assertEqual(run.returncode, 0, run.stderr)
        output = self.source.with_name("原始 文本_同音字_2.txt")
        expected = convert(source, 37, allow_rare=False).text
        self.assertEqual(output.read_bytes(), expected.encode("utf-8"))
        self.assertEqual(old_output.read_bytes(), b"existing")
        refused = self.run_cli("-o", self.source)
        self.assertNotEqual(refused.returncode, 0)
        self.assertIn("已存在", refused.stderr)
        self.assertEqual(self.source.read_bytes(), source.encode("gbk"))

    def test_empty_file_and_explicit_output(self):
        self.source.write_bytes(b"")
        output = self.source.with_name("空白结果.txt")
        run = self.run_cli("--output", output)
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual(output.read_bytes(), b"")


if __name__ == "__main__":
    unittest.main()
