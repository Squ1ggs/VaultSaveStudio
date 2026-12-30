"""Launch and talk to the Xbox app package broker over a named pipe (Windows only)."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import uuid
from pathlib import Path
from typing import Any

from xsave_bridge.paths import broker_scripts_dir, broker_sessions_root

CREATE_NO_WINDOW = 0x08000000
PIPE_RE = re.compile(r"^XSaveBridge-[0-9a-f]{32}$")


def broker_supported() -> bool:
    return os.name == "nt"


class BrokerError(RuntimeError):
    pass


class WindowsBroker:
    """Named-pipe client for the PowerShell broker running inside Microsoft.GamingApp."""

    def __init__(
        self,
        *,
        pipe_name: str,
        process: subprocess.Popen[Any],
        session_dir: Path,
        ready: dict[str, Any] | None = None,
    ) -> None:
        self.pipe_name = pipe_name
        self.process = process
        self.session_dir = session_dir
        self.ready = dict(ready or {})
        self._lock = threading.Lock()
        self._closed = False
        # Keep one named-pipe handle for the broker lifetime — open/close per
        # command races Disconnect and surfaces as "WriteFile to broker pipe failed".
        self._pipe_handle: int | None = None

    @property
    def closed(self) -> bool:
        return self._closed

    @property
    def broker_pid(self) -> int | None:
        pid = self.ready.get("pid")
        if isinstance(pid, int) and pid > 0:
            return pid
        if isinstance(pid, str) and pid.isdigit():
            value = int(pid)
            return value if value > 0 else None
        return None

    @property
    def alive(self) -> bool:
        """True while the *in-package* broker is up (not the outer launcher)."""
        if self._closed:
            return False
        pid = self.broker_pid
        if pid is not None:
            return _windows_pid_alive(pid)
        # Fallback before ready.json records pid, or if pid missing.
        if _named_pipe_exists(self.pipe_name):
            return True
        return self.process.poll() is None

    @property
    def xuid(self) -> str | None:
        value = self.ready.get("xuid")
        return str(value) if value else None

    @property
    def gamertag(self) -> str | None:
        value = self.ready.get("gamertag")
        return str(value) if value else None

    @classmethod
    def start(
        cls,
        metadata: dict[str, Any] | None = None,
        *,
        on_progress: Any | None = None,
    ) -> "WindowsBroker":
        if not broker_supported():
            raise BrokerError("Windows Xbox app broker is only available on Windows")

        scripts = broker_scripts_dir()
        launcher = scripts / "launch_broker.ps1"
        if not launcher.is_file():
            raise BrokerError(f"Missing broker launcher: {launcher}")

        # Drop orphaned in-package brokers from prior runs (blocks SignIn).
        _reap_stale_broker_processes()

        session_id = uuid.uuid4().hex
        session_dir = broker_sessions_root() / session_id
        session_dir.mkdir(parents=True, exist_ok=True)
        meta_path = session_dir / "metadata.json"
        ready_path = session_dir / "ready.json"
        meta_path.write_text(json.dumps(metadata or {}, indent=2), encoding="utf-8")

        pipe_name = f"XSaveBridge-{session_id}"
        if not PIPE_RE.fullmatch(pipe_name):
            raise BrokerError("Invalid pipe name")

        if on_progress:
            try:
                on_progress("launch_broker")
            except Exception:
                pass

        ps = _powershell_exe()
        cmd = [
            ps,
            "-NoProfile",
            "-NonInteractive",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            str(launcher),
            "-Metadata",
            str(meta_path),
            "-Output",
            str(ready_path),
            "-PipeName",
            pipe_name,
        ]
        # DEVNULL for stderr — PIPE without draining can deadlock the launcher.
        kwargs: dict[str, Any] = {
            "stdout": subprocess.DEVNULL,
            "stderr": subprocess.DEVNULL,
        }
        if sys.platform == "win32":
            kwargs["creationflags"] = CREATE_NO_WINDOW
        process = subprocess.Popen(cmd, **kwargs)

        # launch_broker.ps1 calls Invoke-CommandInDesktopPackage then may exit 0 while
        # storage_broker.ps1 continues inside Microsoft.GamingApp. Wait on ready.json,
        # not on the outer launcher process staying alive.
        deadline = time.monotonic() + 75
        launcher_exit: int | None = None
        last_stage = ""
        while time.monotonic() < deadline:
            if ready_path.is_file():
                ready = _read_ready_json(ready_path)
                stage = str(ready.get("stage") or "")
                if stage and stage != last_stage:
                    last_stage = stage
                    if on_progress:
                        try:
                            on_progress(stage)
                        except Exception:
                            pass
                if ready.get("ok") or ready.get("ready"):
                    broker = cls(
                        pipe_name=pipe_name,
                        process=process,
                        session_dir=session_dir,
                        ready=ready,
                    )
                    # Claim the named pipe so the broker leaves WaitForConnection.
                    try:
                        broker.exchange({"command": "ping"}, timeout=15)
                    except Exception:
                        pass
                    return broker
                if ready.get("launcherError") or ready.get("error"):
                    try:
                        process.kill()
                    except Exception:
                        pass
                    raise BrokerError(
                        str(
                            ready.get("launcherError")
                            or ready.get("error")
                            or "Xbox app broker failed to start"
                        )
                    )
            code = process.poll()
            if code is not None and launcher_exit is None:
                launcher_exit = code
                # Non-zero launcher exit without a ready.json error is fatal.
                if code != 0:
                    raise BrokerError(
                        f"Xbox app launcher failed (exit {code}). "
                        "Open the Xbox app, sign in, then retry."
                    )
            time.sleep(0.25)

        try:
            process.kill()
        except Exception:
            pass
        hint = last_stage
        if ready_path.is_file():
            try:
                partial = _read_ready_json(ready_path)
                hint = str(partial.get("error") or partial.get("stage") or hint)
            except Exception:
                pass
        raise BrokerError(
            "Timed out waiting for the Xbox app broker. "
            "Open the Xbox app, sign in, then retry."
            + (f" ({hint})" if hint else "")
        )

    def exchange(self, command: dict[str, Any], *, timeout: float = 120.0) -> dict[str, Any]:
        if self._closed or not self.alive:
            self._closed = True
            raise BrokerError("Broker is closed")
        with self._lock:
            try:
                self._ensure_pipe_locked(timeout=min(timeout, 45.0))
                assert self._pipe_handle is not None
                return _pipe_transact(self._pipe_handle, command)
            except BrokerError:
                self._close_pipe_handle_locked()
                if not self.alive:
                    self._closed = True
                    raise
                # One reconnect — broker accept loop should be waiting again.
                try:
                    self._ensure_pipe_locked(timeout=min(timeout, 45.0))
                    assert self._pipe_handle is not None
                    return _pipe_transact(self._pipe_handle, command)
                except BrokerError:
                    self._close_pipe_handle_locked()
                    self._closed = True
                    raise

    def _ensure_pipe_locked(self, *, timeout: float) -> None:
        if self._pipe_handle is not None:
            return
        self._pipe_handle = _pipe_connect(self.pipe_name, timeout=timeout)

    def _close_pipe_handle_locked(self) -> None:
        handle = self._pipe_handle
        self._pipe_handle = None
        if handle is not None:
            _pipe_close(handle)

    def close(self) -> None:
        if self._closed:
            return
        try:
            if self.alive:
                with self._lock:
                    try:
                        self._ensure_pipe_locked(timeout=5.0)
                        if self._pipe_handle is not None:
                            _pipe_transact(self._pipe_handle, {"command": "quit"})
                    except Exception:
                        pass
                    self._close_pipe_handle_locked()
        except Exception:
            pass
        self._closed = True
        pid = self.broker_pid
        if pid is not None:
            _kill_pid(pid)
        try:
            if self.process.poll() is None:
                self.process.terminate()
                self.process.wait(timeout=5)
        except Exception:
            try:
                self.process.kill()
            except Exception:
                pass
        shutil.rmtree(self.session_dir, ignore_errors=True)


class _MockProcess:
    def poll(self) -> int | None:
        return None


def try_open_xbox_app() -> bool:
    """Best-effort: focus/launch the Xbox PC app so the user can sign in."""
    if not broker_supported():
        return False
    try:
        ps = _powershell_exe()
        # Prefer the packaged Xbox app; fall back to ms-gamingoverlay protocol.
        script = (
            "$pkg = Get-AppxPackage -Name Microsoft.GamingApp -ErrorAction SilentlyContinue; "
            "if ($pkg) { "
            "  Start-Process 'shell:AppsFolder\\Microsoft.GamingApp_8wekyb3d8bbwe!Microsoft.Xbox.App' "
            "-ErrorAction SilentlyContinue; exit 0 "
            "} "
            "Start-Process 'ms-gamingoverlay:' -ErrorAction SilentlyContinue"
        )
        subprocess.Popen(
            [ps, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", script],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=CREATE_NO_WINDOW if sys.platform == "win32" else 0,
        )
        return True
    except Exception:
        return False


class MockBroker:
    """In-memory broker for Linux CI / unit tests."""

    def __init__(self, *, xuid: str = "12345", gamertag: str = "Tester") -> None:
        self.calls: list[dict[str, Any]] = []
        self.handlers: dict[str, Any] = {}
        self.ready = {
            "ok": True,
            "ready": True,
            "xuid": xuid,
            "gamertag": gamertag,
            "mode": "discovery",
            "scid": "00000000-0000-0000-0000-000000000000",
        }
        self._closed = False
        self.process = _MockProcess()

    @property
    def closed(self) -> bool:
        return self._closed

    @property
    def alive(self) -> bool:
        return not self._closed

    @property
    def xuid(self) -> str | None:
        return str(self.ready.get("xuid") or "") or None

    @property
    def gamertag(self) -> str | None:
        return str(self.ready.get("gamertag") or "") or None

    def exchange(self, command: dict[str, Any], *, timeout: float = 120.0) -> dict[str, Any]:
        _ = timeout
        self.calls.append(command)
        if command.get("command") == "quit":
            return {"ok": True}
        if command.get("command") in {"ping", "noop"}:
            return {"ok": True, "pong": True}
        if command.get("command") == "http":
            url = str(command.get("url") or "")
            method = str(command.get("method") or "GET").upper()
            key = f"{method} {url}"
            if key in self.handlers:
                return self.handlers[key](command)
            # Default success for commit/update in tests
            return {
                "status": 200,
                "headers": {"content-type": "application/json"},
                "body_base64": "",
            }
        return {"ok": True}

    def close(self) -> None:
        self._closed = True


def _read_ready_json(path: Path) -> dict[str, Any]:
    """Load ready.json; tolerate PowerShell UTF-8 BOM."""
    try:
        text = path.read_text(encoding="utf-8-sig")
    except OSError:
        return {}
    try:
        data = json.loads(text)
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}


def _windows_pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    if sys.platform != "win32":
        return True
    import ctypes

    process_query_limited = 0x1000
    still_active = 259
    handle = ctypes.windll.kernel32.OpenProcess(process_query_limited, False, pid)
    if not handle:
        return False
    try:
        code = ctypes.c_ulong()
        if not ctypes.windll.kernel32.GetExitCodeProcess(handle, ctypes.byref(code)):
            return False
        return int(code.value) == still_active
    finally:
        ctypes.windll.kernel32.CloseHandle(handle)


def _kill_pid(pid: int) -> None:
    if pid <= 0 or sys.platform != "win32":
        return
    try:
        subprocess.run(
            ["taskkill", "/PID", str(pid), "/F", "/T"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=CREATE_NO_WINDOW,
            timeout=8,
            check=False,
        )
    except Exception:
        pass


def _named_pipe_exists(pipe_name: str) -> bool:
    if sys.platform != "win32" or not pipe_name:
        return False
    try:
        return os.path.exists(rf"\\.\pipe\{pipe_name}")
    except Exception:
        return False


def _reap_stale_broker_processes() -> None:
    """Kill leftover storage_broker.ps1 processes that block Xbox silent sign-in."""
    if sys.platform != "win32":
        return

    # Prefer PIDs recorded in prior ready.json files.
    pids: set[int] = set()
    try:
        root = broker_sessions_root()
        if root.is_dir():
            for ready_path in root.glob("*/ready.json"):
                data = _read_ready_json(ready_path)
                if not data:
                    continue
                pid = data.get("pid")
                if isinstance(pid, int) and pid > 0:
                    pids.add(pid)
                elif isinstance(pid, str) and pid.isdigit():
                    pids.add(int(pid))
    except Exception:
        pass

    for pid in pids:
        try:
            subprocess.run(
                ["taskkill", "/PID", str(pid), "/F", "/T"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=CREATE_NO_WINDOW,
                timeout=8,
                check=False,
            )
        except Exception:
            pass

    # Sweep any PowerShell still running storage_broker.ps1 / launch_broker.ps1.
    try:
        script = (
            "$needles = @('storage_broker.ps1','launch_broker.ps1','XSaveBridge-'); "
            "Get-CimInstance Win32_Process -ErrorAction SilentlyContinue | "
            "Where-Object { "
            "  $cl = [string]$_.CommandLine; "
            "  $_.Name -match 'powershell' -and $cl -and "
            "  ($needles | Where-Object { $cl -like ('*' + $_ + '*') }).Count -gt 0 "
            "} | ForEach-Object { "
            "  try { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue } catch {} "
            "}"
        )
        subprocess.run(
            [
                _powershell_exe(),
                "-NoProfile",
                "-NonInteractive",
                "-ExecutionPolicy",
                "Bypass",
                "-Command",
                script,
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=CREATE_NO_WINDOW,
            timeout=20,
            check=False,
        )
    except Exception:
        pass


def _powershell_exe() -> str:
    root = Path(os.environ.get("SystemRoot") or r"C:\Windows")
    candidates = [
        root / "Sysnative" / "WindowsPowerShell" / "v1.0" / "powershell.exe",
        root / "System32" / "WindowsPowerShell" / "v1.0" / "powershell.exe",
    ]
    for path in candidates:
        if path.is_file():
            return str(path)
    found = shutil.which("powershell") or shutil.which("powershell.exe")
    if found:
        return found
    raise BrokerError("powershell.exe not found")


def _pipe_connect(pipe_name: str, *, timeout: float) -> int:
    if sys.platform != "win32":
        raise BrokerError("Named pipes require Windows")

    import ctypes
    from ctypes import wintypes

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    generic_read = 0x80000000
    generic_write = 0x40000000
    open_existing = 3
    invalid = ctypes.c_void_p(-1).value
    # Must match storage_broker.ps1 PipeTransmissionMode.Byte
    pipe_readmode_byte = 0x00000000

    path = rf"\\.\pipe\{pipe_name}"
    deadline = time.monotonic() + timeout
    handle = None
    while True:
        handle = kernel32.CreateFileW(
            path,
            generic_read | generic_write,
            0,
            None,
            open_existing,
            0,
            None,
        )
        if handle != invalid:
            break
        if time.monotonic() >= deadline:
            err = ctypes.get_last_error()
            raise BrokerError(f"Could not open broker pipe {pipe_name} (winerr={err})")
        time.sleep(0.1)

    mode = wintypes.DWORD(pipe_readmode_byte)
    kernel32.SetNamedPipeHandleState(handle, ctypes.byref(mode), None, None)
    return int(handle)


def _pipe_close(handle: int) -> None:
    if sys.platform != "win32" or not handle:
        return
    import ctypes

    try:
        ctypes.WinDLL("kernel32", use_last_error=True).CloseHandle(handle)
    except Exception:
        pass


def _pipe_transact(handle: int, command: dict[str, Any]) -> dict[str, Any]:
    if sys.platform != "win32":
        raise BrokerError("Named pipes require Windows")

    import ctypes
    from ctypes import wintypes

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    payload = (json.dumps(command) + "\n").encode("utf-8")
    written = wintypes.DWORD(0)
    if not kernel32.WriteFile(handle, payload, len(payload), ctypes.byref(written), None):
        err = ctypes.get_last_error()
        raise BrokerError(f"WriteFile to broker pipe failed (winerr={err})")

    chunks: list[bytes] = []
    buf = ctypes.create_string_buffer(65536)
    read = wintypes.DWORD(0)
    while True:
        ok = kernel32.ReadFile(handle, buf, len(buf), ctypes.byref(read), None)
        if not ok and not read.value:
            err = ctypes.get_last_error()
            raise BrokerError(f"ReadFile from broker pipe failed (winerr={err})")
        chunks.append(buf.raw[: read.value])
        if read.value < len(buf):
            break
    raw = b"".join(chunks).decode("utf-8").strip()
    if not raw:
        raise BrokerError("Empty broker response")
    # Broker may emit multiple JSON lines if a prior response was buffered; take last.
    line = raw.splitlines()[-1]
    try:
        return json.loads(line)
    except ValueError as exc:
        raise BrokerError(f"Invalid broker JSON: {exc}") from exc


def _pipe_exchange(pipe_name: str, command: dict[str, Any], *, timeout: float) -> dict[str, Any]:
    """One-shot connect/transact/close (tests / rare call sites)."""
    handle = _pipe_connect(pipe_name, timeout=timeout)
    try:
        return _pipe_transact(handle, command)
    finally:
        _pipe_close(handle)
