"""Loopback HTTP interface. Only the operator selects roots on disk."""

import argparse
import gzip
import hashlib
import json
import mimetypes
import tomllib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from .evidence import file_evidence, trial_evidence
from .files import directory, read
from .guides import metric_guides
from .index import Index
from .redact import redact

STATIC = Path(__file__).parent / "static"
TASK_FIELDS = {
    "task": ("name", "version"),
    "metadata": ("category", "difficulty", "split", "language", "repo_commit_sha"),
    "agent": ("timeout_sec",),
    "environment": ("cpus", "memory_mb", "storage_mb", "network_mode", "gpus"),
    "verifier": ("timeout_sec", "environment_mode", "network_mode"),
}


def task_definition(folder):
    with directory(folder) as root:
        raw = read(root, ("task.toml",), 256 * 1024)
        if len(raw) > 256 * 1024:
            raise ValueError
        cfg = tomllib.loads(raw.decode("utf-8"))
        fields = {}
        for group, keys in TASK_FIELDS.items():
            src = cfg.get(group)
            if not isinstance(src, dict):
                continue
            for key in keys:
                if isinstance(src.get(key), (int, float, str)):
                    fields[group + "." + key] = redact(str(src[key])[:256])
        steps = cfg.get("steps")
        sections = [v.get("name") for v in steps if isinstance(v, dict)] if isinstance(steps, list) else []
        prompts = []
        for step in sections[:64] or [None]:
            if step is not None and not isinstance(step, str):
                continue
            parts = ("steps", step, "instruction.md") if step else ("instruction.md",)
            try:
                content = read(root, parts, 65536)
            except (OSError, ValueError):
                continue
            prompts.append(
                {
                    "step": redact(step) if step else None,
                    "text": redact(content[:65536].decode("utf-8", "replace")),
                    "truncated": len(content) > 65536,
                }
            )
    return {
        "task": redact(folder.name),
        "dataset": redact(folder.parent.name),
        "fields": fields,
        "prompts": prompts,
    }


def tasks(roots):
    definitions = []
    for root in roots:
        try:
            folders = [root] if (root / "task.toml").is_file() else sorted(root.iterdir())
        except OSError:
            continue
        for folder in folders:
            if folder.name.startswith(".") or folder.is_symlink() or not folder.is_dir():
                continue
            try:
                definitions.append(task_definition(folder))
            except (OSError, ValueError, RecursionError):
                continue
    return definitions


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass  # queries can contain trial identifiers

    def send(self, body, mime, status=200, etag=None):
        compress = len(body) > 4096 and "gzip" in self.headers.get("Accept-Encoding", "")
        if compress:
            body = gzip.compress(body, compresslevel=3)
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        if etag:
            self.send_header("ETag", etag)
        self.send_header("Vary", "Accept-Encoding")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; base-uri 'none'; "
            "frame-ancestors 'none'; object-src 'none'; img-src 'self' data:; "
            "style-src 'self' 'unsafe-inline'; form-action 'none'",
        )
        if compress:
            self.send_header("Content-Encoding", "gzip")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def json(self, obj, status=200, *, conditional=False):
        body = json.dumps(obj, separators=(",", ":"), allow_nan=False).encode()
        etag = None
        if conditional:
            # The open page holds this validator in memory. Keep the payload
            # out of disk caches and avoid re-rendering unchanged live tables.
            etag = 'W/"' + hashlib.blake2s(body, digest_size=16).hexdigest() + '"'
            if self.headers.get("If-None-Match") == etag:
                self.send_response(304)
                self.send_header("ETag", etag)
                self.send_header("Cache-Control", "no-store")
                self.send_header("Vary", "Accept-Encoding")
                self.end_headers()
                return
        self.send(body, "application/json", status, etag)

    def do_GET(self):
        port = self.server.server_port
        if self.headers.get("Host", "").lower() not in (f"127.0.0.1:{port}", f"localhost:{port}"):
            return self.json({"error": "Use the local dashboard address."}, 403)
        if (
            self.headers.get("Sec-Fetch-Site") == "cross-site"
            and self.headers.get("Sec-Fetch-Mode") != "navigate"
        ):
            return self.json({"error": "Cross-site access disabled."}, 403)
        try:
            url = urlsplit(self.path)
            index = self.server.index
            if url.path == "/api/results":
                result = index.snapshot()
                result["metricGuides"] = metric_guides(self.server.guide_dirs)
                return self.json(result, conditional=True)
            if url.path == "/api/tasks":
                return self.json(tasks(self.server.task_dirs), conditional=True)
            if url.path in ("/api/trial", "/api/file"):
                q = parse_qs(url.query, max_num_fields=4)
                folder = index.trial_dir(q["id"][0])
                if not folder or folder.resolve() != folder or not folder.is_relative_to(index.root):
                    raise ValueError
                if url.path == "/api/file":
                    return self.json(file_evidence(folder, q["key"][0]))
                return self.json(trial_evidence(folder))
            name = url.path.removeprefix("/") or "index.html"
            path = (STATIC / name).resolve()
            if not path.is_relative_to(STATIC.resolve()) or not path.is_file():
                raise ValueError
            self.send(path.read_bytes(), mimetypes.guess_type(path)[0] or "application/octet-stream")
        except (ConnectionResetError, BrokenPipeError):
            return
        except (OSError, KeyError, ValueError, RuntimeError):
            self.json({"error": "Unavailable. Refresh the results and try again."}, 404)

    do_HEAD = do_GET


def serve(root, task_dirs, port):
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    server.index = Index(root.resolve())
    server.guide_dirs = [d.absolute() for d in task_dirs]
    server.task_dirs = [d.resolve() for d in task_dirs]
    return server


def main():
    parser = argparse.ArgumentParser(description="Explore local Harbor results in a browser.")
    parser.add_argument(
        "jobs", nargs="?", type=Path, default=Path("jobs"), help="Jobs directory or a single job"
    )
    parser.add_argument(
        "--tasks", action="append", type=Path, default=[], help="Task directory or dataset. Repeatable."
    )
    parser.add_argument("--port", type=int, default=8777, help="Local port, 0 to select automatically")
    args = parser.parse_args()
    for path in [args.jobs, *args.tasks]:
        if not path.is_dir():
            parser.error(f"Directory not found: {path}")
    if not (STATIC / "index.html").is_file():
        parser.error("Build the UI with npm ci && npm run build in the source directory.")
    try:
        server = serve(args.jobs, args.tasks, args.port)
    except OSError as exc:
        parser.error(f"{exc}. Try --port 0.")
    print(f"Harbor results at http://127.0.0.1:{server.server_port}/", flush=True)
    with server:
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
