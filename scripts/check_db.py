"""Preflight dev:backend: gagal dengan pesan jelas bila database tidak terjangkau."""

import os
import socket
import sys
import time
import urllib.parse


def main() -> int:
    u = urllib.parse.urlparse(os.environ.get("DATABASE_URL", ""))
    host, port = u.hostname or "127.0.0.1", u.port or 5432
    for _ in range(5):
        try:
            socket.create_connection((host, port), timeout=1).close()
            return 0
        except OSError:
            time.sleep(0.5)
    print(
        f"Database belum nyala: tidak bisa terhubung ke {host}:{port}. "
        "Jalankan: npm run db:up",
        file=sys.stderr,
    )
    return 1


if __name__ == "__main__":
    sys.exit(main())
