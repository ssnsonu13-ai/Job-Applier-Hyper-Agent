"""Start a single-user server bound only to this computer."""
from __future__ import annotations

import argparse
import hashlib
import os
import secrets
import subprocess
import sys
import venv
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def child_environment():
    # A browser or dependency installer has no use for workspace secrets.
    return {k: v for k, v in os.environ.items()
            if k.upper() not in {"HYPER_PASSWORD", "OPENAI_API_KEY"}}


def bootstrap() -> None:
    """Install into a local environment once, then run its Python interpreter."""
    destination = ROOT / ".venv"
    python = destination / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    requirements = ROOT / "requirements.txt"
    stamp = destination / "hyper-requirements.sha256"
    digest = hashlib.sha256(requirements.read_bytes()).hexdigest()
    if not python.is_file():
        print("Creating a Python environment for Hyper Agent...", flush=True)
        venv.EnvBuilder(with_pip=True).create(destination)
        stamp.unlink(missing_ok=True)
    if not stamp.exists() or stamp.read_text() != digest:
        print("Installing dependencies. This step needs an internet connection.", flush=True)
        subprocess.run([str(python), "-m", "pip", "install",
                        "--disable-pip-version-check", "-r", str(requirements)], check=True,
                       env=child_environment())
        stamp.write_text(digest)
    command = [str(python), str(ROOT / "serve.py"),
               *(arg for arg in sys.argv[1:] if arg != "--bootstrap")]
    if os.name == "nt":
        sys.exit(subprocess.call(command))
    os.execv(command[0], command)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bootstrap", action="store_true", help="Use the managed .venv")
    parser.add_argument("--no-browser", action="store_true", help="Skip opening a browser tab")
    parser.add_argument("--port", default=8000, type=int, help="Local port (default 8000)")
    args = parser.parse_args()
    if sys.version_info < (3, 11):
        parser.error("Install Python 3.11 or newer, then try again.")
    if not 1 <= args.port <= 65535:
        parser.error("Choose a port from 1 to 65535.")
    if args.bootstrap:
        bootstrap()
    try:
        import uvicorn
        from app import app
    except ModuleNotFoundError as exc:
        parser.error(f"Missing {exc.name}. Run this script with --bootstrap to install dependencies.")

    host = "127.0.0.1"
    address = f"http://{host}:{args.port}/"
    generated = not os.getenv("HYPER_PASSWORD")
    if generated:
        os.environ["HYPER_PASSWORD"] = secrets.token_urlsafe(20)
    if not 14 <= len(os.environ["HYPER_PASSWORD"]) <= 512:
        parser.error("Use a workspace password between 14 and 512 characters.")

    class DesktopServer(uvicorn.Server):
        async def startup(self, sockets=None):
            await super().startup(sockets=sockets)
            if not self.started:
                return
            print("\nHyper Agent is ready at", address)
            if generated:
                print("Temporary workspace password:", os.environ["HYPER_PASSWORD"])
                print("Keep this password private. It changes each time you start the app.")
            else:
                print("Use the workspace password set in HYPER_PASSWORD.")
            print("Keep this window open. Press Ctrl+C here to stop.\n", flush=True)
            if not args.no_browser:
                try:
                    subprocess.Popen([sys.executable, "-m", "webbrowser", address],
                                     env=child_environment(), stdout=subprocess.DEVNULL)
                except OSError:
                    print("Open the workspace address in your browser.")

    config = uvicorn.Config(app, host=host, port=args.port, workers=1, proxy_headers=False,
                            access_log=False, server_header=False, lifespan="on")
    server = DesktopServer(config)
    server.run()
    if not server.started:
        sys.exit(1)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
    except (OSError, subprocess.CalledProcessError) as exc:
        sys.exit(f"Startup failed. See docs/INSTALL.md for help.\n{exc}")
