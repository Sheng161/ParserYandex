from __future__ import annotations

import argparse
import os
import secrets
import subprocess
import sys
import webbrowser
from pathlib import Path

from dotenv import load_dotenv


ROOT = Path(__file__).resolve().parent
ENV_FILE = ROOT / ".env"


def generate_api_key() -> str:
    return f"lp_live_{secrets.token_urlsafe(32)}"


def ensure_env() -> tuple[str, bool]:
    if ENV_FILE.exists():
        for line in ENV_FILE.read_text(encoding="utf-8").splitlines():
            if line.startswith("PARSER_API_KEY="):
                return line.split("=", 1)[1].strip(), False

    key = generate_api_key()
    template = (
        f"PARSER_API_KEY={key}\n"
        "PARSER_DEMO_MODE=false\n"
        "PARSER_HEADLESS=false\n"
        "PARSER_HOST=127.0.0.1\n"
        "PARSER_PORT=8000\n"
        "PARSER_MIN_DELAY_SECONDS=2.0\n"
        "PARSER_MAX_DELAY_SECONDS=4.0\n"
    )
    ENV_FILE.write_text(template, encoding="utf-8")
    return key, True


def main() -> int:
    parser = argparse.ArgumentParser(description="LeadMap local launcher")
    parser.add_argument("command", nargs="?", choices=["run", "generate-api-key"], default="run")
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()

    if args.command == "generate-api-key":
        print(generate_api_key())
        return 0

    key, created = ensure_env()
    load_dotenv(ENV_FILE)
    if created:
        print("Создан локальный API-ключ. Сохраните его для будущего подключения CRM:")
        print(key)
        print("Ключ записан в .env и исключён из Git.")

    host = os.getenv("PARSER_HOST", "127.0.0.1")
    port = int(os.getenv("PARSER_PORT", "8000"))
    if not args.no_browser:
        webbrowser.open_new_tab(f"http://{host}:{port}")

    return subprocess.call(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "backend.app.main:app",
            "--host",
            host,
            "--port",
            str(port),
        ],
        cwd=ROOT,
    )


if __name__ == "__main__":
    raise SystemExit(main())
