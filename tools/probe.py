"""
Measures the application window, and checks that no process is left behind after it closes.

    python tools/probe.py                    runs the window from source
    python tools/probe.py -- path/to/app     runs the window of a built package

Needs psutil. The results are printed as JSON, for the first start and for another one.
"""
from __future__ import annotations

import io
import sys
import json
import asyncio
from time import time
from pathlib import Path
from contextlib import suppress

import psutil
from PIL import Image
from aiohttp import web

ROOT = Path(__file__).resolve().parent.parent
TIMEOUT = 120
CLOSE_TIMEOUT = 15


def make_image(index: int) -> bytes:
    buffer = io.BytesIO()
    color = (index * 7 % 256, index * 13 % 256, index * 29 % 256)
    Image.new("RGB", (96, 96), color).save(buffer, "PNG")
    return buffer.getvalue()


async def start_server(result: asyncio.Future[dict]) -> tuple[web.AppRunner, int]:
    async def image(request: web.Request) -> web.Response:
        data = make_image(int(request.match_info["index"]))
        return web.Response(body=data, content_type="image/png")

    async def receive(request: web.Request) -> web.Response:
        if not result.done():
            result.set_result(json.loads(await request.text()))
        return web.Response()

    async def file(request: web.Request) -> web.FileResponse:
        name = "measure.js" if request.path == "/measure.js" else "probe_page.html"
        return web.FileResponse(ROOT / "tools" / name)

    app = web.Application()
    app.router.add_get("/", file)
    app.router.add_get("/measure.js", file)
    app.router.add_get("/image/{index}", image)
    app.router.add_post("/result", receive)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0)
    await site.start()
    return runner, runner.addresses[0][1]


def process_tree(pid: int) -> list[psutil.Process]:
    try:
        process = psutil.Process(pid)
        return [process, *process.children(recursive=True)]
    except psutil.NoSuchProcess:
        return []


def memory_mb(processes: list[psutil.Process]) -> int:
    total = 0
    for process in processes:
        try:
            # NOTE: RSS would count the memory shared between the processes several times.
            # Only Linux has PSS, which splits it up, while USS leaves it out.
            info = process.memory_full_info()
            total += getattr(info, "pss", info.uss)
        except psutil.Error:
            pass
    return round(total / 1024 / 1024)


async def main(command: list[str]) -> int:
    result: asyncio.Future[dict] = asyncio.get_running_loop().create_future()
    runner, port = await start_server(result)
    started = time()
    process = await asyncio.create_subprocess_exec(
        *command, "--ui-window", stdin=asyncio.subprocess.PIPE
    )
    assert process.stdin is not None
    config = {"url": f"http://127.0.0.1:{port}/", "title": "Probe", "width": 1100, "height": 760}
    config["background"] = "#0e0e13"
    process.stdin.write(json.dumps(config).encode() + b"\n")
    await process.stdin.drain()
    exited = asyncio.create_task(process.wait())
    await asyncio.wait({result, exited}, timeout=TIMEOUT, return_when=asyncio.FIRST_COMPLETED)
    if not result.done():
        print(json.dumps({"error": "no result", "exit_code": process.returncode}))
        if process.returncode is None:
            process.kill()
        await runner.cleanup()
        return 1
    data = result.result()
    processes = process_tree(process.pid)
    report = {
        "platform": sys.platform,
        "start_ms": round(data["firstContent"] - started * 1000),
        "scroll_median_ms": round(data["scrollMedian"], 1),
        "scroll_p95_ms": round(data["scrollP95"], 1),
        "longest_block_ms": round(data["longestBlock"], 1),
        "scrolled_px": round(data["scrolled"]),
        "memory_mb": memory_mb(processes),
        "user_agent": data["userAgent"],
    }
    # closing stdin has to end the window, just like the end of the main process does
    process.stdin.close()
    with suppress(asyncio.TimeoutError):
        await asyncio.wait_for(process.wait(), CLOSE_TIMEOUT)
    _, alive = await asyncio.to_thread(psutil.wait_procs, processes, CLOSE_TIMEOUT)
    report["left_behind"] = [p.name() for p in alive if p.is_running()]
    for p in alive:
        p.kill()
    await process.wait()
    report["exit_code"] = process.returncode
    await runner.cleanup()
    print(json.dumps(report, indent=4))
    return int(bool(report["left_behind"]) or process.returncode != 0)


if __name__ == "__main__":
    args = sys.argv[1:]
    if args[:1] == ["--"]:
        args = args[1:]
    command = args or [sys.executable, str(ROOT / "main.py")]
    # the first start has to read everything from the disk, and is a lot slower on a new system
    sys.exit(asyncio.run(main(command)) or asyncio.run(main(command)))
