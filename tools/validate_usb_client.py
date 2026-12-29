"""Check pinned USB client bootstrap without using a serial port."""

from __future__ import annotations

import io
from pathlib import Path
import tempfile
from unittest.mock import patch

import usb_client


def main() -> None:
    source = usb_client.ensure_client().read_bytes()
    with tempfile.TemporaryDirectory(prefix="evo-usb-bootstrap-") as directory:
        control = Path(directory)
        client = control / "evo_usb.py"
        with patch.object(usb_client, "CONTROL", control), \
                patch.object(usb_client, "CLIENT", client), \
                patch("urllib.request.urlopen", return_value=io.BytesIO(source)):
            assert usb_client.ensure_client() == client
            assert client.read_bytes() == source
            assert not list(control.glob("*.tmp"))
            assert usb_client.load_client().evo_file_type is not None
        client.unlink()
        with patch.object(usb_client, "CONTROL", control), \
                patch.object(usb_client, "CLIENT", client), \
                patch("urllib.request.urlopen", return_value=io.BytesIO(b"bad download")):
            try:
                usb_client.ensure_client()
            except RuntimeError as exc:
                assert "downloaded Evo USB client differs" in str(exc)
            else:
                raise AssertionError("altered download was accepted")
            assert not client.exists()
        client.write_bytes(b"unexpected bytes")
        with patch.object(usb_client, "CONTROL", control), \
                patch.object(usb_client, "CLIENT", client):
            try:
                usb_client.ensure_client()
            except RuntimeError as exc:
                assert "differs from reviewed bytes" in str(exc)
            else:
                raise AssertionError("altered cached USB client was accepted")
            assert client.read_bytes() == b"unexpected bytes"
    print("pinned USB client bootstrap: missing, cached, and corrupt controls passed")


if __name__ == "__main__":
    main()
