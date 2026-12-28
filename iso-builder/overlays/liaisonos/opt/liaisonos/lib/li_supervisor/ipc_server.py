"""
IPCServer: Unix domain socket server for dashboard/CLI communication.

Listens on /run/user/$UID/li-supervisor.sock
Protocol: newline-delimited JSON request/response. Connections are persistent —
clients may send multiple commands on one socket, and the server pushes status
broadcasts to all connected clients whenever the mode/process state changes.
Broadcasts carry an "_event": "status" marker so request/response code paths
can ignore unsolicited pushes.

Commands:
  {"cmd": "status"}                          -> current mode + process states
  {"cmd": "start-mode", "mode": "<mode-id>"} -> start a mode
  {"cmd": "stop"}                            -> stop current mode
  {"cmd": "health"}                          -> detailed health check results
  {"cmd": "list-modes"}                      -> available mode configs
"""

import json
import logging
import os
import socket
import threading

log = logging.getLogger("li-supervisor.ipc")

SOCKET_DIR = f"/run/user/{os.getuid()}"
SOCKET_PATH = os.path.join(SOCKET_DIR, "li-supervisor.sock")
BUFFER_SIZE = 8192


class IPCServer:
    """Unix domain socket server for li-supervisor IPC."""

    def __init__(self, mode_engine, health_monitor):
        self._engine = mode_engine
        self._health = health_monitor
        self._socket = None
        self._thread = None
        self._stop_event = threading.Event()
        # Active connections: {conn_id: {"sock": socket, "lock": Lock}}
        self._conns = {}
        self._conns_lock = threading.Lock()
        self._next_conn_id = 0

    @property
    def socket_path(self):
        return SOCKET_PATH

    def start(self):
        """Start the IPC server thread."""
        if os.path.exists(SOCKET_PATH):
            os.unlink(SOCKET_PATH)

        self._socket = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self._socket.bind(SOCKET_PATH)
        os.chmod(SOCKET_PATH, 0o600)
        self._socket.listen(8)
        self._socket.settimeout(1.0)

        self._stop_event.clear()
        self._thread = threading.Thread(target=self._accept_loop, daemon=True)
        self._thread.start()
        log.info("IPC server listening on %s", SOCKET_PATH)

    def stop(self):
        self._stop_event.set()
        if self._socket:
            try:
                self._socket.close()
            except OSError:
                pass
        # Close active connections so handler threads exit
        with self._conns_lock:
            entries = list(self._conns.values())
            self._conns.clear()
        for entry in entries:
            try:
                entry["sock"].close()
            except OSError:
                pass
        if self._thread:
            self._thread.join(timeout=3)
        if os.path.exists(SOCKET_PATH):
            os.unlink(SOCKET_PATH)
        log.info("IPC server stopped")

    def broadcast_status(self):
        """Push current status JSON to all connected clients.

        Each write is guarded by the connection's own lock so a broadcast
        can't interleave with a command response on the same socket.
        """
        try:
            payload = self._cmd_status()
            payload["_event"] = "status"
        except Exception:
            log.exception("broadcast_status: failed to build status")
            return
        line = json.dumps(payload).encode() + b"\n"
        with self._conns_lock:
            entries = list(self._conns.items())
        dead = []
        for conn_id, entry in entries:
            try:
                with entry["lock"]:
                    entry["sock"].sendall(line)
            except (BrokenPipeError, ConnectionResetError, OSError):
                dead.append(conn_id)
        if dead:
            with self._conns_lock:
                for conn_id in dead:
                    entry = self._conns.pop(conn_id, None)
                    if entry:
                        try:
                            entry["sock"].close()
                        except OSError:
                            pass

    def _accept_loop(self):
        while not self._stop_event.is_set():
            try:
                conn, _ = self._socket.accept()
                t = threading.Thread(target=self._handle_conn, args=(conn,),
                                     daemon=True)
                t.start()
            except socket.timeout:
                continue
            except OSError:
                if not self._stop_event.is_set():
                    log.error("IPC accept error")
                break

    def _register_conn(self, conn):
        with self._conns_lock:
            conn_id = self._next_conn_id
            self._next_conn_id += 1
            self._conns[conn_id] = {"sock": conn, "lock": threading.Lock()}
        return conn_id

    def _unregister_conn(self, conn_id):
        with self._conns_lock:
            entry = self._conns.pop(conn_id, None)
        if entry:
            try:
                entry["sock"].close()
            except OSError:
                pass

    def _handle_conn(self, conn):
        """Persistent per-connection loop: read newline-delimited JSON
        commands until the client disconnects."""
        conn_id = self._register_conn(conn)
        buf = b""
        try:
            conn.settimeout(None)
            while not self._stop_event.is_set():
                try:
                    chunk = conn.recv(BUFFER_SIZE)
                except (ConnectionResetError, OSError):
                    break
                if not chunk:
                    break
                buf += chunk
                while b"\n" in buf:
                    line, buf = buf.split(b"\n", 1)
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        request = json.loads(line.decode("utf-8"))
                    except (json.JSONDecodeError, UnicodeDecodeError):
                        self._send_line(conn_id,
                                        {"status": "error",
                                         "message": "Invalid JSON"})
                        continue
                    try:
                        response = self._dispatch(request)
                    except Exception:
                        log.exception("Unhandled error in command: %s",
                                      request.get("cmd", "?"))
                        response = {"status": "error",
                                    "message": "Internal supervisor error "
                                               "(check log)"}
                    self._send_line(conn_id, response)
        finally:
            self._unregister_conn(conn_id)

    def _send_line(self, conn_id, payload):
        with self._conns_lock:
            entry = self._conns.get(conn_id)
        if not entry:
            return
        data = json.dumps(payload).encode() + b"\n"
        try:
            with entry["lock"]:
                entry["sock"].sendall(data)
        except (BrokenPipeError, ConnectionResetError, OSError):
            self._unregister_conn(conn_id)

    def _dispatch(self, request):
        cmd = request.get("cmd", "")
        if isinstance(request.get("mode"), str):   # renamed modes: accept old ids
            from .mode_engine import canonical_mode_id
            request["mode"] = canonical_mode_id(request["mode"])
        if cmd == "status":
            return self._cmd_status()
        elif cmd == "start-mode":
            return self._cmd_start_mode(request)
        elif cmd == "stop":
            return self._cmd_stop()
        elif cmd == "health":
            return self._cmd_health()
        elif cmd == "list-modes":
            return self._cmd_list_modes()
        elif cmd == "ignore-exit":
            return self._cmd_ignore_exit(request)
        elif cmd == "resolve-rig":
            return self._cmd_resolve_rig(request)
        elif cmd == "start-pool":
            return self._cmd_start_pool(request)
        elif cmd == "stop-pool":
            return self._cmd_stop_pool(request)
        elif cmd == "pool-status":
            return self._cmd_pool_status()
        elif cmd == "pool-resolve":
            return self._cmd_pool_resolve(request)
        else:
            return {"status": "error", "message": f"Unknown command: {cmd}"}

    # ---- multi-rig pool engine (additive; does not touch mode_engine) ----
    def _pool(self):
        if getattr(self, "_pool_engine", None) is None:
            from .pool_engine import PoolEngine
            self._pool_engine = PoolEngine(self._engine)
        return self._pool_engine

    def _cmd_start_pool(self, request):
        mode = request.get("mode", ""); rig = request.get("rig", "")
        if not mode or not rig:
            return {"status": "error", "message": "need 'mode' and 'rig'", "pool": {}}
        ok, msg = self._pool().start(mode, rig, request.get("modem") or None,
                                     request.get("mission") or None)
        return {"status": "ok" if ok else "error", "message": msg,
                "pool": self._pool().status()}

    def _cmd_stop_pool(self, request):
        rig = request.get("rig", "")
        if not rig:
            return {"status": "error", "message": "need 'rig'", "pool": {}}
        ok, msg = self._pool().stop(rig)
        return {"status": "ok" if ok else "error", "message": msg,
                "pool": self._pool().status()}

    def _cmd_pool_status(self):
        return {"status": "ok", "pool": self._pool().status()}

    def _cmd_pool_resolve(self, request):
        mode = request.get("mode", "")
        if not mode:
            return {"status": "error", "message": "need 'mode'", "pool": {}}
        return {"status": "ok", "resolve": self._pool().resolve(mode, request.get("modem") or None)}

    def _cmd_resolve_rig(self, request):
        """Mode-first rig resolve for the pool (multi-rig). The dashboard calls
        this when the operator picks a mode, then acts on auto/needs_pick/
        none_free before start-mode."""
        mode_id = request.get("mode", "")
        if not mode_id:
            return {"status": "error", "message": "No mode specified"}
        return {"status": "ok",
                "resolve": self._engine.resolve_rigs_for_mode(mode_id)}

    def _cmd_ignore_exit(self, request):
        """Flip ignore_exit=True on a running process so its next exit
        is treated as 'expected' and does NOT cascade-stop the mode.

        Used by client apps that want to gracefully hand off (e.g.
        QtPatWinlink's 'Open in Browser' safety-net — close itself but
        keep pat-http and the modem running).
        """
        name = request.get("process", "")
        if not name:
            return {"status": "error", "message": "No process specified"}
        proc = self._engine._pm.processes.get(name)
        if not proc:
            return {"status": "error",
                    "message": f"Process '{name}' not found"}
        proc.ignore_exit = True
        log.info("Process %s marked ignore_exit (next exit will not cascade)",
                 name)
        return {"status": "ok",
                "message": f"{name} ignore_exit set"}

    def _cmd_status(self):
        pm = self._engine._pm
        processes = [p.to_dict() for p in pm.processes.values()]
        mode_name = None
        config = self._engine.mode_config
        if config:
            names = config.get("name", {})
            mode_name = names.get("en", self._engine.current_mode)
        return {
            "status": "ok",
            "mode": self._engine.current_mode,
            "mode_name": mode_name,
            # Internal-state flags so callers can wait for a TRUE idle
            # (mode cleared AND teardown / start truly finished). Without
            # these, a caller that races stop's Phase-2 sees mode=None
            # while _stopping is still True and gets "Mode '?'" on the
            # next start-mode.
            "stopping":          self._engine._stopping,
            "start_in_progress": self._engine._start_in_progress,
            "processes": processes,
        }

    def _cmd_start_mode(self, request):
        mode_id = request.get("mode", "")
        if not mode_id:
            return {"status": "error", "message": "No mode specified"}
        params = request.get("params", {})
        # The single-radio start is closed for every mode the rig pool runs
        # (all of them today): a mode starts on a radio the operator bound,
        # enabled and connected, through start-pool. Starting "on whatever
        # /dev/et-cat is" ignored a disabled radio and could key the wrong one.
        try:
            _pooled = self._pool()._poolable(mode_id)
        except Exception:
            _pooled = False
        if _pooled:
            msg = ("'%s' was not started: no radio is available for it. In Radio "
                   "Config, bind a radio, switch it on and connect it - then start "
                   "the mode from the dashboard." % mode_id)
            log.warning("start-mode refused (pool mode, no radio): %s", mode_id)
            try:
                self._engine._notify_user(msg)
            except Exception:
                pass
            return {"status": "error", "message": msg,
                    "mode": self._engine.current_mode}
        ok, msg = self._engine.start_mode(mode_id, params=params)
        return {
            "status": "ok" if ok else "error",
            "message": msg,
            "mode": self._engine.current_mode,
        }

    def _cmd_stop(self):
        ok, msg = self._engine.stop()
        # STOP also tears down every pooled rig (the dashboard STOP button
        # covers pool modes that have no app window to close, e.g. standalone
        # Mercury / headless TNCs).
        try:
            n = self._pool().stop_all()
            if n:
                msg = (msg + "; " if msg else "") + "%d pool rig(s) freed" % n
        except Exception as e:
            log.warning("stop: pool stop_all failed: %s", e)
        return {"status": "ok" if ok else "error", "message": msg}

    def _cmd_health(self):
        results = self._health.check_now()
        return {
            "status": "ok",
            "mode": self._engine.current_mode,
            "health": results,
        }

    def _cmd_list_modes(self):
        modes = self._engine.list_modes()
        radio_bands = self._engine.get_active_radio_bands()
        details = []
        for mode_id in modes:
            config = self._engine.load_mode(mode_id)
            if config:
                # Band is advisory, not a filter -- never hide a mode from the
                # menu over the active radio's bands[]. The operator decides.
                details.append({
                    "id": mode_id,
                    "name": config.get("name", {}),
                    "category": config.get("category", ""),
                })
        return {"status": "ok", "modes": details}
