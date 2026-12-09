"""Heroes of Egypt - NPC dialogue server.

Unity (NpcDialogueClient.cs) -> POST /npc/reply -> this server -> Claude.
The Claude API key lives only here (ANTHROPIC_API_KEY env var), never in the game.

Run:   python server.py            (real mode, needs ANTHROPIC_API_KEY)
       python server.py --mock     (no Claude call, no key - for testing the Unity pipeline)
"""

from __future__ import annotations

import argparse
import ipaddress
import json
import logging
import os
import re
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import prompts
from backends import ClaudeBackend, LocalBackend, MockBackend, NpcRequest, Result

log = logging.getLogger("npc")

DEFAULT_MODEL = "claude-opus-5-5"

# Field limits (characters). Longer text is cut, not rejected, so a chatty persona never breaks a scene.
LIMITS = {"npcId": 64, "persona": 4000, "knowledge": 4000, "missionContext": 3000,
          "playerMessage": 500, "historyText": 800}
MAX_HISTORY_ENTRIES = 16  # Unity keeps maxHistoryTurns (8) * 2 entries

_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_SAFE_ID = re.compile(r"[^A-Za-z0-9_.\-]")


class BadRequest(Exception):
    pass


# ---------------------------------------------------------------------------
# Rate limiting (per client IP, token bucket)
# ---------------------------------------------------------------------------

class RateLimiter:
    def __init__(self, per_minute: float, burst: int):
        self.rate = per_minute / 60.0
        self.burst = float(burst)
        self._buckets: dict[str, tuple[float, float]] = {}
        self._lock = threading.Lock()

    def allow(self, client: str) -> bool:
        now = time.monotonic()
        with self._lock:
            tokens, last = self._buckets.get(client, (self.burst, now))
            tokens = min(self.burst, tokens + (now - last) * self.rate)
            allowed = tokens >= 1.0
            if allowed:
                tokens -= 1.0
            self._buckets[client] = (tokens, now)
            if len(self._buckets) > 5000:  # forget idle clients
                cutoff = now - 600
                self._buckets = {k: v for k, v in self._buckets.items() if v[1] > cutoff}
            return allowed


# ---------------------------------------------------------------------------
# Request parsing / validation
# ---------------------------------------------------------------------------

def _text(data: dict, key: str, limit: int, required: bool = False) -> str:
    value = data.get(key)
    if value is None:
        if required:
            raise BadRequest(f"missing field: {key}")
        return ""
    if not isinstance(value, str):
        raise BadRequest(f"field must be a string: {key}")
    return _CONTROL.sub("", value)[:limit]


def parse_request(data: object) -> NpcRequest:
    if not isinstance(data, dict):
        raise BadRequest("body must be a JSON object")
    npc_id = _SAFE_ID.sub("_", _text(data, "npcId", LIMITS["npcId"]).strip()) or "npc"

    raw_history = data.get("history") or []
    if not isinstance(raw_history, list):
        raise BadRequest("history must be a list")
    history: list[tuple[str, str]] = []
    for turn in raw_history[-MAX_HISTORY_ENTRIES:]:
        if not isinstance(turn, dict):
            raise BadRequest("history items must be objects")
        role, text = turn.get("role"), turn.get("text")
        if role not in ("player", "npc") or not isinstance(text, str):
            continue  # ignore malformed turns instead of failing the whole conversation
        text = _CONTROL.sub("", text)[: LIMITS["historyText"]].strip()
        if text:
            history.append((role, text))

    return NpcRequest(
        npc_id=npc_id,
        persona=_text(data, "persona", LIMITS["persona"]),
        knowledge=_text(data, "knowledge", LIMITS["knowledge"]),
        language=prompts.normalize_language(_text(data, "language", 32)),
        mission_context=_text(data, "missionContext", LIMITS["missionContext"]),
        history=history,
        player_message=_text(data, "playerMessage", LIMITS["playerMessage"]),
    )


# ---------------------------------------------------------------------------
# HTTP handler
# ---------------------------------------------------------------------------

class Handler(BaseHTTPRequestHandler):
    server_version = "HeroesOfEgyptNPC/1.0"
    sys_version = ""
    timeout = 15  # socket timeout: a client that stalls while sending is dropped

    # set by main()
    backend = None
    limiter: RateLimiter
    slots: threading.BoundedSemaphore
    max_body: int = 65536
    debug_text: bool = False

    # --- helpers ---------------------------------------------------------
    def _send_json(self, status: int, body: dict) -> None:
        payload = json.dumps(body, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(payload)

    def send_error(self, code, message=None, explain=None):  # noqa: N802 - stdlib name
        # Replace the stdlib HTML error page with a small JSON body (no internals).
        try:
            self.close_connection = True
            self._send_json(code, {"reply": "", "error": f"http_{code}"})
        except OSError:
            pass

    def version_string(self):
        return self.server_version  # no Python version in the Server header

    def log_message(self, format, *args):  # noqa: A002 - stdlib signature
        pass  # one structured line per request is logged in do_POST instead

    def _client_ip(self) -> str:
        return self.client_address[0] if self.client_address else "?"

    # --- routes ----------------------------------------------------------
    def do_GET(self):  # noqa: N802
        if self.path.split("?")[0] in ("/", "/health"):
            b = self.backend
            self._send_json(200, {"ok": True, "mode": b.mode, "model": b.model,
                                  "effort": b.effort, "ready": bool(b.ready)})
        else:
            self._send_json(404, {"reply": "", "error": "not_found"})

    def do_POST(self):  # noqa: N802
        started = time.monotonic()
        ip = self._client_ip()
        self.close_connection = True

        if self.path.split("?")[0].rstrip("/") != "/npc/reply":
            self._send_json(404, {"reply": "", "error": "not_found"})
            return
        if not self.limiter.allow(ip):
            log.warning("%s rate limited", ip)
            self._send_json(429, {"reply": "", "error": "rate_limited"})
            return

        try:
            length = int(self.headers.get("Content-Length", ""))
        except ValueError:
            self._send_json(411, {"reply": "", "error": "length_required"})
            return
        if length < 0 or length > self.max_body:
            self._send_json(413, {"reply": "", "error": "request_too_large"})
            return

        try:
            raw = self.rfile.read(length)
            req = parse_request(json.loads(raw.decode("utf-8")))
        except (UnicodeDecodeError, json.JSONDecodeError):
            log.warning("%s rejected: invalid JSON", ip)
            self._send_json(400, {"reply": "", "error": "invalid_json"})
            return
        except BadRequest as e:
            log.warning("%s rejected: %s", ip, e)
            self._send_json(400, {"reply": "", "error": "invalid_request", "detail": str(e)})
            return
        except OSError:  # client vanished / socket timeout while sending the body
            return

        if not self.slots.acquire(blocking=False):
            log.warning("%s npc=%s busy (all slots in use)", ip, req.npc_id)
            self._send_json(503, {"reply": "", "error": "busy"})
            return
        try:
            try:
                result = self.backend.reply(req)
            except Exception:  # never leak a stack trace to the client
                log.exception("Unexpected error while answering npc=%s", req.npc_id)
                result = Result("", 500, "internal_error", "internal_error")
        finally:
            self.slots.release()

        body: dict = {"reply": result.reply}
        if result.error:
            body["error"] = result.error
        if self.backend.mode == "mock":
            body["mock"] = True
        try:
            self._send_json(result.status, body)
        except OSError:
            result.outcome += " (client gone)"
        self._log_request(ip, req, result, time.monotonic() - started)

    def _log_request(self, ip: str, req: NpcRequest, result: Result, seconds: float) -> None:
        parts = [f"{ip} npc={req.npc_id} lang={req.language} hist={len(req.history)}",
                 f"msg_chars={len(req.player_message)} -> {result.status} {result.outcome}",
                 f"{seconds:.2f}s"]
        if result.usage:
            u = result.usage
            if "in" in u:   # Claude
                parts.append(f"tokens in={u['in']} cache_read={u.get('cache_read', 0)} "
                             f"cache_write={u.get('cache_write', 0)} out={u.get('out', 0)}")
            else:           # a local OpenAI-compatible server (Ollama, LM Studio, llama.cpp) reports its own names
                parts.append(f"tokens in={u.get('prompt_tokens', '?')} out={u.get('completion_tokens', '?')}")
        if result.model and getattr(self.backend, "mode", "") == "local":
            parts.append(f"model={result.model}")
        if result.fallback_used:
            parts.append(f"served_by={result.model}")
        if result.request_id:
            parts.append(f"req={result.request_id}")
        log.info(" ".join(parts))
        if self.debug_text:
            log.info("   player: %r", req.player_message[:200])
            log.info("   reply:  %r", result.reply[:200])


# ---------------------------------------------------------------------------
# main
# ---------------------------------------------------------------------------

def _is_loopback(host: str) -> bool:
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return host == "localhost"


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Heroes of Egypt NPC dialogue server")
    p.add_argument("--backend", choices=["local", "claude", "mock"], default=os.environ.get("NPC_BACKEND", "local"),
                   help="local = free open-source model on this PC via Ollama / LM Studio / llama.cpp (default); "
                        "claude = Claude API (needs ANTHROPIC_API_KEY); mock = canned replies for testing")
    p.add_argument("--mock", action="store_true", help="same as --backend mock")
    p.add_argument("--local-url", default=os.environ.get("NPC_LOCAL_URL", "http://127.0.0.1:11434"),
                   help="OpenAI-compatible server: Ollama :11434 (default), LM Studio :1234, llama.cpp :8080")
    p.add_argument("--local-model", default=os.environ.get("NPC_LOCAL_MODEL", "qwen2.5:3b"),
                   help="open model name on that server (default qwen2.5:3b; qwen2.5:7b if your GPU has 8 GB+)")
    p.add_argument("--host", default="127.0.0.1", help="bind address (default 127.0.0.1 = this PC only)")
    p.add_argument("--port", type=int, default=8787)
    p.add_argument("--model", default=os.environ.get("NPC_MODEL", DEFAULT_MODEL))
    p.add_argument("--effort", default="low", choices=["low", "medium", "high", "xhigh", "max"])
    p.add_argument("--max-tokens", type=int, default=2048,
                   help="output cap incl. the model's (hidden) thinking")
    p.add_argument("--deadline", type=float, default=10.0,
                   help="seconds before giving up (Unity times out at 12 s)")
    p.add_argument("--no-fallback", action="store_true",
                   help="disable server-side refusal fallback (beta)")
    p.add_argument("--cache-ttl", default="5m", choices=["5m", "1h"])
    p.add_argument("--rate", type=float, default=30, help="requests per minute per client IP")
    p.add_argument("--burst", type=int, default=10, help="burst size per client IP")
    p.add_argument("--max-concurrent", type=int, default=8, help="simultaneous Claude calls")
    p.add_argument("--max-body", type=int, default=65536, help="max request body in bytes")
    p.add_argument("--debug-text", action="store_true",
                   help="also log player text and replies (debugging only)")
    args = p.parse_args(argv)

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="backslashreplace")
    logging.basicConfig(level=logging.INFO, stream=sys.stdout,
                        format="%(asctime)s %(levelname)s %(message)s", datefmt="%H:%M:%S")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpx2").setLevel(logging.WARNING)

    if args.mock:
        args.backend = "mock"
    if args.backend == "mock":
        backend = MockBackend()
    elif args.backend == "local":
        backend = LocalBackend(model=args.local_model, base_url=args.local_url,
                               max_tokens=args.max_tokens, deadline_s=args.deadline)
    else:
        backend = ClaudeBackend(model=args.model, effort=args.effort, max_tokens=args.max_tokens,
                                deadline_s=args.deadline, use_fallbacks=not args.no_fallback,
                                cache_ttl=args.cache_ttl)

    Handler.backend = backend
    Handler.limiter = RateLimiter(args.rate, args.burst)
    Handler.slots = threading.BoundedSemaphore(max(1, args.max_concurrent))
    Handler.max_body = args.max_body
    Handler.debug_text = args.debug_text

    try:
        httpd = ThreadingHTTPServer((args.host, args.port), Handler)
    except OSError as e:
        log.error("Cannot listen on %s:%d (%s). Is another server already running?",
                  args.host, args.port, e.strerror or e)
        return 1
    httpd.daemon_threads = True

    if args.backend == "mock":
        log.info("MOCK mode: replies are generated locally, no model is called.")
    elif args.backend == "local":
        log.info("Local open-source model: %s via %s (free, nothing leaves this PC).", backend.model, backend.base_url)
        if not backend.ready:
            log.warning("No model server answers at %s. Install Ollama (ollama.com), then: ollama pull %s  - "
                        "until then Unity uses the NPCs' offline lines.", backend.base_url, backend.model)
    else:
        log.info("Claude mode: model=%s effort=%s cache_ttl=%s fallbacks=%s deadline=%.1fs",
                 backend.model, backend.effort, args.cache_ttl,
                 "off" if args.no_fallback else "default", args.deadline)
        if not backend.ready:
            log.warning("ANTHROPIC_API_KEY is not set: /npc/reply will answer 503 and Unity will use "
                        "the offline lines. Set the key in this terminal and restart, or use --mock.")
    if not _is_loopback(args.host):
        log.warning("Listening on %s: other machines on the network can use this server "
                    "(and your Claude credit). Only do this on a trusted LAN.", args.host)
    log.info("Listening on http://%s:%d  (POST /npc/reply, GET /health). Ctrl+C to stop.",
             args.host, args.port)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        log.info("Stopping.")
    finally:
        httpd.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
