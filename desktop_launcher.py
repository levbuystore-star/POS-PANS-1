import os
import socket
import sys
import threading
import time
import webbrowser

import uvicorn

# Ensure bundled PyInstaller modules resolve cleanly
if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
    os.chdir(os.path.dirname(sys.executable))
    if sys._MEIPASS not in sys.path:
        sys.path.insert(0, sys._MEIPASS)

from backend.main import app  # noqa: E402


def get_lan_ip() -> str:
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return "127.0.0.1"


def open_browser_later(url: str, delay: float = 1.6) -> None:
    time.sleep(delay)
    try:
        webbrowser.open(url)
    except Exception:
        pass


if __name__ == "__main__":
    host = os.getenv("POS_HOST", "0.0.0.0")
    port = int(os.getenv("POS_PORT", "8000"))
    local_url = f"http://127.0.0.1:{port}"
    lan_ip = get_lan_ip()

    print("=" * 64)
    print("  Nexora POS — Herbal & Unani Dawakhana Edition v2.6")
    print("=" * 64)
    print(f"  Local PC URL     : {local_url}")
    print(f"  Android / LAN URL: http://{lan_ip}:{port}")
    print("  Press CTRL+C to stop the server safely.")
    print("=" * 64)

    threading.Thread(target=open_browser_later, args=(local_url,), daemon=True).start()
    uvicorn.run(app, host=host, port=port, log_level="info")
