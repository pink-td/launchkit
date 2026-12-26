"""Guest only. Serve untouched static assets, local stateful APIs and a resettable trace."""

import http.server, json, os, time, traceback, urllib.parse, threading
from pathlib import Path
import service, inspect

log = Path("/tmp/traffic")
lock = threading.Lock()
projection = (
    json.loads(Path("/tmp/projection.json").read_text())
    if Path("/tmp/projection.json").exists()
    else {}
)


def strip(x):
    if isinstance(x, dict):
        return {
            k: strip(v)
            for k, v in x.items()
            if not any(
                t in k.lower() for t in ("password", "token", "secret", "passwd")
            )
        }
    if isinstance(x, list):
        return [strip(y) for y in x[:15]]
    return x


class Local(http.server.SimpleHTTPRequestHandler):
    def route(self):
        parts = urllib.parse.urlsplit(self.path)
        path = urllib.parse.unquote(parts.path)
        if not path.startswith("/api/"):
            if self.command == "GET":
                if (
                    not Path(self.translate_path(path)).is_file()
                    and "." not in path.split("/")[-1]
                ):
                    self.path = "/index.html"
                return super().do_GET()
            return self.send_error(404)
        q = dict(urllib.parse.parse_qsl(parts.query))
        path = path[4:]
        data = self.rfile.read(
            min(4000000, int(self.headers.get("content-length", "0")))
        ).decode("utf8", "replace")
        try:
            body = json.loads(data)
        except ValueError:
            body = dict(urllib.parse.parse_qsl(data))
        with lock:
            status = 200
            try:
                value = service.handle(
                    self.command,
                    path,
                    q,
                    body,
                    **(
                        {"headers": dict(self.headers)}
                        if "headers" in inspect.signature(service.handle).parameters
                        else {}
                    ),
                )
                if value is None:
                    status = 404
                elif path in projection and isinstance(value, dict):
                    origin = value.get(projection[path])
                    if isinstance(origin, dict):
                        value = {
                            **origin,
                            **{k: v for k, v in value.items() if k != projection[path]},
                        }
                raw = json.dumps(value, ensure_ascii=False).encode()
            except Exception:
                raw = b"null"
                status = 500
                value = traceback.format_exc()[-320:]
            event = dict(
                ts=time.monotonic(),
                method=self.command,
                path=path,
                query=strip(q),
                body=strip(body),
                status=status,
                result=strip(value),
            )
            with log.open("a") as fd:
                fd.write(json.dumps(event, ensure_ascii=False) + "\n")
        self.send_response(status)
        self.send_header("Content-Type", "application/json;charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(raw)

    do_GET = do_POST = do_PUT = do_DELETE = do_PATCH = route


http.server.ThreadingHTTPServer(("127.0.0.1", 8090), Local).serve_forever()
