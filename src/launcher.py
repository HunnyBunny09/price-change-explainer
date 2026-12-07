"""Start the system: pick a free port on 127.0.0.1, start the server, open the browser.
Closing this window stops the system. This is what the installer's shortcut runs."""
from __future__ import annotations

import socket
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))


def free_port(preferred: int = 8765) -> int:
    for port in [preferred] + list(range(preferred + 1, preferred + 50)):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind(("127.0.0.1", port))
                return port
            except OSError:
                continue
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def main():
    from app import run
    port = free_port()
    print("Price change explainer is running at http://127.0.0.1:%d/" % port)
    print("Your browser will open. Close this window to stop the system.")
    run(port=port, open_browser=True)


if __name__ == "__main__":
    main()
