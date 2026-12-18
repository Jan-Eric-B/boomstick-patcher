#!/usr/bin/env python3
"""decode-save: print an Army of Darkness Defense save file as readable keys.

Usage (run with -I, pass the path as an argument):
    python -I decode-save.py [--libgame FILE] FILE            full dump
    python -I decode-save.py [--libgame FILE] --oneline FILE  one line: time, checksum, gold, wave
    python -I decode-save.py [--libgame FILE] --json FILE     JSON (values typed)
    python -I decode-save.py [--libgame FILE] --raw FILE      generic protobuf tree of the payload

FILE is the guest file files/userdata/defaultuser (in a phone backup or pulled
from the phone). Exit code 0 = parsed and checksum OK, 1 = checksum mismatch,
2 = not a readable save (I/O error, truncated or malformed protobuf, a field
with an unexpected wire type, a value out of range) or no usable key (see
below; --raw still prints the tree, then exits 2 because the checksum was not
checked). save-backup.sh restores a save only when this exits 0.

The checksum key is not stored here: it is read at run time from your own copy of
the game, the libgame.so of the 1.1.1 APK, armeabi-v7a (320 bytes at file offset
0x88c5bc, checked against a sha256 before use). It is looked up only when a
checksum is computed, in this order:
    1. --libgame FILE   a libgame.so, or the 1.1.1 APK (lib/armeabi-v7a/libgame.so
                        is read from the zip, nothing is extracted)
    2. env AODD_LIBGAME the same two forms
    3. `apk111=PATH` in local.conf next to this script (tools/aodd_conf.py reads it)
A source that is given but is not the 1.1.1 armeabi-v7a libgame.so is an error;
the next source is not tried.

File format (observed in libgame 1.1.1, armeabi-v7a; SecureFileBackendData
load/flush at Ghidra 0x003e4124 / 0x003e3c0c, and confirmed on all saved files):
    engine.serialization.protobuf.SecureStorage
      1  int64  timestamp (time(NULL) at flush; 32-bit time_t on armv7)
      2  bytes  16 byte checksum = MD5(payload + KEY[ts % 64 : ts % 64 + 256])
      3  bytes  payload = protobuf Storage (below)
    Storage       { 2: Group* }
    Group         { 1: name string, 2: KeyValuePair* }
    KeyValuePair  { 1: key string, 2: Variant }
    Variant       { 1 string, 2 bool, 3 float, 4 double, 5 int32, 6 uint32,
                    7 int64, 8 uint64, 9 bytes }   (exactly one is set)
KEY is the 320 byte blob at libgame ELF vaddr 0x88c5bc (Ghidra 0x89c5bc).
"""
import hashlib
import json
import os
import struct
import sys
import time
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.dont_write_bytecode = True
sys.path.insert(0, os.path.join(HERE, "tools"))
from aodd_conf import Fail, local_conf  # noqa: E402

LIBGAME_MEMBER = "lib/armeabi-v7a/libgame.so"
KEY_OFFSET = 0x88c5bc      # file offset of the key in libgame.so (first PT_LOAD maps offset = vaddr)
KEY_SIZE = 320
KEY_SHA256 = "a443b2f03856627783f180f10bef10a0f0f7b1de5a1f62a2f8e5ffe28718fe1b"
KEY_MOD = 64
KEY_LEN = 256
TS_MAX = (1 << 32) - 1    # time(NULL) from a 32-bit time_t, stored as int64

VARINT, I64, LEN, I32 = 0, 1, 2, 5
WIRE_NAMES = {VARINT: "varint", I64: "64-bit", LEN: "length-delimited", I32: "32-bit"}


def _u(bits):
    return lambda v: v & ((1 << bits) - 1)


def _s(bits):
    def conv(v):
        v &= (1 << bits) - 1
        return v - (1 << bits) if v >> (bits - 1) else v
    return conv


# Variant field -> (type name, wire type, value converter). Exactly one field is set.
VARIANT = {
    1: ("string", LEN, lambda v: v.decode("utf-8", "replace")),
    2: ("bool", VARINT, bool),
    3: ("float", I32, lambda v: struct.unpack("<f", v)[0]),
    4: ("double", I64, lambda v: struct.unpack("<d", v)[0]),
    5: ("int32", VARINT, _s(32)),      # negative int32 is sign-extended to 64 bits on the wire
    6: ("uint32", VARINT, _u(32)),
    7: ("int64", VARINT, _s(64)),
    8: ("uint64", VARINT, _u(64)),
    9: ("bytes", LEN, lambda v: v.hex()),
}


def read_varint(buf, i):
    """Return (value, next index); at most 10 bytes and 64 bits, like protobuf."""
    result = 0
    for n in range(10):
        if i >= len(buf):
            raise ValueError("truncated varint")
        c = buf[i]
        i += 1
        result |= (c & 0x7F) << (7 * n)
        if c < 0x80:
            if result >> 64:
                raise ValueError("varint larger than 64 bits")
            return result, i
    raise ValueError("varint longer than 10 bytes")


def read_value(buf, i, field, wire):
    """Return (value, next index) of one field value: int for varint, bytes otherwise."""
    if wire == VARINT:
        return read_varint(buf, i)
    if wire == LEN:
        n, i = read_varint(buf, i)
    elif wire in (I64, I32):
        n = 8 if wire == I64 else 4
    else:
        raise ValueError("field %d: unsupported wire type %d" % (field, wire))
    val = bytes(buf[i:i + n])
    if len(val) != n:
        raise ValueError("truncated field %d" % field)
    return val, i + n


def parse(buf):
    """Return a list of (field, wire_type, value) for one protobuf message."""
    i = 0
    out = []
    while i < len(buf):
        key, i = read_varint(buf, i)
        field, wire = key >> 3, key & 7
        if field == 0:
            raise ValueError("field number 0")
        val, i = read_value(buf, i, field, wire)
        out.append((field, wire, val))
    return out


def fields(buf):
    """Parse one message to {field: [(wire, value), ...]} (values in file order)."""
    msg = {}
    for field, wire, val in parse(buf):
        msg.setdefault(field, []).append((wire, val))
    return msg


def expect(msg, field, wire, what):
    """Values of `field` in `msg`; ValueError when one has another wire type."""
    vals = []
    for w, v in msg.get(field, []):
        if w != wire:
            raise ValueError("%s field %d: wire type %s, expected %s" % (
                what, field, WIRE_NAMES.get(w, w), WIRE_NAMES[wire]))
        vals.append(v)
    return vals


def expect_one(msg, field, wire, what):
    vals = expect(msg, field, wire, what)
    if len(vals) != 1:
        raise ValueError("%s field %d: expected exactly one, found %d" % (what, field, len(vals)))
    return vals[0]


# ---------------------------------------------------------------- the key (read from the user's game)

class KeyUnavailable(Fail):
    """The checksum key cannot be read: no source given, or a source that is not the right file."""


class NoKeySource(KeyUnavailable):
    """No key source given at all (neither --libgame, AODD_LIBGAME nor apk111 in local.conf)."""


_libgame_arg = None
_key = None


def set_libgame(path):
    """Use PATH (libgame.so or APK) as the key source, ahead of AODD_LIBGAME and local.conf."""
    global _libgame_arg, _key
    _libgame_arg = path
    _key = None


def key_source():
    """(path, where it came from) of the key source, or None when there is none."""
    if _libgame_arg:
        return _libgame_arg, "--libgame"
    env = os.environ.get("AODD_LIBGAME")
    if env:
        return env, "AODD_LIBGAME"
    apk = local_conf(HERE).get("apk111")
    return (apk, "apk111 in local.conf") if apk else None


def read_key(path):
    """The 320 byte key from a libgame.so or from the 1.1.1 APK; KeyUnavailable unless it checks out."""
    try:
        with open(path, "rb") as fh:
            elf = fh.read(4) == b"\x7fELF"
            if elf:
                fh.seek(KEY_OFFSET)
                blob = fh.read(KEY_SIZE)
        if not elf:
            if not zipfile.is_zipfile(path):
                raise KeyUnavailable("%s is neither a libgame.so nor an APK; need the 1.1.1 "
                                     "armeabi-v7a libgame.so" % path)
            with zipfile.ZipFile(path) as z:
                try:
                    blob = z.read(LIBGAME_MEMBER)[KEY_OFFSET:KEY_OFFSET + KEY_SIZE]
                except KeyError:
                    raise KeyUnavailable("%s has no %s; need the 1.1.1 APK" % (path, LIBGAME_MEMBER))
    except (OSError, zipfile.BadZipFile, EOFError) as exc:
        raise KeyUnavailable("cannot read %s: %s" % (path, exc))
    if len(blob) != KEY_SIZE or hashlib.sha256(blob).hexdigest() != KEY_SHA256:
        raise KeyUnavailable("%s is not the 1.1.1 armeabi-v7a libgame.so" % path)
    return blob


def get_key():
    """The key, read on first use. NoKeySource when no source is given."""
    global _key
    if _key is None:
        src = key_source()
        if src is None:
            raise NoKeySource(
                "no source for the checksum key. Give your own copy of the 1.1.1 game (the APK, or its "
                "armeabi-v7a libgame.so) in one of three ways: --libgame FILE, the environment variable "
                "AODD_LIBGAME, or a line apk111=PATH in local.conf beside this script")
        _key = read_key(src[0])
    return _key


def checksum(payload, ts):
    off = ts % KEY_MOD
    return hashlib.md5(payload + get_key()[off:off + KEY_LEN]).digest()


def variant_value(buf):
    """Decode a Variant message to (type name, python value)."""
    msg = fields(buf)
    found = [(f, v) for f, (_, wire, _) in sorted(VARIANT.items())
             for v in expect(msg, f, wire, "Variant")]
    if not found:
        return "empty", None
    if len(found) > 1:
        raise ValueError("Variant has %d values, expected one" % len(found))
    f, v = found[0]
    name, _, conv = VARIANT[f]
    return name, conv(v)


def text(v):
    return v.decode("utf-8", "replace")


def decode_file(data, verify=True):
    """Parse a save. verify=False skips the checksum (the key is not read): checksum_ok is None."""
    top = fields(data)
    what = "SecureStorage"
    ts = expect_one(top, 1, VARINT, what)
    chk = expect_one(top, 2, LEN, what)
    payload = expect_one(top, 3, LEN, what)
    if len(chk) != 16:
        raise ValueError("checksum is %d bytes, expected 16" % len(chk))
    if ts > TS_MAX:
        raise ValueError("timestamp %d out of range 0..%d" % (ts, TS_MAX))
    groups = {}
    order = []
    for gv in expect(fields(payload), 2, LEN, "Storage"):
        group = fields(gv)
        name = text(expect_one(group, 1, LEN, "Group"))
        if name in groups:
            raise ValueError("duplicate group name %r" % name)
        items = []
        for kv in expect(group, 2, LEN, "Group %r" % name):
            pair = fields(kv)
            key = text(expect_one(pair, 1, LEN, "KeyValuePair"))
            var = expect(pair, 2, LEN, "KeyValuePair %r" % key)
            if len(var) > 1:
                raise ValueError("KeyValuePair %r has %d values" % (key, len(var)))
            items.append((key, variant_value(var[0]) if var else ("empty", None)))
        groups[name] = items
        order.append(name)
    return {
        "timestamp": ts,
        "checksum": chk,
        "checksum_ok": checksum(payload, ts) == chk if verify else None,
        "payload": payload,
        "groups": groups,
        "order": order,
    }


def get(save, group, key, default=None):
    for k, (t, v) in save["groups"].get(group, []):
        if k == key:
            return v
    return default


def utc(ts):
    return time.strftime("%Y-%m-%d %H:%M:%S UTC", time.gmtime(ts))


def oneline(save):
    def show(v):
        return "-" if v is None or v == "" else v
    return "saved=%s checksum=%s gold=%s gold_from_iap=%s wave=%s units=%s spells=%s" % (
        utc(save["timestamp"]), "OK" if save["checksum_ok"] else "BAD",
        show(get(save, "gold", "gold")), show(get(save, "gold", "gold_from_iap")),
        show(get(save, "wave", "current_wave")),
        show(get(save, "custom", "selected_units")),
        show(get(save, "custom", "selected_spells")))


def dump(save, path, size):
    lines = ["file: %s (%d bytes)" % (path, size),
             "saved: %s (%d)" % (utc(save["timestamp"]), save["timestamp"]),
             "checksum: %s  %s  [MD5(payload + KEY[ts%%64:+256])]" % (
                 save["checksum"].hex(), "OK" if save["checksum_ok"] else "MISMATCH")]
    for name in save["order"]:
        items = save["groups"][name]
        lines.append("[%s]%s" % (name, "" if items else "  (empty)"))
        for key, (typ, val) in items:
            shown = json.dumps(val) if typ == "string" else val
            lines.append("  %s = %s  (%s)" % (key, shown, typ))
    return "\n".join(lines)


def raw(buf, indent=0):
    lines = []
    for f, w, v in parse(buf):
        pad = " " * indent
        if w == LEN:
            try:
                sub = parse(v)
                ok = len(v) > 0 and all(0 < ff < 64 for ff, _, _ in sub)
                printable = v.isascii() and v.decode().isprintable()
            except Exception:
                ok, printable = False, False
            if ok and not printable:
                lines.append("%s%d {" % (pad, f))
                lines.extend(raw(v, indent + 2))
                lines.append("%s}" % pad)
                continue
        lines.append("%s%d = %r" % (pad, f, v))
    return lines


def render(mode, save, data, path):
    if mode == "oneline":
        return oneline(save)
    if mode == "json":
        out = {"timestamp": save["timestamp"], "checksum": save["checksum"].hex(),
               "checksum_ok": save["checksum_ok"],
               "groups": {g: [{"key": k, "type": t, "value": v} for k, (t, v) in save["groups"][g]]
                          for g in save["order"]}}
        return json.dumps(out, indent=2)
    if mode == "raw":
        return "\n".join(raw(data))
    return dump(save, path, len(data))


def main(argv):
    # a key that the console code page cannot show must not crash the print (exit 1 = mismatch)
    sys.stdout.reconfigure(errors="backslashreplace")
    mode = "dump"
    args = []
    it = iter(argv)
    for a in it:
        if a in ("--oneline", "--json", "--raw"):
            mode = a[2:]
        elif a in ("-h", "--help"):
            print(__doc__)
            return 0
        elif a == "--libgame" or a.startswith("--libgame="):
            val = a.partition("=")[2] if "=" in a else next(it, "")
            if not val:
                print("decode-save: --libgame needs a file", file=sys.stderr)
                return 2
            set_libgame(val)
        else:
            args.append(a)
    if len(args) != 1:
        print("usage: decode-save.py [--libgame FILE] [--oneline|--json|--raw] FILE", file=sys.stderr)
        return 2
    verify = True
    try:
        if mode == "raw":
            try:
                get_key()
            except NoKeySource as exc:     # the tree needs no key: print it, but exit 2 (not checked)
                verify = False
                print("decode-save: warning: checksum not checked: %s" % exc, file=sys.stderr)
        with open(args[0], "rb") as fh:
            data = fh.read()
        save = decode_file(data, verify)
        text_out = render(mode, save, data, args[0])
    except Fail as exc:
        print("decode-save: %s" % exc, file=sys.stderr)
        return 2
    except Exception as exc:   # any failure to read or render the file means "not a readable save"
        print("decode-save: %s: %s: %s" % (args[0], type(exc).__name__, exc), file=sys.stderr)
        return 2
    print(text_out)
    if save["checksum_ok"] is None:
        return 2
    return 0 if save["checksum_ok"] else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
