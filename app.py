"""同音字转换器的桌面界面。每次只处理一篇文章，原始内容始终保存在界面控件之外。"""

from __future__ import annotations

import ctypes
import sys
import tkinter as tk
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from homophone import convert, reading_guide
from txt_io import read_txt, suggest_output, write_txt


NAME = "同音字转换器"
BG, CARD, LINE = "#f5f6fb", "#ffffff", "#dde0ed"
INK, SUB, VIOLET, PALE = "#1e2339", "#616a83", "#5347cd", "#efeefe"
FONT = "Microsoft YaHei UI"
LIMIT = 12000
EXAMPLE = (
    "清晨，阳光透过窗帘，照在书桌上。\n\n"
    "“今天去哪里？”她轻轻地问。\n"
    "“去看海吧！听说，傍晚的海面会变成金色。”\n\n"
    "我们周六 8:30 在银行见面，一起出发。"
)


def marked(sound: str) -> str:
    """把内部拼音 yi1、lv4 等显示为带调拼音。"""
    syllable = sound[:-1].replace("v", "ü")
    if sound.endswith("5"):
        return syllable + "（轻声）"
    marks = dict(a="āáǎà", o="ōóǒò", e="ēéěè", i="īíǐì", u="ūúǔù", ü="ǖǘǚǜ")
    for part in ("a", "e", "ou", "iu", "ui", "o", "i", "u", "ü"):
        if part in syllable:
            vowel = part[-1] if part != "ou" else "o"
            return syllable.replace(vowel, marks[vowel][int(sound[-1]) - 1], 1)
    return sound


def label(parent, text, size=11, color=INK, bold=False, **kw):
    return tk.Label(parent, text=text, font=(FONT, size, "bold" if bold else "normal"),
                    fg=color, bg=parent["bg"], bd=0, padx=0, pady=0, **kw)


def frame(parent, color=None, **kw):
    return tk.Frame(parent, bg=color or parent["bg"], bd=0, **kw)


class App:
    def __init__(self, root, drag):
        self.root = root
        self.drag = drag
        self.scale = root.winfo_fpixels("1i") / 96
        p = self.p
        root.title(NAME)
        root.configure(bg=BG)
        sw, sh = root.winfo_screenwidth(), root.winfo_screenheight()
        w, h = min(p(920), sw - p(40)), min(p(620), sh - p(110))
        root.geometry(f"{w}x{h}+{(sw-w)//2}+{max(0, (sh-h)//2-p(28))}")
        root.minsize(min(w, p(705)), min(h, p(470)))
        icon = Path(__file__).with_name("wave.ico")
        if sys.platform == "win32" and icon.exists():
            root.iconbitmap(default=str(icon))
        self.pool = ThreadPoolExecutor(max_workers=1)
        self.busy = False
        self.source = self.result = self.path = None
        self.rare = tk.BooleanVar(value=True)
        header = frame(root, CARD)
        header.pack(fill="x")
        self.logo(header).pack(side="left", padx=(p(28), p(12)), pady=p(17))
        label(header, NAME, 15, bold=True).pack(side="left")
        label(header, "仅在本机处理", 10, SUB).pack(side="right", padx=(p(7), p(28)))
        label(header, "●", 10, "#209571").pack(side="right")
        frame(root, LINE, height=1).pack(fill="x")
        self.body = frame(root)
        self.body.pack(fill="both", expand=True, padx=p(28), pady=(p(22), p(20)))
        self.home()
        if drag:
            self.body.drop_target_register("DND_Files")
            self.body.dnd_bind("<<Drop>>", self.drop)
        root.bind("<Control-o>", lambda _: self.open())
        root.bind("<Control-s>", lambda _: self.save())
        root.bind("<Control-r>", lambda _: self.reroll())
        if len(sys.argv) > 1:
            root.after(80, lambda: self.load(Path(sys.argv[1])))

    def p(self, value):
        return round(value * self.scale)

    def logo(self, parent, large=False):
        p = self.p
        size = p(88 if large else 36)
        c = tk.Canvas(parent, width=size, height=size, bg=parent["bg"], highlightthickness=0)
        center = size / 2
        unit = size / 36
        radius = unit * 10
        background = PALE if large else VIOLET
        c.create_rectangle(radius, 0, size-radius, size, fill=background, width=0)
        c.create_rectangle(0, radius, size, size-radius, fill=background, width=0)
        for x in (0, size - 2 * radius):
            for y in (0, size - 2 * radius):
                c.create_oval(x, y, x+2*radius, y+2*radius, fill=background, width=0)
        for i, height in enumerate((3, 7, 10, 5, 8, 3)):
            x = center + (i-2.5) * unit * 4
            c.create_line(x, center-height*unit, x, center+height*unit,
                          fill=VIOLET if large else CARD, width=unit*2.4, capstyle="round")
        return c

    def button(self, parent, title, action, primary=False):
        p = self.p
        normal = VIOLET if primary else CARD
        hover = "#4135b6" if primary else PALE
        outer = frame(parent, VIOLET if primary else "#cfd3e4")
        widget = tk.Button(outer, text=title, font=(FONT, 11, "bold" if primary else "normal"),
                           command=action, bg=normal, activebackground=hover, cursor="hand2",
                           fg=CARD if primary else INK, activeforeground=CARD if primary else INK,
                           relief="flat", overrelief="flat", bd=0, highlightthickness=0,
                           padx=p(16), pady=p(7), takefocus=1)
        widget.pack(padx=1, pady=1)
        widget.bind("<Enter>", lambda _: widget.configure(bg=hover))
        widget.bind("<Leave>", lambda _: widget.configure(bg=normal))
        widget.bind("<Return>", lambda _: widget.invoke())
        return outer

    def clear(self):
        for widget in self.body.winfo_children():
            widget.destroy()

    def home(self):
        p = self.p
        self.clear()
        footer = frame(self.body)
        footer.pack(side="bottom", fill="x", pady=(p(16), 0))
        label(footer, "支持 UTF-8、GBK、GB18030 和 UTF-16", 10, SUB).pack(side="left")
        label(footer, "另存为 UTF-8，原文件不变", 10, SUB).pack(side="right")
        box = tk.Canvas(self.body, bg=CARD, bd=0, highlightthickness=0, width=1, height=1)
        box.pack(fill="both", expand=True)
        def outline(e):
            box.delete("outline")
            box.create_rectangle(1, 1, e.width-2, e.height-2, dash=(7, 5),
                                 outline="#b6b9df", width=p(2), tags="outline")
        box.bind("<Configure>", outline)
        center = frame(box)
        center.place(relx=0.5, rely=0.5, anchor="center")
        self.logo(center, True).pack(pady=(0, p(18)))
        title = "把 TXT 文件拖到这里" if self.drag else "选择要转换的 TXT 文件"
        label(center, title, 19, bold=True).pack()
        label(center, "随机替换为同音同调的汉字，保留标点、空格和换行", 11, SUB).pack(pady=(p(8), p(24)))
        buttons = frame(center)
        buttons.pack()
        self.button(buttons, "打开 TXT 文件", self.open, True).pack(side="left")
        self.button(buttons, "试用示例", lambda: self.load(None)).pack(side="left", padx=(p(12), 0))
        box.bind("<Button-1>", lambda _: self.open())

    def open(self):
        if self.busy:
            return
        selected = filedialog.askopenfilename(parent=self.root, title="选择中文 TXT 文件",
                                               filetypes=[("文本文件", "*.txt")])
        if selected:
            self.load(Path(selected))

    def drop(self, event):
        if self.busy:
            return "refuse_drop"
        files = self.root.tk.splitlist(event.data)
        if len(files) != 1:
            messagebox.showinfo(NAME, "请一次拖入一个 TXT 文件。", parent=self.root)
            return "refuse_drop"
        self.root.after_idle(lambda: self.load(Path(files[0])))
        return "copy"

    def load(self, path):
        if self.busy:
            return
        if path is not None and path.suffix.lower() != ".txt":
            messagebox.showerror(NAME, "请选择扩展名为 .txt 的纯文本文件。", parent=self.root)
            return
        self.process(path, False)

    def reroll(self):
        if not self.busy and self.source is not None:
            self.process(self.path, True)

    def process(self, path, reuse):
        self.busy = True
        allow_rare = self.rare.get()
        self.clear()
        loading = frame(self.body)
        loading.place(relx=0.5, rely=0.5, anchor="center")
        label(loading, "正在逐字转换…", 14, bold=True).pack(pady=self.p(14))
        progress = ttk.Progressbar(loading, mode="indeterminate", length=self.p(240))
        progress.pack()
        progress.start(12)

        def work():
            if reuse:
                text, encoding = self.source, self.encoding
            else:
                text, encoding = read_txt(path) if path else (EXAMPLE, "UTF-8")
            return text, encoding, convert(text, allow_rare=allow_rare)

        job = self.pool.submit(work)
        def finish():
            if not job.done():
                self.root.after(45, finish)
                return
            progress.stop()
            self.busy = False
            try:
                self.source, self.encoding, self.result = job.result()
                self.path = path
            except Exception as exc:
                messagebox.showerror("无法转换", str(exc), parent=self.root)
            if self.result is None:
                self.home()
            else:
                self.preview()
        self.root.after(45, finish)

    def preview(self):
        p = self.p
        self.clear()
        top = frame(self.body)
        top.pack(fill="x", pady=(0, p(16)))
        self.button(top, "更换文件", self.open).pack(side="right")
        name = self.path.name if self.path else "示例文本.txt"
        if len(name) > 30:
            name = name[:16] + "…" + name[-10:]
        label(top, name, 12, bold=True).pack(side="left")
        label(top, "   " + self.encoding, 10, SUB).pack(side="left")

        bottom = frame(self.body)
        bottom.pack(side="bottom", fill="x", pady=(0, p(2)))
        self.button(bottom, "另存为 TXT", self.save, True).pack(side="right")
        self.button(bottom, "复制结果", self.copy).pack(side="right", padx=p(10))
        self.button(bottom, "重新随机", self.reroll).pack(side="right")
        tk.Checkbutton(bottom, text="允许使用生僻字", font=(FONT, 10), bg=BG, fg=INK,
                       activebackground=BG, cursor="hand2", variable=self.rare,
                       command=self.reroll).pack(side="left")

        info = frame(self.body)
        info.pack(side="bottom", fill="x", pady=(p(12), p(20)))
        self.hint = label(info, "", 10, SUB)
        self.hint.pack(side="left")
        self.notice = label(info, "", 10, VIOLET)
        self.notice.pack(side="right")
        self.message = "将鼠标移到汉字上查看拼音"
        if not self.result.total:
            self.message = "未发现汉字，内容保持原样"
        if len(self.source) > LIMIT:
            self.notice.configure(text=f"仅预览前 {LIMIT:,} 字符，复制和保存包含全文")
        self.hint.configure(text=self.message)
        self.panes = []
        columns = frame(self.body)
        columns.pack(fill="both", expand=True)
        columns.rowconfigure(0, weight=1)
        columns.columnconfigure((0, 1), weight=1, uniform="pane")
        titles = [("原文", f"{self.result.total:,} 个汉字"),
                  ("转换结果", f"替换 {self.result.changed:,} 字  ·  保留 {self.result.total-self.result.changed:,} 字")]
        self.samples = [s[:LIMIT].replace("\r\n", "\n").replace("\r", "\n")
                        for s in (self.source, self.result.text)]
        self.guide = reading_guide(self.samples[0])
        for i, (title, count) in enumerate(titles):
            panel = frame(columns, CARD, highlightbackground=LINE, highlightthickness=1)
            panel.grid(row=0, column=i, sticky="nsew", padx=(p(7), 0) if i else (0, p(7)))
            bar = frame(panel, PALE if i else "#fafbfe")
            bar.pack(fill="x")
            label(bar, title, 11, VIOLET if i else INK, True).pack(side="left", padx=p(16), pady=p(11))
            label(bar, count, 10, VIOLET if i else SUB).pack(side="right", padx=p(16))
            frame(panel, LINE, height=1).pack(fill="x")
            area = tk.Text(panel, font=(FONT, 13), fg=INK, bg=CARD, bd=0, highlightthickness=0,
                           width=1, height=1, wrap="char", padx=p(16), pady=p(13),
                           spacing1=p(3), spacing2=p(6), spacing3=p(3),
                           selectbackground="#d9d5ff", selectforeground=INK)
            slider = ttk.Scrollbar(panel, orient="vertical", command=lambda *a: self.scroll(*a))
            slider.pack(side="right", fill="y")
            area.configure(yscrollcommand=slider.set)
            area.pack(fill="both", expand=True)
            area.insert("1.0", self.samples[i])
            area.configure(state="disabled")
            area.tag_configure("pair", background="#e1ddff", foreground="#3829a4")
            self.panes.append(area)
            area.bind("<MouseWheel>", self.wheel)
            area.bind("<Motion>", self.hover)
            area.bind("<Button-1>", self.hover)
            area.bind("<Leave>", self.unmark)
        self.hovered = None

    def scroll(self, *args):
        self.unmark()
        for area in self.panes:
            area.yview(*args)

    def wheel(self, e):
        self.scroll("scroll", -3 if e.delta > 0 else 3, "units")
        return "break"

    def unmark(self, _event=None):
        if self.hovered is not None:
            self.hovered = None
            for area in self.panes:
                area.tag_remove("pair", "1.0", "end")
            self.hint.configure(text=self.message, fg=SUB)

    def hover(self, event):
        area = event.widget
        pos = area.index(f"@{event.x},{event.y}")
        box = area.bbox(pos)
        if not box or not box[0] <= event.x < box[0] + box[2]:
            self.unmark()
            return
        # 用 Python 的字符位置对齐两栏，避免 emoji 占两个 UTF-16 单元引起错位。
        i = len(area.get("1.0", pos))
        if i == self.hovered:
            return
        self.unmark()
        if i >= len(self.guide) or not self.guide[i]:
            return
        self.hovered = i
        original, new = (text[i] for text in self.samples)
        for pane, text in zip(self.panes, self.samples):
            line = text.count("\n", 0, i) + 1
            before = text[text.rfind("\n", 0, i)+1:i]
            column = len(before.encode("utf-16-le")) // 2
            start = f"{line}.{column}"
            pane.tag_add("pair", start, f"{start} + 1 chars")
        relation = f"{original}  →  {new}" if original != new else f"{original}（保留）"
        self.hint.configure(text=f"{relation}     {marked(self.guide[i])}", fg=VIOLET)

    def copy(self):
        if self.result is None or self.busy:
            return
        try:
            self.root.clipboard_clear()
            self.root.clipboard_append(self.result.text)
            self.notice.configure(text="已复制全文")
        except tk.TclError:
            messagebox.showerror(NAME, "剪贴板暂时无法使用，请重试。", parent=self.root)

    def save(self):
        if self.result is None or self.busy:
            return
        target = suggest_output(self.path) if self.path else Path("示例文本_同音字.txt")
        folder = str(target.parent) if self.path else str(Path.home())
        chosen = filedialog.asksaveasfilename(
            parent=self.root, title="另存为 UTF-8 文本", defaultextension=".txt",
            filetypes=[("文本文件", "*.txt")], initialdir=folder,
            initialfile=target.name, confirmoverwrite=False,
        )
        if not chosen:
            return
        try:
            write_txt(chosen, self.result.text)
        except FileExistsError:
            messagebox.showwarning(NAME, "该文件已存在。为避免覆盖，请换一个文件名。", parent=self.root)
        except (OSError, ValueError) as exc:
            messagebox.showerror("保存失败", str(exc), parent=self.root)
        else:
            self.notice.configure(text="已保存全文  ·  UTF-8")


def main():
    if sys.platform == "win32":
        ctypes.windll.user32.SetProcessDPIAware()
    root = tk.Tk()
    try:
        from tkinterdnd2 import TkinterDnD
        TkinterDnD.require(root)
    except (ImportError, RuntimeError, tk.TclError):
        drag = False
    else:
        drag = True
    App(root, drag)
    root.mainloop()


if __name__ == "__main__":
    main()
