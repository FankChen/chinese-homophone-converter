# 同音字转换器

把中文 TXT 里的汉字随机换成**读音和声调相同**的其他汉字。试着把右边的句子读出声。

| 原文 | 一次随机转换的结果 |
| --- | --- |
| 你好，世界！今天天气很好。 | 拟郝，誓疥！巾添添泣狠郝。 |
| 银行行长说，音乐很动听。 | 吟航航掌説，茵粤狠冻厅。 |

**[下载 Windows 便携版（x64）](https://github.com/FankChen/chinese-homophone-converter/releases/latest/download/Chinese-Homophone-Converter-Windows-x64.zip)** · [版本记录](https://github.com/FankChen/chinese-homophone-converter/releases) · [使用说明](使用说明.md)

## 在 Windows 上使用

1. 解压下载的 ZIP，双击 `同音字转换器.exe`。无需安装 Python，词库已内置。
2. 拖入一份 TXT，或点「试用示例」。左右两栏对照原文和结果，鼠标指向汉字可查看拼音。
3. 点「重新随机」换一版。默认允许生僻字，取消勾选可让结果更容易读出声。
4. 点「另存为 TXT」。程序会建议文件名 `原名_同音字.txt`，不会覆盖已有文件。

所有转换都在本机完成。程序保留标点、空格、换行、数字、英文和表情，支持 UTF-8、GBK、GB18030 和带 BOM 的 UTF-16、UTF-32 输入，统一输出 UTF-8。

## 程序怎样判断读音

程序先依据词组和词频推断每个字的普通话读音。例如「银行」的「行」读 háng，「通行」的「行」读 xíng。每次出现的字独立抽取候选，优先选择读音稳定的常用字。

替换后，程序会再次检查整段拼音。如果相邻字改变了原来的读音，就重新选字或恢复局部原文。轻声、儿化及部分变调需要保留上下文，所以有些字会保持原样。

同一词库的复核也可能漏掉读音误判，尤其是人名、地名和古文。需要准确朗读时，请核对拼音提示。能听懂原文的人也可能听懂转换结果，请勿用它保护敏感信息。

## 从源码运行

使用 Python 3.10 或更高版本。仓库包含预先生成的 `lexicon.json.gz`，命令行版本只依赖 Python 标准库。

```shell
python homophone.py "文章.txt"
python homophone.py "文章.txt" --common-only --seed 42 -o "另一版.txt"
```

`--common-only` 只选常用候选字，`--seed` 用于复现随机结果。要启动桌面界面，请用带 Tk 的 Python 运行 `python app.py`。安装 `tkinterdnd2` 即可启用拖放。

### 测试与构建

```shell
python -m unittest discover -s tests -v
```

[读音样例](tests/reading_cases.tsv)覆盖多音字、轻声和常见语境。测试还检查逐字读音、随机性、编码、混合换行和文件防覆盖。打包与重建词库的步骤见[使用说明](使用说明.md)。

欢迎在 [Issues](https://github.com/FankChen/chinese-homophone-converter/issues) 提交读音问题，请附上能复现问题的简短例句、程序读音和预期读音，避免上传私人文档。

## 许可

本项目原创代码采用 [MIT 许可证](LICENSE)。离线词库和发行包所含的第三方数据与软件遵循各自的许可，来源、修改说明和授权条款见 [THIRD_PARTY_NOTICES.txt](THIRD_PARTY_NOTICES.txt)。
