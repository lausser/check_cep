"""Browsers in the image and the VNC screen (spec 034 FR-025 – FR-028, SC-007).

contracts/authoring-browser.md §3–§5: Google Chrome is a per-test opt-in
(`channel: 'chrome'`) whose version lands in test-meta.json `versions.chrome`;
Microsoft Edge is not installed; `--vnc` serves a 1920x1080 screen on which the
whole 1280x720 page is visible, for a check run and for exploration; headless
exploration and the check render the same pixels.

The VNC checks read the framebuffer with a minimal RFB client (stdlib
`socket`, raw encoding) and look for four coloured corner markers
(tests/fixtures/tc_vnc_corners/corners.html).
"""
import base64
import json
import re
import socket
import struct
import subprocess
import threading
import time
import zlib
from pathlib import Path

import pytest

from conftest import (CEP_AI_IMAGE, CEP_IMAGE, _ai_image_present, local_test_dir, requires_ai_image,
                      run_check_cep)

_FIXTURES = Path(__file__).parent.parent / "fixtures"
_VNC_PORT = 5900
_SCREEN = (1920, 1080)
_MARKER = 48                      # px, corners.html
_COLOURS = {"top-left": (255, 0, 0), "top-right": (0, 255, 0),
            "bottom-left": (0, 0, 255), "bottom-right": (255, 0, 255)}


# ---------------------------------------------------------------------------
# Minimal RFB client and PNG decoder (stdlib only)
# ---------------------------------------------------------------------------

def _recv(sock, size):
    data = b""
    while len(data) < size:
        chunk = sock.recv(size - len(data))
        if not chunk:
            raise ConnectionError("VNC server closed the connection")
        data += chunk
    return data


def _rfb_connect(port, deadline):
    """Connect and handshake (RFB 3.8, security None); return (sock, width, height)."""
    while True:
        try:
            sock = socket.create_connection(("127.0.0.1", port), timeout=10)
            version = _recv(sock, 12)
            break
        except (OSError, ConnectionError):
            if time.time() > deadline:
                raise
            time.sleep(0.5)
    assert version.startswith(b"RFB "), version
    sock.sendall(b"RFB 003.008\n")
    types = _recv(sock, _recv(sock, 1)[0])
    assert 1 in types, f"VNC server offers no 'None' security: {list(types)}"
    sock.sendall(b"\x01")
    assert struct.unpack(">I", _recv(sock, 4))[0] == 0, "VNC security handshake failed"
    sock.sendall(b"\x01")                              # ClientInit, shared
    width, height = struct.unpack(">HH", _recv(sock, 4))
    _recv(sock, 16)                                    # server pixel format
    _recv(sock, struct.unpack(">I", _recv(sock, 4))[0])  # desktop name
    # 32 bpp, depth 24, little endian, true colour, R<<16 | G<<8 | B
    sock.sendall(struct.pack(">BxxxBBBBHHHBBBxxx", 0, 32, 24, 0, 1, 255, 255, 255, 16, 8, 0))
    sock.sendall(struct.pack(">BxHi", 2, 1, 0))        # SetEncodings: raw
    return sock, width, height


def _rfb_frame(sock, width, height):
    """Request the whole screen; return a bytearray of BGRX pixels."""
    sock.sendall(struct.pack(">BBHHHH", 3, 0, 0, 0, width, height))
    frame = bytearray(width * height * 4)
    while True:
        kind = _recv(sock, 1)[0]
        if kind == 0:                                  # FramebufferUpdate
            _recv(sock, 1)
            for _ in range(struct.unpack(">H", _recv(sock, 2))[0]):
                x, y, w, h, enc = struct.unpack(">HHHHi", _recv(sock, 12))
                assert enc == 0, f"unexpected encoding {enc}"
                data = _recv(sock, w * h * 4)
                for row in range(h):
                    start = ((y + row) * width + x) * 4
                    frame[start:start + w * 4] = data[row * w * 4:(row + 1) * w * 4]
            return frame
        if kind == 1:                                  # SetColourMapEntries
            _, count = struct.unpack(">xHH", _recv(sock, 5))
            _recv(sock, count * 6)
        elif kind == 2:                                # Bell
            continue
        elif kind == 3:                                # ServerCutText
            _recv(sock, 3)
            _recv(sock, struct.unpack(">I", _recv(sock, 4))[0])
        else:
            raise AssertionError(f"unexpected RFB message {kind}")


def _markers_found(frame, width, height):
    """Names of the corner markers with at least 80 % of their pixels on screen."""
    counts = dict.fromkeys(_COLOURS, 0)
    wanted = {(b, g, r): name for name, (r, g, b) in _COLOURS.items()}
    for offset in range(0, width * height * 4, 4):
        name = wanted.get(tuple(frame[offset:offset + 3]))
        if name:
            counts[name] += 1
    return {name for name, count in counts.items() if count >= _MARKER * _MARKER * 0.8}


def _watch_vnc(port, timeout):
    """Poll the VNC screen until all four markers show; return (size, markers)."""
    deadline = time.time() + timeout
    sock, width, height = _rfb_connect(port, deadline)
    found = set()
    try:
        while time.time() < deadline:
            try:
                found = _markers_found(_rfb_frame(sock, width, height), width, height)
            except (OSError, ConnectionError):
                break                                  # the run ended: report what was seen
            if found == set(_COLOURS):
                break
            time.sleep(1)
    finally:
        sock.close()
    return (width, height), found


def _png_pixels(data):
    """Decode an 8-bit RGB/RGBA PNG to (width, height, raw rows)."""
    assert data[:8] == b"\x89PNG\r\n\x1a\n"
    pos, idat, header = 8, b"", None
    while pos < len(data):
        length, kind = struct.unpack(">I4s", data[pos:pos + 8])
        body = data[pos + 8:pos + 8 + length]
        if kind == b"IHDR":
            header = struct.unpack(">IIBBBBB", body)
        elif kind == b"IDAT":
            idat += body
        pos += 12 + length
    width, height, depth, colour = header[:4]
    assert depth == 8 and colour in (2, 6), header
    bpp = 3 if colour == 2 else 4
    raw, stride = zlib.decompress(idat), width * bpp
    rows, prev, i = [], bytearray(stride), 0
    for _ in range(height):
        kind, line = raw[i], bytearray(raw[i + 1:i + 1 + stride])
        i += 1 + stride
        for x in range(stride):
            a = line[x - bpp] if x >= bpp else 0
            b, c = prev[x], prev[x - bpp] if x >= bpp else 0
            if kind == 1:
                line[x] = (line[x] + a) & 255
            elif kind == 2:
                line[x] = (line[x] + b) & 255
            elif kind == 3:
                line[x] = (line[x] + (a + b) // 2) & 255
            elif kind == 4:
                p = a + b - c
                pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                line[x] = (line[x] + (a if pa <= pb and pa <= pc else b if pb <= pc else c)) & 255
        rows.append(bytes(line) if bpp == 3 else bytes(v for px in range(width) for v in line[px * 4:px * 4 + 3]))
        prev = line
    return width, height, b"".join(rows)


def _port_free(port):
    with socket.socket() as sock:
        return sock.connect_ex(("127.0.0.1", port)) != 0


needs_vnc_port = pytest.mark.skipif(not _port_free(_VNC_PORT),
                                    reason=f"127.0.0.1:{_VNC_PORT} is in use on this host")


def _image(image, script, timeout=120):
    proc = subprocess.run(["podman", "run", "--rm", "--entrypoint", "bash", image, "-lc", script],
                          capture_output=True, text=True, timeout=timeout)
    return proc.returncode, proc.stdout + proc.stderr


# ---------------------------------------------------------------------------
# Chrome opt-in and Edge removal
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("headed", [False, True], ids=["chrome-headless", "chrome-headed"])
def test_chrome_channel_passes_and_records_version(tmp_path, write_playwright_config,
                                                   container_cleanup, headed):
    test_dir = local_test_dir(tmp_path, "tc_channel_chrome", write_playwright_config)
    result_dir = tmp_path / "results"
    result_dir.mkdir(mode=0o777)
    container_cleanup.append(result_dir)
    output, code = run_check_cep(test_dir, result_dir, extra_args=["--vnc"] if headed else None,
                                 spectate=False)
    assert code == 0, output
    meta = json.loads((result_dir / "test-meta.json").read_text())
    assert re.fullmatch(r"\d+\.\d+\.\d+\.\d+", meta["versions"].get("chrome", "")), meta["versions"]


def test_msedge_channel_is_not_installed(tmp_path, write_playwright_config, container_cleanup):
    test_dir = local_test_dir(tmp_path, "tc_channel_msedge", write_playwright_config)
    result_dir = tmp_path / "results"
    result_dir.mkdir(mode=0o777)
    container_cleanup.append(result_dir)
    output, code = run_check_cep(test_dir, result_dir, spectate=False)
    steps = (result_dir / "steps.json").read_text() if (result_dir / "steps.json").exists() else ""
    assert code in (2, 3), output
    evidence = output + steps
    assert "msedge" in evidence, output
    assert re.search(r"is not found|not installed|npx playwright install msedge", evidence), output


@pytest.mark.parametrize("image", [CEP_IMAGE, CEP_AI_IMAGE], ids=["check", "ai"])
def test_opt_contents(image):
    if image == CEP_AI_IMAGE and not _ai_image_present():
        pytest.skip(f"AI image {CEP_AI_IMAGE!r} not present")
    rc, out = _image(image, "test -d /opt/microsoft && echo EDGE-PRESENT; "
                            "test -x /opt/google/chrome/chrome && echo CHROME-PRESENT")
    assert "EDGE-PRESENT" not in out, out
    assert "CHROME-PRESENT" in out, out


# ---------------------------------------------------------------------------
# VNC screen: the whole page is visible (SC-007, FR-027, FR-028)
# ---------------------------------------------------------------------------

@needs_vnc_port
def test_vnc_check_run_shows_whole_page(tmp_path, write_playwright_config, container_cleanup):
    test_dir = local_test_dir(tmp_path, "tc_vnc_corners", write_playwright_config)
    result_dir = tmp_path / "results"
    result_dir.mkdir(mode=0o777)
    container_cleanup.append(result_dir)
    outcome = {}

    def run():
        outcome["output"], outcome["code"] = run_check_cep(
            test_dir, result_dir, extra_args=["--vnc", "--timeout", "120"], spectate=False)

    runner = threading.Thread(target=run)
    runner.start()
    try:
        size, found = _watch_vnc(_VNC_PORT, timeout=90)
    finally:
        runner.join(timeout=200)
    assert outcome.get("code") == 0, outcome.get("output")
    assert size == _SCREEN
    assert found == set(_COLOURS), f"visible markers: {sorted(found)}"


@requires_ai_image
@needs_vnc_port
def test_vnc_exploration_shows_whole_page():
    page = (_FIXTURES / "tc_vnc_corners" / "corners.html").read_text()
    # The display comes from run.py itself (same geometry as --vnc); a fresh
    # headed playwright-cli daemon opens the page, then close stops it.
    script = (
        "mkdir -p /tmp/site && cat > /tmp/site/index.html && "
        "(cd /tmp/site && python3 -m http.server 8765 >/dev/null 2>&1 &) && "
        "cd /home/pwuser && python3 -c 'import run; run.start_virtual_display()' && export DISPLAY=:1 && "
        "PLAYWRIGHT_MCP_HEADLESS=false playwright-cli open http://127.0.0.1:8765/index.html >/dev/null && "
        "echo OPENED && sleep 25; playwright-cli close >/dev/null; sleep 1; "
        # close stops the browser and the daemon: none of their processes remain
        "ps -eo args | grep -c '^/usr/bin/node .*cliDaemon\\|^/ms-playwright/' | sed 's/^/LEFT=/'"
    )
    name = f"cep-vnc-explore-{int(time.time())}"
    proc = subprocess.Popen(
        ["podman", "run", "--rm", "-i", "--name", name, "--publish", f"127.0.0.1:{_VNC_PORT}:5900",
         "-e", "HEADED=1", "--entrypoint", "bash", CEP_AI_IMAGE, "-c", script],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    proc.stdin.write(page)
    proc.stdin.close()
    try:
        size, found = _watch_vnc(_VNC_PORT, timeout=60)
        out = proc.stdout.read()
        proc.wait(timeout=60)
    finally:
        if proc.poll() is None:
            subprocess.run(["podman", "kill", name], capture_output=True, timeout=30)
            proc.wait(timeout=30)
    assert size == _SCREEN
    assert found == set(_COLOURS), f"visible markers: {sorted(found)}"
    assert "OPENED" in out and "LEFT=0" in out, out


# ---------------------------------------------------------------------------
# Headless: exploration and check render the same pixels (§5 #3)
# ---------------------------------------------------------------------------

@requires_ai_image
def test_headless_screenshot_matches_check_run(tmp_path, write_playwright_config, container_cleanup):
    test_dir = local_test_dir(tmp_path, "tc_vnc_corners", write_playwright_config)
    result_dir = tmp_path / "results"
    result_dir.mkdir(mode=0o777)
    container_cleanup.append(result_dir)
    output, code = run_check_cep(test_dir, result_dir, spectate=False)
    assert code == 0, output
    check_png = next(result_dir.rglob("corners.png")).read_bytes()

    page = (_FIXTURES / "tc_vnc_corners" / "corners.html").read_text()
    proc = subprocess.run(
        ["podman", "run", "--rm", "-i", "--network", "none", "--entrypoint", "bash", CEP_AI_IMAGE, "-c",
         "mkdir -p /tmp/site && cat > /tmp/site/index.html && "
         "(cd /tmp/site && python3 -m http.server 8765 >/dev/null 2>&1 &) && sleep 1 && "
         "playwright-cli open http://127.0.0.1:8765/index.html >/dev/null && "
         "playwright-cli screenshot --filename=/tmp/cli.png >/dev/null && playwright-cli close >/dev/null && "
         "base64 -w0 /tmp/cli.png"],
        input=page, capture_output=True, text=True, timeout=120)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    cli_png = base64.b64decode(proc.stdout.strip().splitlines()[-1])
    check_pixels, cli_pixels = _png_pixels(check_png), _png_pixels(cli_png)
    assert check_pixels[:2] == cli_pixels[:2] == (1280, 720)
    assert check_pixels[2] == cli_pixels[2], "headless screenshots differ (tolerance 0)"
