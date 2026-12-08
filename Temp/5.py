import ollama
import requests
from bs4 import BeautifulSoup
from pathlib import Path
from termcolor import cprint
import time as tm
import sys
import shutil

messages = {}
ollama.generate(model="qwen3:8b", prompt="你好！请说中文！")      # 预热

SYSTEM = (
    "你是一个可以直接访问本机的助手，具备两种能力：\n"
    "1. fetch_url —— 拉取网页正文\n"
    "2. read_file —— 读取本机文件内容，路径是目录时列出其下的文件\n"
    "用户给出网址就调用 fetch_url，给出文件或目录路径就调用 read_file。"
    "必须先调用工具拿到真实内容再回答，绝不允许凭记忆编造。\n"
    "回答前必须先完整推理：分析问题、列出关键点、检查有没有遗漏，"
    "确认无误后再给出结论。不允许跳过推理直接回答。"
)

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "fetch_url",
            "description": "拉取指定网页的正文纯文本。用户给出链接，或需要查看某个网页的具体内容时调用。",
            "parameters": {
                "type": "object",
                "properties": {
                    "url": {"type": "string", "description": "完整网址，必须以 http:// 或 https:// 开头"}
                },
                "required": ["url"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "read_file",
            "description": "读取本机文件的内容，或列出某个目录下的文件。用户给出文件路径或目录路径时调用。",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "绝对路径，例如 C:\\Users\\name\\a.py 或 D:\\code"}
                },
                "required": ["path"],
            },
        },
    },
]

def fetch(url, limit=2000):
    try:
        r = requests.get(url, timeout=20,
            headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"})
        r.raise_for_status()
        r.encoding = r.apparent_encoding or "utf-8"
        soup = BeautifulSoup(r.text, "html.parser")
        for tag in soup(["script", "style", "nav", "header", "footer", "aside", "form"]):
            tag.decompose()
        text = "\n".join(l.strip() for l in soup.get_text("\n").splitlines() if l.strip())
        return text[:limit] if text else "（无法提取到正文）"
    except Exception as e:
        return f"（拉取失败：{e}）"

def read_file(path, limit=3000):
    try:
        p = Path(path).expanduser()
        if not p.is_absolute():
            p = Path.cwd() / p
        p = p.resolve()

        if p.is_dir():
            items = sorted(p.iterdir(), key=lambda x: (x.is_file(), x.name.lower()))[:60]
            if not items:
                return "（空目录）"
            return "\n".join(
                f"{'[目录]' if i.is_dir() else '[文件]'} {i.name}" for i in items
            )

        if not p.exists():
            return f"（路径不存在：{p}）"

        if p.stat().st_size > 1024 * 1024 * 1024:
            return "（文件超过 1 GB，拒绝读取）"

        raw = p.read_bytes()
        if b"\x00" in raw[:4096]:
            return "（二进制文件，无法当作文本读取）"

        for enc in ("utf-8", "gbk", "utf-16"):
            try:
                return raw.decode(enc)[:limit]
            except UnicodeDecodeError:
                continue
        return raw.decode("latin-1", errors="replace")[:limit]
    except Exception as e:
        return f"（读取失败：{e}）"

def w(ch):
    return 2 if ord(ch) > 127 else 1      # 中文占两列

def clear_lines(lines):
    print('\r\033[2K', end="", flush=True)
    for _ in range(lines - 1):
        print('\033[1A\r\033[2K', end="", flush=True)

while True:
    try:
        problem = sys.stdin.read().strip()
    except (EOFError, KeyboardInterrupt):
        break
    if problem.strip() == "exit":
        break

    key, n = problem, 2
    while key in messages:
        key = f"{problem} ({n})"
        n += 1

    msgs = [{"role": "system", "content": SYSTEM}]
    for k, v in messages.items():
        msgs.append({"role": "user", "content": k})
        msgs.append({"role": "assistant", "content": v})
    msgs.append({"role": "user", "content": problem})

    answer = ""
    for turn in range(3):
        content_parts = []
        tool_calls = []
        started = False
        answered = False
        cols = shutil.get_terminal_size().columns
        lines, line_w = 1, 0

        label = "思考中..." if turn == 0 else "拉取数据中..."
        for i in label:
            cprint(i, color="dark_grey", end="", flush=True)
            tm.sleep(0.1)
        print('\r', end="")

        for chunk in ollama.chat(
            model="qwen3:8b",
            messages=msgs,
            tools=TOOLS,
            stream=True,
            think=True,
            options={"num_ctx": 8192, "num_predict": -1},
        ):
            m = chunk.message

            if not started:
                print('\r\033[K', end="", flush=True)
                started = True

            t = getattr(m, "thinking", None)
            if t and not answered:
                for ch in t.replace('\n', ''):
                    cprint(ch, color="dark_grey", end="", flush=True)
                    tm.sleep(0.02)

                    line_w += w(ch)
                    if line_w > cols:
                        lines += 1
                        line_w = w(ch)

                    if ch == '。':
                        tm.sleep(0.65)
                        clear_lines(lines)
                        lines, line_w = 1, 0

            c = getattr(m, "content", None)
            if c:
                if not answered:
                    clear_lines(lines)
                    lines, line_w = 1, 0

                    for i in "思考完毕":
                        cprint(i, color="dark_grey", end="", flush=True)
                        tm.sleep(0.1)
                    print('\r', end="")
                    tm.sleep(1)
                    answered = True

                for ch in c:
                    print(ch, end="", flush=True)
                    tm.sleep(0.001)
                content_parts.append(c)

            if getattr(m, "tool_calls", None):
                tool_calls = m.tool_calls

        if not answered:
            clear_lines(lines)

        answer = "".join(content_parts)

        if tool_calls:
            msgs.append({
                "role": "assistant",
                "content": answer or "",
                "tool_calls": [
                    {"function": {"name": tc.function.name,
                                  "arguments": tc.function.arguments}}
                    for tc in tool_calls
                ],
            })
            for tc in tool_calls:
                name = tc.function.name
                args = tc.function.arguments or {}

                if name == "fetch_url":
                    url = args.get("url", "")
                    cprint(f"[拉取] {url}", color="dark_grey")
                    data = fetch(url)
                elif name == "read_file":
                    path = args.get("path", "")
                    cprint(f"[读取] {path}", color="dark_grey")
                    data = read_file(path)
                else:
                    data = f"（未知工具：{name}）"

                msgs.append({"role": "tool", "content": data, "tool_name": name})
            print()
            continue

        break

    print()
    if not answer:
        answer = "（工具调用次数超限，未能给出回答）"

    messages[key] = answer
    if len(messages) > 10:
        messages.pop(next(iter(messages)))