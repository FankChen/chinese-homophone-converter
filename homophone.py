"""离线逐字同音转换。运行时只用标准库和预先生成的 lexicon.json.gz。"""

from __future__ import annotations

import argparse
import gzip
import json
import random
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from txt_io import read_txt, suggest_output, write_txt


# 保留所有非汉字。限制单个分词片段大小，避免无标点的长文占用过多内存。
HAN = re.compile(
    r"[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff"
    r"\U00020000-\U0002ee5f\U0002f800-\U0002fa1f\U00030000-\U0003347f]{1,16384}"
)

# 日常口语的轻声及常见歧义词。用本调表示一、不和连续三声。
PHRASES = {
    "东西": "dong1 xi5", "消息": "xiao1 xi5", "朋友": "peng2 you5",
    "喜欢": "xi3 huan5", "弟弟": "di4 di5", "妹妹": "mei4 mei5",
    "哥哥": "ge1 ge5", "姐姐": "jie3 jie5", "爷爷": "ye2 ye5",
    "奶奶": "nai3 nai5", "妈妈": "ma1 ma5", "爸爸": "ba4 ba5",
    "月亮": "yue4 liang5", "漂亮": "piao4 liang5", "地方": "di4 fang5",
    "名字": "ming2 zi5", "明白": "ming2 bai5", "衣服": "yi1 fu5",
    "知道": "zhi1 dao5", "意思": "yi4 si5", "时候": "shi2 hou5",
    "大夫": "dai4 fu5", "舒服": "shu1 fu5", "这个": "zhe4 ge5",
    "那个": "na4 ge5", "哪个": "na3 ge5", "几个": "ji3 ge5",
    "一个": "yi1 ge5", "我们": "wo3 men5", "他们": "ta1 men5",
    "都会": "dou1 hui4", "长大": "zhang3 da4", "长高": "zhang3 gao1",
    "长得": "zhang3 de5", "长出": "zhang3 chu1", "睡着": "shui4 zhao2",
    "还书": "huan2 shu1", "还钱": "huan2 qian2", "还给": "huan2 gei3",
    "种花": "zhong4 hua1", "种树": "zhong4 shu4", "种地": "zhong4 di4",
    "教书": "jiao1 shu1", "教会": "jiao1 hui4", "音乐": "yin1 yue4",
    "银行": "yin2 hang2", "行长": "hang2 zhang3", "出行": "chu1 xing2",
    "重庆": "chong2 qing4", "重复": "chong2 fu4", "重新": "chong2 xin1",
    "因为": "yin1 wei4", "为了": "wei4 le5", "为人": "wei2 ren2",
    "认为": "ren4 wei2", "成为": "cheng2 wei2", "作为": "zuo4 wei2",
    "看见": "kan4 jian4", "多少": "duo1 shao5", "怎么": "zen3 me5",
    "重重叠叠": "chong2 chong2 die2 die2", "重重困难": "chong2 chong2 kun4 nan2",
    "归还": "gui1 huan2", "偿还": "chang2 huan2", "往还": "wang3 huan2",
    "转换为": "zhuan3 huan4 wei2", "转化为": "zhuan3 hua4 wei2",
    "一行": "yi1 hang2", "一行人": "yi1 xing2 ren2", "一行行": "yi1 hang2 hang2",
    "一行字": "yi1 hang2 zi4", "发卡行": "fa1 ka3 hang2", "发卡银行": "fa1 ka3 yin2 hang2",
    "尽可能": "jin3 ke3 neng2", "尽可能地": "jin3 ke3 neng2 de5",
    "想尽": "xiang3 jin4", "用尽": "yong4 jin4",
    "处处": "chu4 chu4", "处所": "chu4 suo3", "何日还": "he2 ri4 huan2",
    "不复还": "bu4 fu4 huan2", "照我还": "zhao4 wo3 huan2",
    "不好意思": "bu4 hao3 yi4 si5", "原来": "yuan2 lai2", "告诉": "gao4 su5",
}


@dataclass(frozen=True)
class Result:
    text: str
    total: int
    changed: int


class Dictionary:
    def __init__(self):
        with gzip.open(Path(__file__).with_name("lexicon.json.gz"), "rt", encoding="utf-8") as f:
            data = json.load(f)
        self.sounds = data["sounds"]
        self.pools = data["pools"]
        self.words = data["words"]
        self.singles = data["singles"]
        self.table = str.maketrans(data["simplified"])
        for word, pronunciation in PHRASES.items():
            existing = self.words.get(word, 0)
            weight = existing if isinstance(existing, int) else existing[0]
            self.words[word] = [max(70, weight), pronunciation]
        self.max_length = {}
        for word in self.words:
            self.max_length[word[0]] = max(len(word), self.max_length.get(word[0], 0))

    def readings(self, text: str, spans: list | None = None) -> list[str]:
        """按词频做动态规划分词，返回逐字对应的带调拼音，未知字用空串。"""
        simple = text.translate(self.table)
        n = len(simple)
        score = [0] * (n + 1)
        ends = list(range(1, n + 1))
        for i in range(n - 1, -1, -1):
            c = simple[i]
            best = score[i + 1] + min(100, self.singles.get(c, 0)) - 180
            limit = min(n, i + self.max_length.get(c, 1))
            for j in range(i + 2, limit + 1):
                item = self.words.get(simple[i:j])
                if item is None:
                    continue
                weight = item if isinstance(item, int) else max(32, item[0])
                value = score[j] + weight - 180
                if value >= best:
                    best, ends[i] = value, j
            score[i] = best

        sounds = [self.sounds.get(c, "") for c in text]
        i = 0
        while i < n:
            j = ends[i]
            if spans is not None:
                spans.extend([(i, j)] * (j - i))
            if j == i + 1:
                sounds[i] = _context(simple, i, sounds[i])
            else:
                item = self.words[simple[i:j]]
                if isinstance(item, list):
                    sounds[i:j] = item[1].split()
                else:
                    sounds[i:j] = [self.sounds.get(c, "") for c in simple[i:j]]
            i = j
        return sounds

    @lru_cache(maxsize=16384)
    def choices(self, char: str, sound: str, allow_rare: bool = True) -> str:
        # 排除原字后再抽样。同一个字出现多次时，每次都重新抽取。
        for pool in self.pools.get(sound, ()):
            options = pool.replace(char, "")
            if options or not allow_rare:
                return options.translate(_AVOID) or options
        return ""


_AVOID = str.maketrans("", "", "婊屎肏妓嫖粪")


def _context(text: str, i: int, default: str) -> str:
    """补足词典不能覆盖的单字用法。"""
    c = text[i]
    prev = text[i - 1] if i else " "
    after = text[i + 1] if i + 1 < len(text) else " "
    if c == "得":
        if prev in "我你他她它咱们都也还可就非总只又才那这再" or i == 0:
            return "dei3"
        if prev not in "获赢求值取懂记失免所相难":
            return "de5"
    if c == "地" and i and after != " " and prev not in "土陆大平场天原当基本外内各领高洼山林草空":
        return "de5"
    if c == "个" and prev in "是有这那哪几来做买找放给换每帮":
        return "ge5"
    if c in "行只" and prev in "几两一二三四五六七八九十百千万每多半些":
        return "hang2" if c == "行" else "zhi1"
    if c == "长" and (prev in "很特真多太最较更好又有修" or after in "短久路河城度发篇文"):
        return "chang2"
    if c == "数" and (prev in "正再来在着" or after in "钱数星羊清完"):
        return "shu3"
    if c == "种" and (after in "了下上着菜田瓜粮庄满稻" or prev in "栽耕"):
        return "zhong4"
    if c == "教" and after in "我你他她它孩了过给人小数语英":
        return "jiao1"
    if c == "还" and after in "给清债款回钱贷书":
        return "huan2"
    if c == "好" and after in "学客奇胜色动赌":
        return "hao4"
    if c == "为" and prev in "作身成认视以化变称换转改定誉名分译":
        return "wei2"
    return default


@lru_cache(1)
def dictionary() -> Dictionary:
    return Dictionary()


def reading_guide(text: str) -> list[str]:
    """逐字对齐的原文读音，供界面提示，非汉字留空。"""
    guide = [""] * len(text)
    for match in HAN.finditer(text):
        guide[match.start():match.end()] = dictionary().readings(match.group())
    return guide


def _convert_run(source: str, lex: Dictionary, rng: random.Random, allow_rare: bool) -> str:
    spans = []
    sounds = lex.readings(source, spans)
    chars = list(source)
    for i, (char, sound) in enumerate(zip(source, sounds)):
        # 儿化及“一、不”的变调依赖邻字，保留这些位置以便自然连读。
        if char in "儿兒" and i and sound == "er2":
            continue
        if i + 1 < len(source):
            if char == "一" and (i == 0 or source[i - 1] != "第"):
                continue
            if char == "不" and sounds[i + 1].endswith("4"):
                continue
        options = lex.choices(char, sound, allow_rare)
        if options:
            chars[i] = rng.choice(options)

    # 替换还可能改变相邻原字的读音，例如“睡着”中的“着”。先重选造成冲突
    # 的候选，仍冲突就局部恢复原词，直到整段拼音（包括保留字）完全一致。
    for attempt in range(8):
        result = "".join(chars)
        actual = lex.readings(result)
        if actual == sounds:
            return result
        for i, (wanted, found) in enumerate(zip(sounds, actual)):
            if wanted == found:
                continue
            if chars[i] != source[i]:
                others = lex.choices(source[i], wanted, allow_rare).replace(chars[i], "")
                chars[i] = rng.choice(others) if others and attempt < 2 else source[i]
            else:
                left, right = spans[i]
                if chars[left:right] == list(source[left:right]):
                    radius = 1 << min(attempt, 4)
                    left = max(left - radius, 0)
                    if attempt or left == i or chars[left] == source[left]:
                        right += radius
                chars[left:right] = source[left:right]
    return source


def convert(text: str, seed: int | None = None, *, allow_rare: bool = True) -> Result:
    """转换字符串并统计替换数，指定 seed 可复现相同结果。"""
    lex = dictionary()
    rng = random.Random(seed)
    total = changed = 0

    def replace(match: re.Match) -> str:
        nonlocal total, changed
        source = match.group()
        result = _convert_run(source, lex, rng, allow_rare)
        total += len(source)
        changed += sum(a != b for a, b in zip(source, result))
        return result

    result = HAN.sub(replace, text)
    return Result(result, total, changed)


def main():
    parser = argparse.ArgumentParser(description="逐字随机替换成普通话同音同调字，保留标点和排版。")
    parser.add_argument("input", type=Path, help="原始 TXT 文件")
    parser.add_argument("-o", "--output", type=Path, help="另存路径（不可覆盖已有文件）")
    parser.add_argument("--seed", type=int, help="固定随机种子以复现结果")
    parser.add_argument("--common-only", action="store_true", help="找不到常用候选字时保留原字")
    args = parser.parse_args()
    try:
        source, _ = read_txt(args.input)
        result = convert(source, args.seed, allow_rare=not args.common_only)
        target = write_txt(args.output or suggest_output(args.input), result.text)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(f"已替换 {result.changed} / {result.total} 个汉字，已保存至 {target}")


if __name__ == "__main__":
    main()
