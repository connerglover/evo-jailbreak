"""Build, package, transfer, update, and inspect EVOP/1 projects."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

from audit_launcher_registry import ROOT
from build_evo_program import build as build_program, parse_transfer_source, unpack
from package_resident_bundle_transfer import archived_wrapper, load_client
from usb_client import CONTROL, UsbTransport as Usb


TEMPLATE = '''#include "evo_program.h"

int32_t evo_entry(const evo_program_api_v1 *api, const uint8_t *event, void *out) {
    (void)out;
    if (!api || api->magic != EVO_PROGRAM_API_MAGIC ||
            api->size < sizeof(evo_program_api_v1))
        return EVO_PROGRAM_BAD_ARGUMENT;
    if (event && event[0]) {
        evo_fill_rect(api, 0, 0, api->width, api->height, 0x0014u);
        evo_fill_rect(api, 80, 80, 160, 80, 0x07ffu);
    }
    if (evo_key_token(event) == 0xe0c8u)
        return EVO_PROGRAM_EXIT;
    return EVO_PROGRAM_CONTINUE;
}
'''


def name_from_project(project: Path) -> str:
    settings = json.loads((project / "evo_project.json").read_text(encoding="utf-8"))
    name = settings.get("name")
    if (not isinstance(name, str) or not 1 <= len(name) <= 8 or
            any(letter not in "ABCDEFGHIJKLMNOPQRSTUVWXYZ" for letter in name)):
        raise ValueError("project name must be 1..8 uppercase ASCII letters")
    if settings.get("abi") != 1:
        raise ValueError("only EVOP ABI 1 is supported")
    return name


def init(project: Path, name: str) -> None:
    if (not 1 <= len(name) <= 8 or
            any(letter not in "ABCDEFGHIJKLMNOPQRSTUVWXYZ" for letter in name)):
        raise ValueError("name must be 1..8 uppercase ASCII letters")
    if project.exists() and any(project.iterdir()):
        raise ValueError(f"project directory is not empty: {project}")
    (project / "src").mkdir(parents=True, exist_ok=True)
    (project / "src/main.c").write_text(TEMPLATE, encoding="utf-8")
    (project / "evo_project.json").write_text(
        json.dumps({"name": name, "abi": 1, "source": "src/main.c"}, indent=2) + "\n",
        encoding="utf-8")


def build(project: Path, *, linked: bool = False) -> dict:
    name = name_from_project(project)
    settings = json.loads((project / "evo_project.json").read_text(encoding="utf-8"))
    if "sources" in settings:
        if "source" in settings:
            raise ValueError("use source or sources, not both")
        configured = settings["sources"]
    else:
        configured = [settings.get("source")]
    if (not isinstance(configured, list) or not 1 <= len(configured) <= 32 or
            any(not isinstance(item, str) or not item or Path(item).is_absolute()
                for item in configured)):
        raise ValueError("project sources must be 1..32 relative file paths")
    sources = [(project / item).resolve() for item in configured]
    if len(set(sources)) != len(sources):
        raise ValueError("project sources must be distinct")
    if any(not item.is_file() or not item.is_relative_to(project.resolve())
           for item in sources):
        raise ValueError("project sources must exist within the project directory")
    libraries = settings.get("libraries", [])
    available_libraries = {"archive_write": (ROOT / "sdk/evo_archive_write.c",
                                            ROOT / "sdk/evo_archive_replace.c"),
                           "archive_save": (ROOT / "sdk/evo_archive_write.c",
                                            ROOT / "sdk/evo_archive_replace.c",
                                            ROOT / "sdk/evo_save.c"),
                           "archive_blob_save": (ROOT / "sdk/evo_archive_write.c",
                                                 ROOT / "sdk/evo_archive_replace.c",
                                                 ROOT / "sdk/evo_save.c",
                                                 ROOT / "sdk/evo_save_blob.c")}
    if (not isinstance(libraries, list) or
            any(not isinstance(item, str) or item not in available_libraries
                for item in libraries) or len(set(libraries)) != len(libraries)):
        raise ValueError("unknown or duplicate EVOP library")
    library_sources = list(dict.fromkeys(path for item in libraries
                                         for path in available_libraries[item]))
    if len(sources) + len(library_sources) > 32:
        raise ValueError("linked EVOP needs at most 32 source and library files")
    if (len(sources) > 1 or libraries) and not linked:
        raise ValueError("multi-file EVOP projects require --linked")
    sources.extend(library_sources)
    output = project / "build"
    info = build_program(sources if len(sources) > 1 else sources[0],
                         output / f"{name}.evop", output / f"{name}.py",
                         linked=linked)
    info["calculator_variable_name"] = name
    info["source_files"] = configured
    info["libraries"] = libraries
    return info


def menu(output: Path) -> dict:
    output.mkdir(parents=True, exist_ok=True)
    built = build_program(ROOT / "sdk/examples/program_menu.c",
                          output / "EVOMENU.evop", output / "EVOMENU.py",
                          linked=True)
    return {**built, **package_carrier("EVOMENU", output)}


def package(project: Path) -> dict:
    name = name_from_project(project)
    return package_carrier(name, project / "build")


def package_carrier(name: str, built: Path) -> dict:
    carrier = built / f"{name}.py"
    container = built / f"{name}.evop"
    if not carrier.is_file() or not container.is_file():
        raise ValueError("build the project before packaging")
    source = carrier.read_text(encoding="ascii")
    if parse_transfer_source(source) != container.read_bytes():
        raise ValueError("carrier differs from the built EVOP container")
    client = load_client()
    wrapper = archived_wrapper(client, name, source.encode("ascii"))
    parsed = client.cbor_loads(wrapper[:-2])
    if (client.evo_file_type(wrapper) != 15 or
            parsed["metaData"].get("type") != 15 or
            parsed["metaData"].get("flags") != 1 or
            parsed["data"] != client.build_appvar(name, source) or
            client.evo_checksum(wrapper[:-2]) != int.from_bytes(wrapper[-2:], "big")):
        raise ValueError("archived EVOP transfer wrapper failed verification")
    destination = built / f"{name}.8py2"
    destination.write_bytes(wrapper)
    return {"file": str(destination), "calculator_variable_name": name,
            "target": "Archive", "type": 15,
            "sha256": hashlib.sha256(wrapper).hexdigest(),
            "hardware_transfer": "not performed"}


def validated_carrier_data(client: object, name: str, raw: bytes,
                           *, outgoing: bool = False) -> bytes:
    """Check a USB wrapper and the EVOP Python variable it contains."""
    if len(raw) < 3 or client.evo_checksum(raw[:-2]) != int.from_bytes(raw[-2:], "big"):
        raise RuntimeError("EVOP wrapper has a bad checksum")
    parsed = client.cbor_loads(raw[:-2])
    if not isinstance(parsed, dict):
        raise RuntimeError("EVOP wrapper is not a map")
    metadata, data = parsed.get("metaData"), parsed.get("data")
    if (not isinstance(metadata, dict) or metadata.get("type") != 15 or
            metadata.get("name") != client.token_encode_name(name) or
            (outgoing and metadata.get("flags") != 1) or
            not isinstance(data, bytes) or len(data) < 18 + len(name) or
            data[8] != len(name)):
        raise RuntimeError("variable is not an archived EVOP Python carrier")
    start = 17 + len(name)
    source_length = int.from_bytes(data[13 + len(name):15 + len(name)], "little")
    if start + source_length + 1 != len(data) or data[-1] != 0:
        raise RuntimeError("EVOP Python variable length differs")
    try:
        source = data[start:start + source_length].decode("ascii")
        parse_transfer_source(source)
    except (UnicodeError, ValueError) as exc:
        raise RuntimeError("variable is not a valid EVOP carrier") from exc
    if client.build_appvar(name, source) != data:
        raise RuntimeError("EVOP Python variable body differs")
    return data


def outgoing_snapshot(info: dict, journal: Path, client: object) -> tuple[Path, bytes]:
    """Pin exactly the bytes that USB will send before the first write."""
    name = info["calculator_variable_name"]
    require_carrier_name(name)
    raw = Path(info["file"]).read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    if digest != info["sha256"]:
        raise RuntimeError("outgoing EVOP wrapper changed after packaging")
    data = validated_carrier_data(client, name, raw, outgoing=True)
    snapshot = journal / f"{name}-outgoing.8py2"
    snapshot.write_bytes(raw)
    if hashlib.sha256(snapshot.read_bytes()).hexdigest() != digest:
        raise RuntimeError("outgoing EVOP journal snapshot differs")
    return snapshot, data


def require_carrier_name(name: str) -> None:
    if (not isinstance(name, str) or not 1 <= len(name) <= 8 or
            any(letter not in "ABCDEFGHIJKLMNOPQRSTUVWXYZ" for letter in name)):
        raise RuntimeError("invalid EVOP variable name")


def send(project: Path, port: str, *, transfer: bool = False,
         usb_factory=Usb) -> dict:
    return send_info(package(project), port, transfer=transfer,
                     usb_factory=usb_factory)


def send_info(info: dict, port: str, *, transfer: bool = False,
              usb_factory=Usb) -> dict:
    if not transfer:
        return {**info, "mode": "offline package verification"}
    CONTROL.mkdir(parents=True, exist_ok=True)
    journal = Path(tempfile.mkdtemp(prefix="evop-send-", dir=CONTROL))
    usb = usb_factory(port, journal)
    name = info["calculator_variable_name"]
    if "pkg-version: 7.1.0.4421" not in usb.call("--get-info"):
        raise RuntimeError("connected calculator OS differs")
    if archived_carrier_count(usb, name):
        raise RuntimeError(f"{name} already exists; remove or rename it before sending")
    client = load_client()
    wrapper, expected = outgoing_snapshot(info, journal, client)
    usb.record({"event": "before_archive_transfer", "name": name,
                "wrapper_sha256": info["sha256"], "snapshot": str(wrapper)})
    usb.call("--send-file", str(wrapper), "archive")
    usb.record({"event": "archive_transfer_returned", "name": name})
    if archived_carrier_count(usb, name) != 1:
        raise RuntimeError(f"{name} is not one archived Python carrier")
    exported = journal / f"{name}-export.8py2"
    usb.call("--get-file", name, "15", str(exported))
    raw = exported.read_bytes()
    if validated_carrier_data(client, name, raw) != expected:
        raise RuntimeError("exported EVOP carrier differs from the package")
    usb.record({"event": "archive_export_verified", "name": name,
                "sha256": hashlib.sha256(raw).hexdigest()})
    return {**info, "mode": "transferred and exported", "journal": str(journal)}


def archived_carrier_count(usb: Usb, name: str) -> int:
    require_carrier_name(name)
    matches = []
    for line in usb.call("--list-files").splitlines():
        match = re.fullmatch(
            rf"\s*{name}\s+type=\s*(\d+)\s+size=\s*\d+\s+(RAM|ARC)\s*",
            line)
        if match:
            matches.append((int(match.group(1)), match.group(2)))
        elif re.match(rf"^\s*{name}\s", line):
            raise RuntimeError(f"{name} has an unrecognized directory entry")
    if matches and matches != [(15, "ARC")]:
        raise RuntimeError(f"{name} has an ambiguous or non-Archive entry")
    return len(matches)


def export_carrier(usb: Usb, name: str, client: object,
                   label: str = "before") -> tuple[Path, bytes]:
    backup = usb.journal_dir / f"{name}-{label}.8py2"
    usb.call("--get-file", name, "15", str(backup))
    raw = backup.read_bytes()
    data = validated_carrier_data(client, name, raw)
    usb.record({"event": "existing_carrier_backed_up", "name": name,
                "file": str(backup), "sha256": hashlib.sha256(raw).hexdigest()})
    return backup, data


def update(project: Path, port: str, *, transfer: bool = False,
           usb_factory=Usb) -> dict:
    return update_info(package(project), port, transfer=transfer,
                       usb_factory=usb_factory)


def update_info(info: dict, port: str, *, transfer: bool = False,
                usb_factory=Usb) -> dict:
    if not transfer:
        return {**info, "mode": "offline update package verification"}
    CONTROL.mkdir(parents=True, exist_ok=True)
    journal = Path(tempfile.mkdtemp(prefix="evop-update-", dir=CONTROL))
    usb = usb_factory(port, journal)
    name = info["calculator_variable_name"]
    if "pkg-version: 7.1.0.4421" not in usb.call("--get-info"):
        raise RuntimeError("connected calculator OS differs")
    if archived_carrier_count(usb, name) != 1:
        raise RuntimeError(f"{name} is not one archived Python carrier")
    client = load_client()
    backup, previous = export_carrier(usb, name, client)
    wrapper, expected = outgoing_snapshot(info, journal, client)
    if previous == expected:
        return {**info, "mode": "already installed", "backup": str(backup),
                "journal": str(journal)}
    usb.record({"event": "before_archive_replace", "name": name,
                "new_wrapper_sha256": info["sha256"],
                "snapshot": str(wrapper)})
    try:
        usb.call("--send-file", str(wrapper), "archive")
        usb.record({"event": "archive_replace_returned", "name": name})
        if archived_carrier_count(usb, name) != 1:
            raise RuntimeError(f"{name} did not become one archived variable")
        _, actual = export_carrier(usb, name, client, "after")
        if actual != expected:
            raise RuntimeError(f"{name} replacement differs")
    except Exception as exc:
        raise RuntimeError(
            f"{name} update may be partial; inspect backup {backup} and journal {journal}: {exc}"
        ) from exc
    return {**info, "mode": "updated and exported", "backup": str(backup),
            "journal": str(journal)}


def remove(project: Path, port: str, *, delete: bool = False,
           usb_factory=Usb) -> dict:
    name = name_from_project(project)
    if not delete:
        return {"calculator_variable_name": name,
                "mode": "offline remove plan", "hardware_transfer": "not performed"}
    CONTROL.mkdir(parents=True, exist_ok=True)
    journal = Path(tempfile.mkdtemp(prefix="evop-remove-", dir=CONTROL))
    usb = usb_factory(port, journal)
    if "pkg-version: 7.1.0.4421" not in usb.call("--get-info"):
        raise RuntimeError("connected calculator OS differs")
    if archived_carrier_count(usb, name) != 1:
        raise RuntimeError(f"{name} is not one archived Python carrier")
    backup, _ = export_carrier(usb, name, load_client())
    usb.record({"event": "before_archive_delete", "name": name,
                "backup": str(backup)})
    try:
        usb.call("--delete-file", name, "15")
        usb.record({"event": "archive_delete_returned", "name": name})
        if archived_carrier_count(usb, name) != 0:
            raise RuntimeError(f"{name} remains in Archive")
    except Exception as exc:
        raise RuntimeError(
            f"{name} removal may be partial; inspect backup {backup} and journal {journal}: {exc}"
        ) from exc
    return {"calculator_variable_name": name, "mode": "removed",
            "backup": str(backup), "journal": str(journal)}


def restore(backup: Path, name: str, port: str, *, transfer: bool = False,
            usb_factory=Usb) -> dict:
    """Restore one verified EVOP Archive export, preserving a current carrier."""
    require_carrier_name(name)
    client = load_client()
    raw = backup.read_bytes()
    validated_carrier_data(client, name, raw, outgoing=True)
    info = {"file": str(backup), "calculator_variable_name": name,
            "sha256": hashlib.sha256(raw).hexdigest()}
    if not transfer:
        return {**info, "mode": "offline backup verification"}
    CONTROL.mkdir(parents=True, exist_ok=True)
    journal = Path(tempfile.mkdtemp(prefix="evop-restore-", dir=CONTROL))
    usb = usb_factory(port, journal)
    if "pkg-version: 7.1.0.4421" not in usb.call("--get-info"):
        raise RuntimeError("connected calculator OS differs")
    present = archived_carrier_count(usb, name)
    previous_backup = None
    previous = None
    if present:
        previous_backup, previous = export_carrier(usb, name, client)
    snapshot, expected = outgoing_snapshot(info, journal, client)
    if previous == expected:
        return {**info, "mode": "already restored", "journal": str(journal),
                "previous_backup": str(previous_backup)}
    usb.record({"event": "before_archive_restore", "name": name,
                "snapshot": str(snapshot), "previous_backup":
                str(previous_backup) if previous_backup else None})
    try:
        usb.call("--send-file", str(snapshot), "archive")
        usb.record({"event": "archive_restore_returned", "name": name})
        if archived_carrier_count(usb, name) != 1:
            raise RuntimeError(f"{name} did not become one archived variable")
        _, actual = export_carrier(usb, name, client, "after")
        if actual != expected:
            raise RuntimeError(f"{name} restored copy differs")
    except Exception as exc:
        raise RuntimeError(
            f"{name} restore may be partial; inspect source {backup} and journal {journal}: {exc}"
        ) from exc
    return {**info, "mode": "restored and exported", "journal": str(journal),
            "previous_backup": str(previous_backup) if previous_backup else None}


def emulate(project: Path, *, installed_flash: Path | None = None,
            break_entry: bool = False, keys: str | None = None) -> dict:
    name = name_from_project(project)
    carrier = project / "build" / f"{name}.py"
    if not carrier.is_file():
        raise ValueError(f"build the project before emulation: {carrier}")
    command = [sys.executable, str(ROOT / "tools/emulate_evop.py"),
               str(carrier), "--name", name]
    if installed_flash:
        command += ["--installed-flash", str(installed_flash.resolve())]
    if break_entry:
        command.append("--break-entry")
    if keys:
        command += ["--keys", keys]
    result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True)
    if result.returncode:
        raise ValueError(result.stderr.strip() or result.stdout.strip() or
                         "EVOP emulator run failed")
    return json.loads(result.stdout)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    create = commands.add_parser("init", help="create a C project")
    create.add_argument("project", type=Path)
    create.add_argument("--name", required=True)
    compile_cmd = commands.add_parser("build", help="build EVOP and transfer script")
    compile_cmd.add_argument("project", type=Path)
    compile_cmd.add_argument("--linked", action="store_true",
                             help="link strings and mutable globals at the runner RAM address")
    menu_cmd = commands.add_parser("menu", help="build the on-calculator EVOP picker carrier")
    menu_cmd.add_argument("output", type=Path,
                          help="directory for EVOMENU.evop, .py, and .8py2")
    menu_cmd.add_argument("--port", default=os.environ.get("EVO_USB_SERIAL", "COM4"))
    menu_cmd.add_argument("--transfer", action="store_true",
                          help="send a new EVOMENU carrier to Archive and verify by export")
    menu_cmd.add_argument("--update", action="store_true",
                          help="back up and replace an existing EVOMENU carrier")
    package_cmd = commands.add_parser("package", help="make an archived .8py2 carrier")
    package_cmd.add_argument("project", type=Path)
    send_cmd = commands.add_parser("send", help="verify or transfer an archived EVOP carrier")
    send_cmd.add_argument("project", type=Path)
    send_cmd.add_argument("--port", default=os.environ.get("EVO_USB_SERIAL", "COM4"))
    send_cmd.add_argument("--transfer", action="store_true",
                          help="send to calculator Archive and verify by export")
    update_cmd = commands.add_parser("update", help="back up and replace an EVOP carrier")
    update_cmd.add_argument("project", type=Path)
    update_cmd.add_argument("--port", default=os.environ.get("EVO_USB_SERIAL", "COM4"))
    update_cmd.add_argument("--transfer", action="store_true",
                            help="replace the existing archived carrier")
    remove_cmd = commands.add_parser("remove", help="back up and delete an EVOP carrier")
    remove_cmd.add_argument("project", type=Path)
    remove_cmd.add_argument("--port", default=os.environ.get("EVO_USB_SERIAL", "COM4"))
    remove_cmd.add_argument("--delete", action="store_true",
                            help="delete the existing archived carrier")
    restore_cmd = commands.add_parser("restore", help="verify or restore an EVOP backup")
    restore_cmd.add_argument("backup", type=Path)
    restore_cmd.add_argument("--name", required=True,
                             help="expected calculator variable name")
    restore_cmd.add_argument("--port", default=os.environ.get("EVO_USB_SERIAL", "COM4"))
    restore_cmd.add_argument("--transfer", action="store_true",
                             help="send the verified backup to Archive and verify by export")
    inspect = commands.add_parser("inspect", help="check an EVOP container")
    inspect.add_argument("container", type=Path)
    simulate = commands.add_parser("emulate", help="send and launch a built project in the emulator")
    simulate.add_argument("project", type=Path)
    simulate.add_argument("--installed-flash", type=Path,
                          help="guest-installed runner fixture")
    simulate.add_argument("--break-entry", action="store_true",
                          help="save a debugger-ready state at program entry")
    simulate.add_argument("--keys", help="emulator key sequence for launch")
    args = parser.parse_args()
    try:
        if args.command == "init":
            init(args.project.resolve(), args.name)
            result = {"project": str(args.project.resolve()), "name": args.name, "abi": 1}
        elif args.command == "build":
            result = build(args.project.resolve(), linked=args.linked)
        elif args.command == "menu":
            if args.transfer and args.update:
                raise ValueError("choose --transfer or --update")
            info = menu(args.output.resolve())
            if args.transfer:
                result = send_info(info, args.port, transfer=True)
            elif args.update:
                result = update_info(info, args.port, transfer=True)
            else:
                result = {**info, "mode": "offline package verification"}
        elif args.command == "package":
            result = package(args.project.resolve())
        elif args.command == "send":
            result = send(args.project.resolve(), args.port, transfer=args.transfer)
        elif args.command == "update":
            result = update(args.project.resolve(), args.port, transfer=args.transfer)
        elif args.command == "remove":
            result = remove(args.project.resolve(), args.port, delete=args.delete)
        elif args.command == "restore":
            result = restore(args.backup.resolve(), args.name, args.port,
                             transfer=args.transfer)
        elif args.command == "inspect":
            code = unpack(args.container.read_bytes())
            result = {"format": "EVOP/1", "code_bytes": len(code)}
        else:
            result = emulate(args.project.resolve(),
                             installed_flash=args.installed_flash,
                             break_entry=args.break_entry, keys=args.keys)
    except (ValueError, FileNotFoundError, KeyError, RuntimeError) as exc:
        parser.error(str(exc))
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
