"""Start a built bundle, verify HTTP, and always stop it."""

import argparse
import asyncio
import os
from pathlib import Path
import subprocess
import tempfile
import time
from urllib.request import urlopen


async def _execute_streamlit_script(port: int, timeout: float = 20) -> None:
    """Open a real Streamlit session so the application script is executed."""
    import websockets
    from streamlit.proto.BackMsg_pb2 import BackMsg
    from streamlit.proto.ForwardMsg_pb2 import ForwardMsg

    uri = f"ws://127.0.0.1:{port}/_stcore/stream"
    async with websockets.connect(uri, subprotocols=["streamlit"]) as websocket:
        request = BackMsg()
        request.rerun_script.query_string = ""
        await websocket.send(request.SerializeToString())
        deadline = asyncio.get_running_loop().time() + timeout
        while asyncio.get_running_loop().time() < deadline:
            payload = await asyncio.wait_for(websocket.recv(), timeout=2)
            message = ForwardMsg.FromString(payload)
            if message.WhichOneof("type") == "delta":
                element = message.delta.new_element
                if element.WhichOneof("type") == "exception":
                    raise RuntimeError(element.exception.message)
            if message.WhichOneof("type") == "script_finished":
                return
        raise TimeoutError("Le script Streamlit ne s'est pas terminé.")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("executable", type=Path)
    parser.add_argument("--timeout", type=float, default=60)
    args = parser.parse_args()
    data_dir = Path(tempfile.mkdtemp(prefix="tournoi-smoke-"))
    environment = os.environ.copy()
    environment["TOURNOI_DATA_DIR"] = str(data_dir)
    environment["TOURNOI_TABLE_BACKEND"] = "html"
    environment["BROWSER"] = "true"
    process = subprocess.Popen([str(args.executable)], env=environment)
    try:
        deadline = time.monotonic() + args.timeout
        while time.monotonic() < deadline:
            lock = data_dir / "application.lock"
            if lock.exists():
                import json
                port = json.loads(lock.read_text(encoding="utf-8"))["port"]
                try:
                    with urlopen(f"http://127.0.0.1:{port}", timeout=1) as response:
                        if response.status == 200:
                            asyncio.run(_execute_streamlit_script(port))
                            print(f"Smoke test réussi sur le port {port}.")
                            return 0
                except OSError:
                    pass
            if process.poll() is not None:
                return 1
            time.sleep(0.25)
        return 1
    finally:
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=3)


if __name__ == "__main__":
    raise SystemExit(main())
