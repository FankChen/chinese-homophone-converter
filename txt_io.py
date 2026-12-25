"""中文 TXT 的无损读写。使用字节接口以保留原文中混用的 CR、LF 和 CRLF。"""

import codecs
import re
from contextlib import suppress
from pathlib import Path


# UTF-32 LE 的文件头以 UTF-16 LE 的文件头开头，需优先检测。
_BOMS = (
    (codecs.BOM_UTF32_LE, "utf-32-le", "UTF-32 LE"),
    (codecs.BOM_UTF32_BE, "utf-32-be", "UTF-32 BE"),
    (codecs.BOM_UTF8, "utf-8", "UTF-8 BOM"),
    (codecs.BOM_UTF16_LE, "utf-16-le", "UTF-16 LE"),
    (codecs.BOM_UTF16_BE, "utf-16-be", "UTF-16 BE"),
)
_CONTROL = re.compile(r"[\x00-\x08\x0e-\x1f\x7f-\x9f]")
_COMMON = re.compile(r"[\u3000-\u303f\u3400-\u9fff\uff01-\uff5e\U0001f000-\U000323af]")
_INVALID = "无法识别文本编码或文件包含二进制数据。请将原文另存为 UTF-8 纯文本后重试。"


def _decode(data: bytes, codec: str) -> str | None:
    try:
        text = data.decode(codec)
    except UnicodeDecodeError:
        return None
    return None if _CONTROL.search(text) else text


def _guess_utf16(data: bytes) -> tuple[str, str] | None:
    """无 BOM 时只接受一种字节序明显更像中文或 ASCII 文本的情况。"""
    if len(data) < 4 or len(data) % 2:
        return None
    candidates = []
    for codec, label in (("utf-16-le", "UTF-16 LE"), ("utf-16-be", "UTF-16 BE")):
        text = _decode(data, codec)
        if text is None:
            continue
        sample = text[:2048]
        # 字节序颠倒时，ASCII 也可能碰巧变成汉字。优先计入对齐的 ASCII。
        ascii_count = sum(ch.isascii() for ch in sample)
        common = len(_COMMON.findall(sample))
        if ascii_count + common >= 0.9 * len(sample):
            candidates.append((ascii_count * 2 + common, text, label))
    if not candidates:
        return None
    if len(candidates) == 2 and candidates[0][0] == candidates[1][0]:
        return None
    _, text, label = max(candidates)
    return text, label


def read_txt(path: str | Path) -> tuple[str, str]:
    """返回文本和编码名称。文件头明确指定编码时，解码失败就报错。"""
    path = Path(path)
    try:
        data = path.read_bytes()
    except OSError as exc:
        raise type(exc)(exc.errno, f"无法读取文件。{exc.strerror}", str(path)) from exc

    for bom, codec, label in _BOMS:
        if data.startswith(bom):
            text = _decode(data[len(bom):], codec)
            if text is None:
                raise ValueError(_INVALID)
            return text, label

    for codec, label in (("utf-8", "UTF-8"), ("gb18030", "GB18030")):
        text = _decode(data, codec)
        if text is not None:
            return text, label
    guess = _guess_utf16(data)
    if guess is not None:
        return guess
    raise ValueError(_INVALID)


def suggest_output(path: str | Path) -> Path:
    """在原文件旁生成未使用的名称，实际写入时仍会再次防止覆盖。"""
    path = Path(path)
    stem = path.stem + "_同音字"
    candidate = path.with_name(stem + ".txt")
    number = 2
    while candidate.exists() or candidate.is_symlink():
        candidate = path.with_name(f"{stem}_{number}.txt")
        number += 1
    return candidate


def write_txt(path: str | Path, text: str) -> Path:
    """用无 BOM 的 UTF-8 新建 TXT，绝不覆盖已有文件。"""
    path = Path(path)
    data = text.encode("utf-8")
    created = False
    try:
        with path.open("xb") as stream:
            created = True
            stream.write(data)
    except FileExistsError as exc:
        raise FileExistsError(exc.errno, "文件已存在，请使用其他名称", str(path)) from exc
    except OSError as exc:
        if created:
            with suppress(OSError):
                path.unlink()
        raise type(exc)(exc.errno, f"无法保存文件。{exc.strerror}", str(path)) from exc
    return path
