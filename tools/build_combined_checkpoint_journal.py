"""Host model for one compact, append-only Archive progress record.

The record stores a manifest digest in immutable bytes and one eight-byte
commit slot per stage. This is a format and recovery model, not a guest writer.
OS acceptance and GarbageCollect preservation still need emulator validation.
"""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
import struct
import zlib

from build_combined_checkpoint_plan import classify


NAME = "EVJOUR"
MAGIC = b"EVJRNL2\0"
DATA_BYTES = 1024
SLOTS_AT = 64
SLOT_BYTES = 8
MAX_STAGES = (DATA_BYTES - SLOTS_AT) // SLOT_BYTES
ERASED = b"\xff" * SLOT_BYTES


def _header(data_length: int) -> bytes:
    tokens = [0xE800 + ord(char) - ord("A") for char in NAME]
    return (struct.pack("<7I", 0x23455432, 255, 0, 17, data_length, 8,
                        len(NAME) * 2) +
            struct.pack("<8H", *(tokens + [0] * (8 - len(tokens)))))


def _token(digest: bytes, index: int) -> bytes:
    result = hashlib.sha256(MAGIC + digest + struct.pack("<I", index)).digest()[:8]
    if result[:4] == b"\xff" * 4 or result[4:] == b"\xff" * 4:
        raise ValueError("journal token collides with erased word")
    return result


def _sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def binding(manifest: dict, hook_data: bytes, hook_header: bytes) -> tuple[bytes, list[tuple[int, bytes]]]:
    """Bind immutable stage content and geometry, excluding source/program hashes."""
    stages = manifest["stages"]
    count = len(stages)
    if not 1 <= count <= MAX_STAGES or len(hook_header) != 44 or len(hook_data) % 4:
        raise ValueError("stage count or hook geometry differs")
    if _sha(hook_data) != manifest["data_sha256"] or _sha(hook_header) != manifest["header_sha256"]:
        raise ValueError("hook bytes differ from stage manifest")
    start = int(manifest["new_data_vma"], 16)
    head = int(manifest["new_header_vma"], 16)
    old = int(manifest["layout"]["old_header"], 16)
    if start + len(hook_data) != head or int(manifest["old_record_vma"], 16) < 0:
        raise ValueError("hook position differs")
    if [stage["index"] for stage in stages] != list(range(count)) or [
        stage["label"] for stage in stages
    ] != ["data"] * (count - 3) + ["header-tail", "retire-old-GCFIXC", "header-magic"]:
        raise ValueError("stage order differs")
    wanted = []
    next_data = 0
    descriptors = []
    for index, stage in enumerate(stages):
        address, length, label = int(stage["target_vma"], 16), stage["bytes"], stage["label"]
        if label == "data":
            offset = address - start
            if offset < next_data or offset < 0 or length <= 0 or length % 4 or offset % 4 or offset + length > len(hook_data) or hook_data[next_data:offset] != b"\xff" * (offset - next_data):
                raise ValueError("data stage geometry differs")
            part = hook_data[offset:offset + length]
            next_data = offset + length
        elif label == "header-tail" and address == head + 4 and length == 40:
            if hook_data[next_data:] != b"\xff" * (len(hook_data) - next_data):
                raise ValueError("unwritten hook data is not erased")
            part = hook_header[4:]
        elif label == "retire-old-GCFIXC" and address == old + 4 and length == 1:
            part = b"\0"
        elif label == "header-magic" and address == head and length == 4:
            part = hook_header[:4]
        else:
            raise ValueError("terminal stage geometry differs")
        if stage.get("content_sha256", _sha(part)) != _sha(part):
            raise ValueError(f"stage {index} content hash differs")
        wanted.append((address, part))
        descriptors.append({"index": index, "label": label, "target_vma": address,
                            "bytes": length, "content_sha256": _sha(part)})
    canonical = {"format": "EVJOUR-binding-v2", "new_data_vma": start,
                 "new_header_vma": head,
                 "old_record_vma": int(manifest["old_record_vma"], 16),
                 "layout": manifest["layout"], "hook_data_sha256": _sha(hook_data),
                 "hook_header_sha256": _sha(hook_header), "stages": descriptors}
    digest = hashlib.sha256(json.dumps(canonical, sort_keys=True,
                                        separators=(",", ":")).encode()).digest()
    return digest, wanted


def _build_record(manifest_digest: bytes, stage_count: int) -> tuple[bytes, bytes]:
    if len(manifest_digest) != 32 or not 1 <= stage_count <= MAX_STAGES:
        raise ValueError("manifest digest or stage count differs")
    data = bytearray(b"\xff" * DATA_BYTES)
    data[:8] = MAGIC
    struct.pack_into("<II", data, 8, 2, stage_count)
    data[16:48] = manifest_digest
    struct.pack_into("<I", data, 48, zlib.crc32(data[:48]))
    data[52:SLOTS_AT] = b"\0" * (SLOTS_AT - 52)
    return bytes(data), _header(len(data))


def build_record(manifest: dict, hook_data: bytes, hook_header: bytes) -> tuple[bytes, bytes]:
    digest, wanted = binding(manifest, hook_data, hook_header)
    return _build_record(digest, len(wanted))


@dataclass(frozen=True)
class Progress:
    completed: int
    pending: str


def read(data: bytes, header: bytes, manifest: dict,
         hook_data: bytes, hook_header: bytes) -> Progress:
    manifest_digest, wanted_stages = binding(manifest, hook_data, hook_header)
    stage_count = len(wanted_stages)
    blank, expected_header = _build_record(manifest_digest, stage_count)
    if (header != expected_header or len(data) != DATA_BYTES or
            data[:SLOTS_AT] != blank[:SLOTS_AT] or
            data[SLOTS_AT + stage_count * SLOT_BYTES:] !=
            blank[SLOTS_AT + stage_count * SLOT_BYTES:]):
        raise ValueError("journal identity, prefix, or unused space differs")
    completed = 0
    for index in range(stage_count):
        at = SLOTS_AT + index * SLOT_BYTES
        observed = data[at:at + SLOT_BYTES]
        expected = _token(manifest_digest, index)
        if observed == expected:
            if index == stage_count - 1:
                return Progress(completed, "terminal-intent")
            completed += 1
            continue
        tail = data[at + SLOT_BYTES:SLOTS_AT + stage_count * SLOT_BYTES]
        if any(tail[j:j + SLOT_BYTES] != ERASED
               for j in range(0, len(tail), SLOT_BYTES)):
            raise ValueError("journal slots are out of order")
        if observed == ERASED:
            return Progress(completed, "terminal-erased" if index == stage_count - 1 else "erased")
        words = (observed[:4], observed[4:])
        wanted = (expected[:4], expected[4:])
        if words[0] == b"\xff" * 4 and words[1] != b"\xff" * 4:
            raise ValueError("journal commit word precedes token word")
        if any((int.from_bytes(have, "little") & int.from_bytes(want, "little")) !=
               int.from_bytes(want, "little") for have, want in zip(words, wanted)):
            raise ValueError("journal contains incompatible programmed bits")
        return Progress(completed, "terminal-word-prefix" if index == stage_count - 1 else "word-prefix")
    raise AssertionError("terminal slot was not classified")


def _commit(data: bytes, header: bytes, manifest: dict,
            hook_data: bytes, hook_header: bytes, stage: int, *, words: int = 2) -> bytes:
    """Model one or both monotonic word writes after target verification."""
    manifest_digest, wanted_stages = binding(manifest, hook_data, hook_header)
    stage_count = len(wanted_stages)
    progress = read(data, header, manifest, hook_data, hook_header)
    if (stage != progress.completed or not 1 <= words <= 2 or stage >= stage_count or
            progress.pending == "terminal-intent"):
        raise ValueError("journal stage or write count differs")
    result = bytearray(data)
    at = SLOTS_AT + stage * SLOT_BYTES
    wanted = _token(manifest_digest, stage)
    for offset in range(0, words * 4, 4):
        have = int.from_bytes(result[at + offset:at + offset + 4], "little")
        target = int.from_bytes(wanted[offset:offset + 4], "little")
        if have & target != target:
            raise ValueError("journal write would require setting flash bits")
        result[at + offset:at + offset + 4] = target.to_bytes(4, "little")
    read(bytes(result), header, manifest, hook_data, hook_header)
    return bytes(result)


def action(data: bytes, header: bytes, manifest: dict, hook_data: bytes,
           hook_header: bytes, flash: bytes, *, flash_base: int = 16) -> tuple[Progress, str]:
    """Verify committed targets, then classify the first unfinished stage."""
    _, wanted = binding(manifest, hook_data, hook_header)
    progress = read(data, header, manifest, hook_data, hook_header)
    terminal_address, terminal_target = wanted[-1]
    terminal_observed = flash[flash_base + terminal_address:
                              flash_base + terminal_address + len(terminal_target)]
    terminal_state = classify(terminal_target, terminal_observed)
    if terminal_state == "damaged":
        raise ValueError("terminal header magic is corrupt")
    if terminal_state == "complete" and progress.pending != "terminal-intent":
        raise ValueError("terminal header magic precedes intent token")
    for index, (address, target) in enumerate(wanted):
        observed = flash[flash_base + address:flash_base + address + len(target)]
        if index < progress.completed:
            if observed != target:
                raise ValueError(f"committed stage {index} output differs")
        elif index == progress.completed:
            if index == len(wanted) - 1:
                if terminal_state == "complete":
                    return Progress(len(wanted), "done"), "done"
                return progress, "erased"
            state = classify(target, observed)
            if state == "damaged" or progress.pending == "word-prefix" and state != "complete":
                raise ValueError("uncommitted stage output differs")
            return progress, state
    raise AssertionError("progress is outside stage range")


def commit(data: bytes, header: bytes, manifest: dict, hook_data: bytes,
           hook_header: bytes, flash: bytes, stage: int, *, words: int = 2,
           flash_base: int = 16) -> bytes:
    """Commit verified output, or terminal intent while magic is still erased."""
    progress, state = action(data, header, manifest, hook_data, hook_header,
                             flash, flash_base=flash_base)
    _, wanted = binding(manifest, hook_data, hook_header)
    required_state = "erased" if stage == len(wanted) - 1 else "complete"
    if progress.completed != stage or state != required_state:
        raise ValueError("stage output is not ready to checkpoint")
    return _commit(data, header, manifest, hook_data, hook_header, stage, words=words)
