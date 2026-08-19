from __future__ import annotations

import os
from pathlib import Path
import subprocess
from threading import Lock
import time


class BrowserLauncher:
    def __init__(self, profile_dir: Path):
        self.profile_dir = profile_dir
        self._process: subprocess.Popen[bytes] | None = None
        self._lock = Lock()

    def open(self) -> tuple[str, str]:
        if os.getenv("VERCEL"):
            return "unavailable", "На Vercel нужен запущенный локальный агент"

        with self._lock:
            if self._process and self._process.poll() is None:
                return "already_open", "Chromium парсера уже открыт"

            executable = self._find_executable()
            self.profile_dir.mkdir(parents=True, exist_ok=True)
            command = [
                str(executable),
                f"--user-data-dir={self.profile_dir}",
                "--no-first-run",
                "--no-default-browser-check",
                "https://yandex.ru/maps/",
            ]
            process_options: dict[str, object] = {
                "stdin": subprocess.DEVNULL,
                "stdout": subprocess.DEVNULL,
                "stderr": subprocess.DEVNULL,
                "close_fds": True,
            }
            if os.name == "nt":
                process_options["creationflags"] = (
                    getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
                    | getattr(subprocess, "DETACHED_PROCESS", 0)
                )
            else:
                process_options["start_new_session"] = True

            self._process = subprocess.Popen(command, **process_options)  # type: ignore[arg-type]
            return "opened", "Chromium открыт с постоянным профилем парсера"

    def close(self) -> bool:
        """Close only the Chromium process started by this launcher."""
        with self._lock:
            process = self._process
            if not process or process.poll() is not None:
                self._process = None
                return False

            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=3)
            self._process = None

        lockfile = self.profile_dir / "lockfile"
        for _ in range(30):
            if not lockfile.exists():
                break
            time.sleep(0.1)
        return True

    @staticmethod
    def _find_executable() -> Path:
        try:
            from playwright.sync_api import sync_playwright
        except ImportError as exc:
            raise RuntimeError("Playwright не установлен") from exc

        with sync_playwright() as playwright:
            executable = Path(playwright.chromium.executable_path)
        if not executable.exists():
            raise RuntimeError(
                "Chromium не установлен. Выполните: python -m playwright install chromium"
            )
        return executable
