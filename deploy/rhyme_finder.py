"""Local adapter for Chinese Rhyme Finder and its static web interface."""
import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.error import URLError
from urllib.parse import urlsplit
from urllib.request import build_opener, ProxyHandler

WORKFLOW = Path(__file__).resolve().parents[1]
COMPONENT = WORKFLOW / "local_data/lyric-tools/rhyme"
BASE = "/chinese-rhyme-finder"
DEFAULT_PORT = 8774


class SiteHandler(SimpleHTTPRequestHandler):
    def do_GET(self):
        route = urlsplit(self.path).path.rstrip("/")
        if not route:
            self.send_response(302)
            self.send_header("Location", BASE + "/")
            self.end_headers()
            return
        if route in {BASE, *(f"{BASE}/{page}" for page in ("write", "search", "analyze", "discover"))}:
            self.path = BASE + "/index.html"
        super().do_GET()


def serve(port):
    handler = partial(SiteHandler, directory=str(COMPONENT / "site"))
    with ThreadingHTTPServer(("127.0.0.1", port), handler) as server:
        server.serve_forever()


def ensure_web(port):
    url = f"http://127.0.0.1:{port}{BASE}/"
    marker = "workflow-version.json"
    version = json.loads((COMPONENT / "site" / BASE.lstrip("/") / marker).read_text())
    opener = build_opener(ProxyHandler({}))

    def ready():
        try:
            with opener.open(url + marker, timeout=0.5) as response:
                return json.load(response) == version
        except (OSError, ValueError, URLError):
            return False

    if not ready():
        with (COMPONENT / "web.log").open("ab") as log:
            child = subprocess.Popen(
                [sys.executable, __file__, "_serve", "--port", str(port)],
                stdin=subprocess.DEVNULL, stdout=log, stderr=log, start_new_session=True,
            )
        for _ in range(40):
            if ready():
                break
            if child.poll() is not None:
                break
            time.sleep(0.1)
        if not ready():
            raise SystemExit(f"本机端口 {port} 未能启动押韵集；可用 web --port 选择其他端口。")
    print(url + "search")


def positive(number):
    value = int(number)
    if value < 1:
        raise argparse.ArgumentTypeError("应为正整数")
    return value


def main():
    parser = argparse.ArgumentParser(description="押韵集 · 十三辙查词、审韵和本机网页")
    commands = parser.add_subparsers(dest="command", required=True)
    search = commands.add_parser("search", help="按十三辙查询语料中真实存在的候选")
    search.add_argument("text")
    search.add_argument("--limit", type=positive, default=10)
    search.add_argument("--max-length", type=positive, default=4, help="候选最大音节数，默认为 4")
    search.add_argument("--source", help="可选语料来源，如 口语、歌词、词典")
    analyze = commands.add_parser("analyze", help="逐行显示韵脚和辙口，省略文本则从标准输入读取")
    analyze.add_argument("text", nargs="?")
    for name in ("web", "_serve"):
        web = commands.add_parser(name, help="启动本机押韵集" if name == "web" else argparse.SUPPRESS)
        web.add_argument("--port", type=positive, default=DEFAULT_PORT)
    args = parser.parse_args()
    if args.command == "web":
        return ensure_web(args.port)
    if args.command == "_serve":
        return serve(args.port)

    node = shutil.which("node")
    if not node:
        for candidate in (
            "/Applications/Codex.app/Contents/Resources/node",
            "/Applications/ChatGPT.app/Contents/Resources/node",
            "/opt/homebrew/bin/node",
            "/usr/local/bin/node",
        ):
            if Path(candidate).is_file():
                node = candidate
                break
    if not node:
        raise SystemExit("押韵查询需要带有 node:sqlite 的 Node 22.13 或更新版本。")
    if args.command == "search":
        arguments = ["search", args.text, str(args.limit), str(args.max_length), args.source or ""]
    else:
        arguments = ["analyze", args.text if args.text is not None else sys.stdin.read()]
    os.execv(node, [node, str(COMPONENT / "query.mjs"), *arguments])


if __name__ == "__main__":
    main()
