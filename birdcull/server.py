"""Local review page: http://127.0.0.1:<port>/ (only listens on localhost)."""
import json
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote

from .core import _load_json, _save_json, apply_moves, counts, move_plan, moved_dir, regroup, summary, undo
from .files import NONBIRD_DIR, RAW_EXT, TRASH_DIR

PAGE = Path(__file__).with_name("review.html")


def serve(root: Path, cache: Path, port=8765, open_browser=True):
    lock = threading.Lock()

    def payload(result=None):
        result = result or _load_json(cache / "results.json", None) or regroup(root, cache)
        plan = move_plan(result)
        result = dict(result, summary=summary(result), counts=counts(result),
                      trash=TRASH_DIR, nonbird_dir=NONBIRD_DIR, pending=len(plan),
                      pending_delete=sum(1 for _, d in plan if d == TRASH_DIR),
                      pending_nonbird=sum(1 for _, d in plan if d == NONBIRD_DIR))
        return result

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _send(self, code, body, ctype="application/json; charset=utf-8"):
            if isinstance(body, (dict, list)):
                body = json.dumps(body, ensure_ascii=False).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def _file(self, path: Path):
            if not path.is_file():
                return self._send(404, {"error": "not found"})
            self._send(200, path.read_bytes(), "image/jpeg")

        def do_GET(self):
            p = unquote(self.path.split("?")[0])
            if p == "/":
                return self._send(200, PAGE.read_bytes(), "text/html; charset=utf-8")
            if p == "/api/data":
                with lock:
                    return self._send(200, payload())
            if p.startswith("/thumb/"):
                return self._file(cache / "thumbs" / (Path(p).name))
            if p.startswith("/photo/"):
                pid = Path(p).name
                res = _load_json(cache / "results.json", {"records": []})
                rec = next((r for r in res["records"] if r["id"] == pid), None)
                if not rec:
                    return self._send(404, {"error": "unknown id"})
                f = root / moved_dir(rec) / rec["path"]
                if f.suffix.lower() in RAW_EXT and f.is_file():  # browsers cannot show RAW: send its embedded preview
                    import io
                    from .analyze import load_image
                    buf = io.BytesIO()
                    load_image(f).save(buf, "JPEG", quality=92)
                    return self._send(200, buf.getvalue(), "image/jpeg")
                return self._file(f)
            self._send(404, {"error": "not found"})

        def do_POST(self):
            n = int(self.headers.get("Content-Length") or 0)
            body = json.loads(self.rfile.read(n) or b"{}")
            p = self.path
            with lock:
                if p == "/api/decision":
                    ov = _load_json(cache / "overrides.json", {})
                    for pid, dec in body.get("set", {}).items():
                        ov[pid] = dec
                    for pid in body.get("clear", []):
                        ov.pop(pid, None)
                    _save_json(cache / "overrides.json", ov)
                    return self._send(200, payload(regroup(root, cache)))
                if p == "/api/params":
                    return self._send(200, payload(regroup(root, cache, body)))
                if p == "/api/reset":
                    _save_json(cache / "overrides.json", {})
                    return self._send(200, payload(regroup(root, cache)))
                if p == "/api/apply":
                    moved, errs, result = apply_moves(root, cache)
                    out = payload(result)
                    out["message"] = f"已移动 {moved} 个文件" + (
                        f"，{len(errs)} 个失败" if errs else "")
                    out["errors"] = errs
                    return self._send(200, out)
                if p == "/api/undo":
                    restored, errs, result = undo(root, cache)
                    out = payload(result)
                    out["message"] = f"已还原 {restored} 个文件"
                    out["errors"] = errs
                    return self._send(200, out)
            self._send(404, {"error": "not found"})

    srv = None
    # Windows reserves some port ranges (WinError 10013); fall back to others.
    for cand in [port] + list(range(port + 1, port + 20)) + [0]:
        try:
            srv = ThreadingHTTPServer(("127.0.0.1", cand), H)
            break
        except OSError:
            continue
    if srv is None:
        raise SystemExit("无法启动本地页面服务（端口都不可用）")
    url = f"http://127.0.0.1:{srv.server_address[1]}/"
    print(f"确认页面: {url}  （Ctrl+C 退出）", flush=True)
    if open_browser:
        threading.Timer(0.5, lambda: webbrowser.open(url)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
