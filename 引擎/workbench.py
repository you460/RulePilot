"""Launch the compiled workspace and its API at one loopback origin."""
import argparse
import errno
import os
from pathlib import Path
import socket
import sys
import threading
import webbrowser

ROOT = Path(__file__).resolve().parent
HOST = "127.0.0.1"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--no-browser", action="store_true", help="仅显示地址")
    parser.add_argument('--port', type=int, default=5173, help='首选本机端口；迁移旧浏览器设置时可指定原端口')
    args = parser.parse_args()
    if not 1 <= args.port <= 65535:
        parser.error('端口应在 1 到 65535 之间')
    dist = ROOT / "frontend/dist"
    if not (dist / "index.html").is_file():
        raise RuntimeError("缺少 frontend/dist/index.html，请重新解压完整交付包。")
    sys.path.insert(0, str(ROOT / "backend"))
    os.chdir(ROOT / "backend")
    import uvicorn
    from fastapi.staticfiles import StaticFiles
    from app.main import app

    with socket.socket() as listener:
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            listener.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        try:
            listener.bind((HOST, args.port))
        except OSError as exc:
            if exc.errno not in {errno.EADDRINUSE, errno.EACCES, 10048, 10013}:
                raise
            listener.bind((HOST, 0))
            print(f"{args.port}  不可用，已改用空闲端口。请使用启动完成后显示的地址。", flush=True)
        url = f"http://{HOST}:{listener.getsockname()[1]}"
        app.state.workspace_origin = url
        app.mount("/", StaticFiles(directory=dist, html=True), name="workspace")

        class WorkspaceServer(uvicorn.Server):
            async def startup(self, sockets=None):
                await super().startup(sockets=sockets)
                if self.started:
                    print(f"RulePilot 工作台已就绪。VS Code 终端可按住 Ctrl 单击下方地址。\n{url}\n网页和 API 共用此地址。按 Ctrl+C 关闭本次工作台。", flush=True)
                    if not args.no_browser:
                        threading.Thread(target=open_browser, args=(url,), daemon=True).start()

        server = WorkspaceServer(uvicorn.Config(app))
        server.run(sockets=[listener])
        if not server.started:
            raise RuntimeError("后端初始化失败，请查看上方错误并确认运行目录可写。")


def open_browser(url):
    try:
        if webbrowser.open(url):
            return
    except (OSError, webbrowser.Error):
        pass
    print(f"请手动在浏览器打开 {url}", flush=True)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("本次工作台已关闭。", flush=True)
    except ImportError as exc:
        sys.exit(f"缺少运行依赖（{exc}），请使用已安装 backend/requirements.lock.txt 的 Python。")
    except (RuntimeError, OSError) as exc:
        sys.exit(f"启动失败：{exc} 请检查交付目录完整性和本机回环监听权限后重试。")
