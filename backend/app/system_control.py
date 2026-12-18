"""Safe, local-only application launcher for VEGA.

Only an explicit allowlist of applications and folders can be opened. No
arbitrary commands, executable paths or user-supplied paths are accepted.
The HTTP layer additionally restricts this module to loopback requests.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

from .config import settings

APP_LABELS: dict[str, str] = {
    "chrome": "Google Chrome",
    "edge": "Microsoft Edge",
    "vscode": "Visual Studio Code",
    "notepad": "Notepad",
    "calculator": "Calculator",
    "explorer": "File Explorer",
    "documents": "Documents folder",
    "downloads": "Downloads folder",
    "desktop": "Desktop folder",
}

ALIASES: dict[str, str] = {
    "chrome": "chrome",
    "google chrome": "chrome",
    "browser": "chrome",
    "குரோம்": "chrome",
    "edge": "edge",
    "microsoft edge": "edge",
    "ms edge": "edge",
    "msedge": "edge",
    "vs code": "vscode",
    "vscode": "vscode",
    "visual studio code": "vscode",
    "code": "vscode",
    "code editor": "vscode",
    "notepad": "notepad",
    "note pad": "notepad",
    "நோட்பேட்": "notepad",
    "calculator": "calculator",
    "calc": "calculator",
    "கால்குலேட்டர்": "calculator",
    "explorer": "explorer",
    "file explorer": "explorer",
    "files": "explorer",
    "file manager": "explorer",
    "documents": "documents",
    "document": "documents",
    "documents folder": "documents",
    "my documents": "documents",
    "downloads": "downloads",
    "download": "downloads",
    "downloads folder": "downloads",
    "desktop": "desktop",
    "desktop folder": "desktop",
}


class SystemControlError(RuntimeError):
    """Raised when an app cannot be opened safely."""


def available_targets() -> list[dict[str, str]]:
    return [{"id": key, "label": label} for key, label in APP_LABELS.items()]


def normalize_target(raw: str) -> str | None:
    key = " ".join(raw.strip().lower().replace("_", " ").replace("-", " ").split())
    return ALIASES.get(key)


def _known_folder(name: str) -> Path:
    home = Path.home()
    candidates = [home / name, home / "OneDrive" / name]
    for candidate in candidates:
        if candidate.exists():
            return candidate
    return candidates[0]


def _windows_exe_candidates(target: str) -> list[Path]:
    local = os.environ.get("LOCALAPPDATA", "")
    program_files = os.environ.get("ProgramFiles", r"C:\Program Files")
    program_files_x86 = os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")

    candidates: dict[str, list[Path]] = {
        "chrome": [
            Path(program_files) / "Google/Chrome/Application/chrome.exe",
            Path(program_files_x86) / "Google/Chrome/Application/chrome.exe",
            Path(local) / "Google/Chrome/Application/chrome.exe",
        ],
        "edge": [
            Path(program_files_x86) / "Microsoft/Edge/Application/msedge.exe",
            Path(program_files) / "Microsoft/Edge/Application/msedge.exe",
            Path(local) / "Microsoft/Edge/Application/msedge.exe",
        ],
        "vscode": [
            Path(local) / "Programs/Microsoft VS Code/Code.exe",
            Path(program_files) / "Microsoft VS Code/Code.exe",
            Path(program_files_x86) / "Microsoft VS Code/Code.exe",
        ],
    }
    return [path for path in candidates.get(target, []) if path.exists()]


def _spawn(command: list[str]) -> None:
    kwargs: dict[str, Any] = {"close_fds": True}
    if sys.platform == "win32":
        kwargs["creationflags"] = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
    subprocess.Popen(command, **kwargs)


def _launch_windows(target: str) -> None:
    if target in {"documents", "downloads", "desktop"}:
        os.startfile(str(_known_folder(target.capitalize())))  # type: ignore[attr-defined]
        return

    if target == "notepad":
        _spawn(["notepad.exe"])
        return
    if target == "calculator":
        _spawn(["calc.exe"])
        return
    if target == "explorer":
        _spawn(["explorer.exe"])
        return

    for executable in _windows_exe_candidates(target):
        _spawn([str(executable)])
        return

    fallback = {"chrome": "chrome", "edge": "msedge", "vscode": "code"}.get(target)
    if fallback and (shutil.which(fallback) or fallback in {"chrome", "msedge"}):
        _spawn(["cmd", "/c", "start", "", fallback])
        return

    raise SystemControlError(f"Could not find {APP_LABELS[target]} on this machine.")


def _launch_posix(target: str) -> None:
    if target in {"documents", "downloads", "desktop"}:
        opener = "open" if sys.platform == "darwin" else "xdg-open"
        _spawn([opener, str(_known_folder(target.capitalize()))])
        return

    commands = {
        "chrome": ["google-chrome"],
        "edge": ["microsoft-edge"],
        "vscode": ["code"],
        "notepad": ["gedit"],
        "calculator": ["gnome-calculator"],
        "explorer": ["xdg-open", str(Path.home())],
    }
    command = commands.get(target)
    if command and shutil.which(command[0]):
        _spawn(command)
        return
    raise SystemControlError(f"Could not find {APP_LABELS[target]} on this machine.")


def launch(raw: str) -> dict[str, Any]:
    """Open an allowlisted app or folder and return its canonical identity."""
    if not settings.computer_control_enabled:
        raise SystemControlError(
            "Computer control is disabled. Set VEGA_COMPUTER_CONTROL=1 in backend/.env to enable it."
        )

    target = normalize_target(raw)
    if not target:
        supported = ", ".join(label for label in APP_LABELS.values())
        raise SystemControlError(f"Unsupported app. I can open: {supported}.")

    try:
        if sys.platform == "win32":
            _launch_windows(target)
        else:
            _launch_posix(target)
    except OSError as exc:
        raise SystemControlError(f"Could not open {APP_LABELS[target]}: {exc}") from exc

    return {"target": target, "label": APP_LABELS[target]}
