"""Run a short read-only loopback check without cameras or model startup."""

import statistics
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from urllib.request import urlopen

import uvicorn

from src.main import app


def main():
    config = uvicorn.Config(
        app, host="127.0.0.1", port=0, lifespan="off", log_level="error"
    )
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    try:
        for _ in range(100):
            if server.started:
                break
            time.sleep(0.1)
        if not server.started:
            raise RuntimeError("API did not start")
        port = server.servers[0].sockets[0].getsockname()[1]

        def check(i):
            path = "health" if i % 2 else "system/overview"
            start = time.perf_counter()
            with urlopen(
                f"http://127.0.0.1:{port}/api/v1/{path}", timeout=8
            ) as response:
                if response.status != 200 or not response.read():
                    raise ValueError("Empty API response")
            return 1000 * (time.perf_counter() - start)

        with ThreadPoolExecutor(5) as pool:
            samples = sorted(pool.map(check, range(100)))
        print(
            f"{len(samples)} requests, median {statistics.median(samples):.1f} ms, p95 {samples[94]:.1f} ms"
        )
    finally:
        server.should_exit = True
        thread.join(10)


if __name__ == "__main__":
    main()
