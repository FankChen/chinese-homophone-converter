"""把拼音词典和分词频率压缩为随程序分发的离线数据。仅在构建时运行。"""

import gzip
import json
import math
import re
from collections import defaultdict
from functools import lru_cache
from importlib.util import find_spec
from pathlib import Path

from pypinyin.constants import PHRASES_DICT, PINYIN_DICT
from pypinyin.contrib.tone_convert import to_tone3
from pypinyin_dict.phrase_pinyin_data.large_pinyin import phrases_dict as large
from pypinyin_dict.pinyin_data.kmandarin_8105 import pinyin_dict as common
from pypinyin_dict.pinyin_data.ktghz2013 import pinyin_dict as standard
from pypinyin_dict.pinyin_data.kxhc1983 import pinyin_dict as modern

TARGET = Path(__file__).with_name("lexicon.json.gz")


@lru_cache(None)
def tone(raw):
    return to_tone3(raw.lower(), neutral_tone_with_five=True)


def read_data(package, file):
    return (Path(find_spec(package).origin).parent / file).read_text("utf-8").splitlines()


def rank(char, sound, freq):
    """从现代读音较稳定的常用字开始，最后才使用基本区的生僻字。"""
    code = ord(char)
    if not 0x4E00 <= code <= 0x9FFF or char in "一不儿谁什地得了的着夞氵氺牜龰鯐亻礻":
        return None
    if sound.endswith("5"):
        return 0 if char in "吗嘛" else None
    if code in common and tone(common[code].split(",")[0]) != sound:
        return None
    variants = set()
    for table in (standard, modern):
        if code in table:
            variants.update(tone(v) for v in table[code].split(","))
    if variants and sound not in variants:
        return None
    try:
        first = char.encode("gb2312")[0] <= 0xD7
    except UnicodeEncodeError:
        first = False
    if char in "旎趣瞰铬各筱雯叻哗":
        return 0
    if not variants:
        return 3 if "," not in PINYIN_DICT[code] else None
    if len(variants) == 1:
        if first:
            return 0
        return 1 if freq >= 5 or code in standard else 2
    # 明显多音的字不作候选，少数有罕用异读的常用字可作为备选。
    if first and "," not in standard.get(code, ","):
        return 1
    if char in "觑":
        return 1
    return None


def main():
    freq = {}
    for line in read_data("jieba", "dict.txt"):
        word, count, _ = line.split()
        freq[word] = int(count)
    simplified = {}
    for line in read_data("opencc", "dictionary/TSCharacters.txt"):
        src, dest, *_ = line.split()
        if len(src) == len(dest) == 1:
            simplified[src] = dest

    sounds = {}
    pools = defaultdict(lambda: [""] * 4)
    for code, values in sorted(PINYIN_DICT.items()):
        char = chr(code)
        sound = tone(values.split(",")[0])
        sound = {"子": "zi3", "谁": "shei2", "卜": "bu3"}.get(char, sound)
        if not re.fullmatch("[a-z]+[1-5]", sound):
            continue
        sounds[char] = sound
        level = rank(char, sound, freq.get(char, 0))
        if level is not None and char not in simplified:
            pools[sound][level] += char

    # 只有简体本字而没有其他候选的音，最后可用读音一致的繁体字。
    for variant, original in simplified.items():
        sound = sounds.get(original)
        if (sound and not sound.endswith("5") and sounds.get(variant) == sound
                and 0x4E00 <= ord(variant) <= 0x9FFF and original in "说过给热转写论内远让乱坏发妈劝"):
            pools[sound][2] += variant

    # 保留会影响读音的词，并用有词频的常用词确定边界，避免跨词误判。
    words = {}
    for word, raw in (PHRASES_DICT | large).items():
        if not 2 <= len(word) <= 12 or len(word) != len(raw) or not all(raw):
            continue
        if not all(c in sounds for c in word):
            continue
        readings = [tone(s[0]) if c not in "一不谁" else sounds[c]
                    for c, s in zip(word, raw)]
        if not all(re.fullmatch("[a-z]+[1-5]", r) for r in readings):
            continue
        regular = all(sounds[c] == s for c, s in zip(word, readings))
        count = freq.get(word, 0)
        if regular and count < 4:
            continue
        # 整数权重为对数词频。没有额外读音的词不重复存拼音。
        score = round(10 * math.log(max(2, count)))
        words[word] = [score, " ".join(readings)] if not regular else score
    singles = {c: round(10 * math.log(n)) for c, n in freq.items()
               if len(c) == 1 and c in sounds and n > 0}
    data = dict(sounds=sounds, pools=pools, words=words, singles=singles, simplified=simplified)
    content = json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    TARGET.write_bytes(gzip.compress(content, compresslevel=9, mtime=0))
    print(f"{len(sounds)} 字，{len(words)} 个词，{len(pools)} 组候选，{TARGET.stat().st_size:,} 字节")


if __name__ == "__main__":
    main()
