#!/usr/bin/env python3
"""Gates of the monitoring teaser generator (spec 027, stdlib only).

  check_teaser.py glimpse <test-file>
  check_teaser.py texts <dir> [--allow-ip IP]... [--deny WORD]...
  check_teaser.py gif <file.gif>

Exit 0 when the gate holds, 1 on a violation (explained on stderr/stdout).
"""
import argparse
import ipaddress
import os
import re
import subprocess
import sys
from pathlib import Path

MAX_GLIMPSE_LINES = 14
MAX_DURATION_S = 60.0
MAX_WIDTH_PX = 830
MAX_SIZE_BYTES = 5_000_000

_PRIVATE_NETS = [ipaddress.ip_network(n) for n in
                 ("127.0.0.0/8", "10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")]
_LOOPBACK = ipaddress.ip_network("127.0.0.0/8")
_EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+")
_IPV4 = re.compile(r"(?<![\d.])(?:\d{1,3}\.){3}\d{1,3}(?![\d.])")


def _err(msg):
    print(msg, file=sys.stderr)


# ---------------------------------------------------------------- glimpse

def cmd_glimpse(path):
    lines = Path(path).read_text(encoding="utf-8").splitlines()
    start = next((i for i, ln in enumerate(lines) if re.match(r"\s*test\(", ln)), None)
    if start is None:
        _err(f"glimpse: no test( call in {path}")
        return 1
    end = next((i for i in range(start, len(lines)) if re.match(r"\s*\}\);\s*$", lines[i])), None)
    if end is None:
        _err(f"glimpse: the test( at line {start + 1} of {path} has no closing }});")
        return 1
    block = lines[start:end + 1]
    if len(block) > MAX_GLIMPSE_LINES:
        _err(f"glimpse: the test is {len(block)} lines, more than {MAX_GLIMPSE_LINES} "
             f"(not legible in the teaser)")
        return 1
    text = "\n".join(block)
    required = {
        "goto": r"\bgoto\b",
        "typeByImage or fill": r"\btypeByImage\b|\.fill\(",
        "click": r"\bclick\w*\(",
        "toContainText": r"\btoContainText\b",
    }
    missing = [name for name, rx in required.items() if not re.search(rx, text)]
    if missing:
        _err(f"glimpse: the test lacks: {', '.join(missing)}")
        return 1
    for i, ln in enumerate(block, start=start + 1):
        print(f"{i}\t{ln}")
    return 0


# ------------------------------------------------------------------ texts

def cmd_texts(directory, allow_ip, deny):
    allowed = set()
    for raw in allow_ip:
        try:
            ip = ipaddress.ip_address(raw)
        except ValueError:
            _err(f"texts: --allow-ip {raw!r} is not an IPv4 address")
            return 1
        if not any(ip in net for net in _PRIVATE_NETS):
            _err(f"texts: --allow-ip {raw} is neither loopback nor RFC 1918; refused")
            return 1
        allowed.add(ip)
    deny_words = [w.lower() for w in deny if w]
    hits = 0
    for f in sorted(Path(directory).rglob("*")):
        if not f.is_file():
            continue
        text = f.read_text(encoding="utf-8", errors="replace")
        for m in _EMAIL.finditer(text):
            print(f"{f.name}: e-mail address {m.group(0)}")
            hits += 1
        for m in _IPV4.finditer(text):
            try:
                ip = ipaddress.ip_address(m.group(0))
            except ValueError:
                continue
            if ip in _LOOPBACK or ip in allowed:
                continue
            print(f"{f.name}: IPv4 address {m.group(0)}")
            hits += 1
        low = text.lower()
        for w in deny_words:
            if w in low:
                print(f"{f.name}: forbidden word {w!r}")
                hits += 1
    return 1 if hits else 0


# -------------------------------------------------------------------- gif

def probe_gif(path):
    """Return (duration seconds, width px) of the GIF via ffprobe."""
    def ff(*args):
        return subprocess.run(["ffprobe", "-v", "error", *args, str(path)],
                              capture_output=True, text=True, check=True).stdout.strip()
    duration = float(ff("-show_entries", "format=duration", "-of", "csv=p=0"))
    width = int(ff("-select_streams", "v:0", "-show_entries", "stream=width", "-of", "csv=p=0"))
    return duration, width


def cmd_gif(path):
    try:
        size = os.stat(path).st_size
        duration, width = probe_gif(path)
    except (OSError, subprocess.CalledProcessError, ValueError) as exc:
        _err(f"gif: cannot inspect {path}: {exc}")
        return 1
    problems = []
    if duration > MAX_DURATION_S:
        problems.append(f"duration {duration:.2f} s > {MAX_DURATION_S:.0f} s")
    if width > MAX_WIDTH_PX:
        problems.append(f"width {width} px > {MAX_WIDTH_PX} px")
    if size > MAX_SIZE_BYTES:
        problems.append(f"size {size} bytes > {MAX_SIZE_BYTES} bytes")
    if problems:
        _err("gif: " + "; ".join(problems))
        return 1
    print(f"duration={duration:.2f} width={width} size={size}")
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(prog="check_teaser.py")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("glimpse").add_argument("file")
    t = sub.add_parser("texts")
    t.add_argument("dir")
    t.add_argument("--allow-ip", action="append", default=[])
    t.add_argument("--deny", action="append", default=[])
    sub.add_parser("gif").add_argument("file")
    args = ap.parse_args(argv)
    if args.cmd == "glimpse":
        return cmd_glimpse(args.file)
    if args.cmd == "texts":
        return cmd_texts(args.dir, args.allow_ip, args.deny)
    return cmd_gif(args.file)


if __name__ == "__main__":
    sys.exit(main())
