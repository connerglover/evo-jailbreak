"""Locate the reviewed Evo USB transport without relying on a prior checkout cache."""

from __future__ import annotations

import hashlib
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import urllib.request

from audit_launcher_registry import ROOT


CONTROL = ROOT / ".build/usb-control"
CLIENT = CONTROL / "evo_usb.py"
CLIENT_COMMIT = "254f57da6f7bf4b6a9aec977d636561024f493dc"
CLIENT_SHA256 = "4ba00fb0ca7501ab535b112dfa64f7fd69da1146ebbc9a0b6598fcd63353accf"
CLIENT_URL = ("https://raw.githubusercontent.com/Evo-Programming/evo_usb_py/"
              f"{CLIENT_COMMIT}/evo_usb.py")


def ensure_client() -> Path:
    """Download only a missing client; never replace an unexpected local copy."""
    if CLIENT.exists():
        data = CLIENT.read_bytes()
    else:
        CONTROL.mkdir(parents=True, exist_ok=True)
        try:
            with urllib.request.urlopen(CLIENT_URL, timeout=30) as response:
                data = response.read()
        except Exception as exc:
            raise RuntimeError(f"could not fetch pinned Evo USB client: {exc}") from exc
        if hashlib.sha256(data).hexdigest() != CLIENT_SHA256:
            raise RuntimeError("downloaded Evo USB client differs from reviewed bytes")
        with tempfile.NamedTemporaryFile(dir=CONTROL, prefix="evo_usb-",
                                         suffix=".tmp", delete=False) as tmp:
            tmp.write(data)
            temporary = Path(tmp.name)
        try:
            os.replace(temporary, CLIENT)
        finally:
            temporary.unlink(missing_ok=True)
    if hashlib.sha256(data).hexdigest() != CLIENT_SHA256:
        raise RuntimeError("local Evo USB client differs from reviewed bytes")
    return CLIENT


def load_client():
    path = ensure_client()
    spec = importlib.util.spec_from_file_location("pinned_evo_usb", path)
    if spec is None or spec.loader is None:
        raise RuntimeError("cannot load pinned Evo USB client")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def serial_python() -> str:
    """Use an interpreter with pyserial, preserving the local venv if present."""
    candidates = [Path(sys.executable), CONTROL / "venv/Scripts/python.exe",
                  CONTROL / "venv/bin/python"]
    for candidate in candidates:
        if not candidate.is_file():
            continue
        check = subprocess.run([str(candidate), "-c", "import serial"],
                               capture_output=True, timeout=10)
        if check.returncode == 0:
            return str(candidate)
    raise RuntimeError("pyserial is required for Evo USB access; install it with "
                       "python -m pip install pyserial==3.5")


class UsbTransport:
    """Journaled command transport shared by the SDK and staged installer."""

    read_only_get_file_timeout_seconds = 30

    def __init__(self, port: str, journal_dir: Path):
        self.port = port
        self.journal_dir = journal_dir
        self.journal = journal_dir / "events.jsonl"

    def record(self, event: dict) -> None:
        with self.journal.open("a", encoding="utf-8") as file:
            file.write(json.dumps(event) + "\n")

    def call(self, *args: str) -> str:
        env = os.environ.copy()
        env["EVO_USB_SERIAL"] = self.port
        timeout = (self.read_only_get_file_timeout_seconds
                   if args and args[0] == "--get-file" else 30)
        if not isinstance(timeout, int) or not 30 <= timeout <= 120:
            raise RuntimeError("USB read-only export timeout is outside reviewed bounds")
        result = subprocess.run([serial_python(), str(ensure_client()), *args],
                                capture_output=True, text=True, env=env,
                                timeout=timeout)
        if result.returncode:
            raise RuntimeError(f"USB {args[0]} failed: {result.stderr.strip()}")
        return result.stdout
