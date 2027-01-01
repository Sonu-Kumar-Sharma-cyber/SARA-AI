"""Single-instance protection with Windows named mutex and local IPC focus signal."""
from __future__ import annotations

import json
import os
import socket
import sys
import tempfile
import threading
from pathlib import Path
from typing import Callable

from .logging import get_logger

MUTEX_NAME = r"Global\SARA_Desktop_Agent_Mutex"
ERROR_ALREADY_EXISTS = 183
logger = get_logger("sara.single_instance")


def _pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return False


class SingleInstanceManager:
    """Guarantees only one primary SARA instance runs and focuses the existing one on re-launch."""

    def __init__(
        self,
        mutex_name: str = MUTEX_NAME,
        state_dir: Path | None = None,
        on_focus: Callable[[dict], None] | None = None,
    ) -> None:
        self.mutex_name = mutex_name
        self.state_dir = state_dir or Path(tempfile.gettempdir()) / "sara_runtime"
        self.state_dir.mkdir(parents=True, exist_ok=True)
        self.lock_file = self.state_dir / "sara_instance.json"
        self._on_focus = on_focus
        self._mutex_handle: int | None = None
        self._ipc_server: socket.socket | None = None
        self._ipc_thread: threading.Thread | None = None
        self._stop_event = threading.Event()
        self._acquired = False
        self.ipc_port: int | None = None

    @property
    def is_primary(self) -> bool:
        return self._acquired

    def acquire(self) -> bool:
        """Attempt to become primary instance. Returns False if a healthy primary already exists."""
        if sys.platform == "win32":
            acquired = self._acquire_win32_mutex()
            if not acquired:
                if self._try_signal_existing({"action": "focus"}):
                    return False
                # Stale lock recovery if IPC is dead and recorded PID is gone
                if self._is_recorded_pid_alive():
                    return False
                logger.warning("Detected stale SARA instance metadata; recovering primary lock.")
        else:
            if not self._acquire_posix_lock():
                if self._try_signal_existing({"action": "focus"}):
                    return False
                if self._is_recorded_pid_alive():
                    return False
                logger.warning("Recovering stale SARA lock file.")
                self.lock_file.unlink(missing_ok=True)
                if not self._acquire_posix_lock():
                    return False

        self._acquired = True
        self._start_ipc_server()
        self._write_metadata()
        return True

    def _acquire_win32_mutex(self) -> bool:
        import ctypes
        kernel32 = ctypes.windll.kernel32
        handle = kernel32.CreateMutexW(None, False, self.mutex_name)
        last_err = kernel32.GetLastError()
        if not handle:
            return False
        if last_err == ERROR_ALREADY_EXISTS:
            kernel32.CloseHandle(handle)
            return False
        self._mutex_handle = int(handle)
        return True

    def _acquire_posix_lock(self) -> bool:
        try:
            fd = os.open(str(self.lock_file), os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
            os.write(fd, json.dumps({"pid": os.getpid(), "port": 0}).encode("utf-8"))
            os.close(fd)
            return True
        except FileExistsError:
            return False

    def _read_metadata(self) -> dict:
        try:
            return json.loads(self.lock_file.read_text(encoding="utf-8"))
        except Exception:
            return {}

    def _write_metadata(self) -> None:
        payload = {"pid": os.getpid(), "port": self.ipc_port or 0, "mutex": self.mutex_name}
        self.lock_file.write_text(json.dumps(payload), encoding="utf-8")

    def _is_recorded_pid_alive(self) -> bool:
        meta = self._read_metadata()
        return _pid_alive(int(meta.get("pid", 0)))

    def _start_ipc_server(self) -> None:
        srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        srv.bind(("127.0.0.1", 0))
        srv.listen(4)
        srv.settimeout(0.2)
        self.ipc_port = srv.getsockname()[1]
        self._ipc_server = srv
        self._stop_event.clear()

        def _serve() -> None:
            while not self._stop_event.is_set():
                try:
                    conn, _ = srv.accept()
                except socket.timeout:
                    continue
                except OSError:
                    break
                with conn:
                    try:
                        raw = conn.recv(4096)
                        msg = json.loads(raw.decode("utf-8")) if raw else {"action": "focus"}
                        conn.sendall(b'{"status":"ok"}')
                        if self._on_focus:
                            self._on_focus(msg)
                    except Exception as exc:
                        logger.debug("IPC handler error: %s", exc)

        self._ipc_thread = threading.Thread(target=_serve, name="sara-ipc", daemon=True)
        self._ipc_thread.start()

    def _try_signal_existing(self, payload: dict) -> bool:
        meta = self._read_metadata()
        port = int(meta.get("port", 0))
        if port <= 0:
            return False
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.5) as sock:
                sock.sendall(json.dumps(payload).encode("utf-8"))
                resp = sock.recv(1024)
                return b'"ok"' in resp
        except OSError:
            return False

    def release(self) -> None:
        """Release IPC server, lock metadata, and Windows named mutex cleanly."""
        self._stop_event.set()
        if self._ipc_server:
            try:
                self._ipc_server.close()
            except OSError:
                pass
            self._ipc_server = None
        if self._ipc_thread and self._ipc_thread.is_alive():
            self._ipc_thread.join(timeout=0.5)
        self._ipc_thread = None

        if self._acquired:
            try:
                meta = self._read_metadata()
                if meta.get("pid") == os.getpid():
                    self.lock_file.unlink(missing_ok=True)
            except OSError:
                pass

        if sys.platform == "win32" and self._mutex_handle:
            try:
                import ctypes
                ctypes.windll.kernel32.CloseHandle(self._mutex_handle)
            except Exception:
                pass
            self._mutex_handle = None

        self._acquired = False
