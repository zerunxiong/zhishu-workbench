# -*- coding: utf-8 -*-
"""知枢工作台 CLI 与后台服务入口（自动适配隔离模式的嵌入式 Python）。"""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

if sys.platform == "win32":
    # 无窗口后台模式（pythonw 或无控制台句柄）下安全重定向标准输出到日志文件，防止 print 抛句柄异常
    log_dir = ROOT / "data"
    log_dir.mkdir(parents=True, exist_ok=True)
    if sys.stdout is None:
        sys.stdout = open(log_dir / "server.log", "a", encoding="utf-8", buffering=1)
    if sys.stderr is None:
        sys.stderr = open(log_dir / "server.log", "a", encoding="utf-8", buffering=1)
    for stream in (sys.stdout, sys.stderr):
        try:
            if stream and hasattr(stream, "reconfigure"):
                stream.reconfigure(encoding="utf-8")
        except Exception:
            pass


def main():
    ap = argparse.ArgumentParser(description="知枢工作台 Knowledge Studio")
    sub = ap.add_subparsers(dest="cmd")

    p_serve = sub.add_parser("serve", help="启动后台核心服务")
    p_serve.add_argument("--port", type=int, default=None)
    p_serve.add_argument("--open", action="store_true", help="启动后打开独立桌面窗口")

    p_in = sub.add_parser("ingest", help="收录并脱水链接或本地文件")
    p_in.add_argument("sources", nargs="+")
    p_in.add_argument("--force", action="store_true")

    sub.add_parser("status", help="输出知识库统计 JSON")
    sub.add_parser("sync", help="同步全部已开启收藏夹渠道")
    sub.add_parser("test", help="运行自动化回归测试套件")

    args = ap.parse_args()
    cmd = args.cmd or "serve"

    if cmd == "serve":
        from khub.server import run_server
        run_server(port=getattr(args, "port", None), open_window=getattr(args, "open", False))
    elif cmd == "ingest":
        from khub import pipeline
        res = pipeline.ingest_batch(args.sources, force=args.force, source="cli")
        print(json.dumps(res, ensure_ascii=False, indent=2))
    elif cmd == "status":
        from khub.store import Store
        print(json.dumps(Store().dashboard_stats(), ensure_ascii=False, indent=2))
    elif cmd == "sync":
        from khub import channels
        print(json.dumps(channels.sync_all_enabled(interactive=False), ensure_ascii=False, indent=2))
    elif cmd == "test":
        from khub.tests.run_all import run_all_tests
        sys.exit(0 if run_all_tests() else 1)


if __name__ == "__main__":
    main()
