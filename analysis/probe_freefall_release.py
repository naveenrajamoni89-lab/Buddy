"""Validate the extracted Freefall Windows release using a local scripted brain."""
from pathlib import Path
import asyncio
import json
import subprocess
import sys
from time import perf_counter, sleep


async def scripted_brain(data_dir):
    from freefall.config import Config
    from freefall.server import Hub
    from websockets.asyncio.server import serve

    hub = Hub(Config(provider="fake:demo", decider="fake", stt="fake:search", data_dir=data_dir))

    class ObservedSocket:
        def __init__(self, socket):
            self.socket = socket
            self.counts = {"frames": 0, "binary_messages": 0, "uia_elements": 0}

        def __getattr__(self, key):
            return getattr(self.socket, key)

        async def __aiter__(self):
            async for message in self.socket:
                if isinstance(message, bytes):
                    self.counts["binary_messages"] += 1
                else:
                    event = json.loads(message)
                    if event["type"] == "media.frame.meta":
                        self.counts["frames"] += 1
                    if event["type"] == "ax.elements":
                        self.counts["uia_elements"] += len(event["data"].get("elements", []))
                yield message

    async def observe(socket):
        observer = ObservedSocket(socket)
        try:
            await hub.websocket(observer)
        finally:
            print(json.dumps(observer.counts), flush=True)

    async with serve(observe, "127.0.0.1", 0, max_size=8 << 20, origins=[None]) as server:
        print(f"PORT {server.sockets[0].getsockname()[1]}", flush=True)
        await asyncio.to_thread(sys.stdin.read)


def main():
    import psutil

    install = Path(sys.argv[1]).resolve()
    data_dir = Path(sys.argv[2]).resolve()
    with subprocess.Popen(
        [str(install / "brain/python/python.exe"), "-I", "-B", str(Path(__file__).resolve()),
         "--brain", str(data_dir)],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True,
        creationflags=subprocess.CREATE_NO_WINDOW,
    ) as brain:
        try:
            line = brain.stdout.readline().strip()
            assert line.startswith("PORT "), line
            port = int(line.split()[1])
            binary = install / "bin/freefall-windows.exe"
            for target in ([], ["--private", "notepad"]):
                start = perf_counter()
                client = subprocess.Popen(
                    [str(binary), "--brain", f"ws://127.0.0.1:{port}/v1/session",
                     "--text", "describe this screen", "--mode", "dry-run", "--seconds", "4", *target],
                    stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                    encoding="utf-8", errors="replace", creationflags=subprocess.CREATE_NO_WINDOW,
                )
                try:
                    process = psutil.Process(client.pid)
                    elapsed, peak, cpu = 0, 0, 0
                    while client.poll() is None and elapsed < 8:
                        try:
                            peak = max(peak, process.memory_info().peak_wset)
                            cpu = sum(process.cpu_times()[:2])
                        except psutil.NoSuchProcess:
                            break
                        sleep(0.2)
                        elapsed = perf_counter() - start
                    output, errors = client.communicate(timeout=3)
                    print(f"Native client {target or 'full screen'} exit={client.returncode}, "
                          f"{(perf_counter()-start)*1000:.1f} ms, CPU {cpu:.3f} s, peak {peak} bytes")
                    assert "dry run" in output, output[-200:]
                    assert client.returncode == 0, errors
                finally:
                    if client.poll() is None:
                        client.kill()
                        client.wait()
        finally:
            if brain.poll() is None:
                brain.stdin.close()
                try:
                    brain.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    brain.kill()
                    brain.wait()
        observations = [json.loads(line) for line in brain.stdout if line.startswith("{")]
        assert len(observations) == 2, observations
        assert all(item["frames"] and item["binary_messages"] for item in observations), observations
        assert observations[1]["uia_elements"] > 0, observations
        print("Native client observations:", observations)


if __name__ == "__main__":
    if sys.argv[1] == "--brain":
        asyncio.run(scripted_brain(sys.argv[2]))
    else:
        main()

