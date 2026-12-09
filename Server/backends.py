"""Reply backends: a free open-source model on this PC (default), the optional Claude backend, and --mock.

Both return a Result. The HTTP layer turns it into {"reply": "..."} (plus "error" on failures).
An empty reply is always safe: Unity then shows the NPC's offline fallback line.
"""

from __future__ import annotations

import json
import logging
import os
import re
import socket
import time
import urllib.error
import urllib.request
import zlib
from dataclasses import dataclass, field

import prompts

log = logging.getLogger("npc")

FALLBACK_BETA = "server-side-fallback-2026-07-01"
MAX_REPLY_CHARS = 600


@dataclass
class NpcRequest:
    npc_id: str
    persona: str
    knowledge: str
    language: str  # normalized: EgyptianArabic | English | Auto
    mission_context: str
    history: list[tuple[str, str]]  # (role, text), role in {"player", "npc"}
    player_message: str


@dataclass
class Result:
    reply: str
    status: int = 200
    outcome: str = "ok"          # for the server log
    error: str | None = None     # short public code for the JSON body (never details)
    usage: dict = field(default_factory=dict)
    request_id: str | None = None
    model: str | None = None
    fallback_used: bool = False


_WS = re.compile(r"\s+")
_STAGE = re.compile(r"\*[^*\n]{1,80}\*")  # *smiles*, *laughs warmly*
_QUOTES = "\"'“”‘’"


def clean_reply(text: str) -> str:
    """Turn model text into one tidy dialogue-box line."""
    text = _WS.sub(" ", _STAGE.sub(" ", text).replace("*", "")).strip()
    text = re.sub(r"\s+([.,!?;:])", r"\1", text)
    if len(text) >= 2 and text[0] in _QUOTES and text[-1] in _QUOTES:
        text = text[1:-1].strip()
    if len(text) > MAX_REPLY_CHARS:
        cut = text[:MAX_REPLY_CHARS]
        end = max(cut.rfind(". "), cut.rfind("! "), cut.rfind("? "))
        text = cut[: end + 1] if end > 0 else cut.rstrip() + "..."
    return text


# ---------------------------------------------------------------------------
# Local open-source model (default): Ollama, LM Studio, llama.cpp - free, runs on this PC
# ---------------------------------------------------------------------------

_THINK = re.compile(r"<think>.*?</think>", re.S)


def _plain(content) -> str:
    """Prompt blocks (list of {"text": ...}) or a string -> one plain string."""
    if isinstance(content, str):
        return content
    return "\n\n".join(b.get("text", "") for b in content if isinstance(b, dict))


class LocalBackend:
    """A free, open-source model (default Qwen 2.5, good at Egyptian Arabic and English) served on this PC by any
    OpenAI-compatible server: Ollama (http://127.0.0.1:11434, the default), LM Studio (:1234) or llama.cpp's
    llama-server (:8080). No API key, no cost, nothing leaves the PC."""
    mode = "local"
    effort = "n/a"

    def __init__(self, model: str, base_url: str, max_tokens: int, deadline_s: float, temperature: float = 0.8):
        self.model = model
        self.base_url = base_url.rstrip("/")
        self.max_tokens = max(64, min(max_tokens, 400))      # a dialogue line, not an essay
        self.deadline_s = deadline_s
        self.temperature = temperature
        self.ready = self._probe()

    def _probe(self) -> bool:
        try:
            with urllib.request.urlopen(self.base_url + "/v1/models", timeout=2.0) as r:
                ids = [m.get("id", "") for m in json.loads(r.read() or b"{}").get("data", [])]
            if ids and self.model not in ids and not any(i.split(":")[0] == self.model.split(":")[0] for i in ids):
                log.warning("Model %r is not installed on %s (have: %s). For Ollama: ollama pull %s",
                            self.model, self.base_url, ", ".join(ids[:8]) or "none", self.model)
            return True
        except Exception:  # noqa: BLE001 - only a hint at start-up
            return False

    def reply(self, req: NpcRequest) -> Result:
        system = _plain(prompts.build_system(req.npc_id, req.persona, req.knowledge, req.language,
                                             req.mission_context, None))
        messages = [{"role": "system", "content": system}]
        messages += [{"role": m["role"], "content": _plain(m["content"])}
                     for m in prompts.build_messages(req.history, req.player_message)]
        body = json.dumps({"model": self.model, "messages": messages, "max_tokens": self.max_tokens,
                           "temperature": self.temperature, "stream": False}).encode("utf-8")
        http = urllib.request.Request(self.base_url + "/v1/chat/completions", data=body,
                                      headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(http, timeout=self.deadline_s) as r:
                data = json.loads(r.read())
        except urllib.error.HTTPError as e:
            if e.code == 404:
                log.error("Model %r not found on %s. For Ollama run: ollama pull %s", self.model, self.base_url, self.model)
                return Result("", 502, "model_not_found", "upstream_error", model=self.model)
            return Result("", 502, f"local_http_{e.code}", "upstream_error", model=self.model)
        except (TimeoutError, socket.timeout):
            return Result("", 504, "local_timeout", "timeout", model=self.model)
        except urllib.error.URLError:
            log.error("No model server at %s. Start Ollama (it runs in the tray) or: ollama serve", self.base_url)
            return Result("", 503, "local_unreachable", "upstream_unavailable", model=self.model)
        try:
            text = data["choices"][0]["message"]["content"] or ""
        except (KeyError, IndexError, TypeError):
            return Result("", 502, "local_bad_response", "upstream_error", model=self.model)
        reply = clean_reply(_THINK.sub(" ", text))          # reasoning models (Qwen3, DeepSeek-R1) think aloud
        return Result(reply, 200 if reply else 502, "ok" if reply else "empty", None if reply else "upstream_error",
                      usage=data.get("usage", {}) or {}, model=self.model)


# ---------------------------------------------------------------------------
# Claude backend (optional, needs an API key)
# ---------------------------------------------------------------------------

class ClaudeBackend:
    mode = "claude"

    def __init__(self, model: str, effort: str, max_tokens: int, deadline_s: float,
                 use_fallbacks: bool, cache_ttl: str):
        import anthropic  # imported here so --mock works even without the SDK

        self._anthropic = anthropic
        self.model = model
        self.effort = effort
        self.max_tokens = max_tokens
        self.deadline_s = deadline_s
        self.use_fallbacks = use_fallbacks
        self.cache_ttl = cache_ttl
        # The key is read from the environment only, handed to the SDK, and never logged or stored.
        key = os.environ.get("ANTHROPIC_API_KEY", "").strip()
        self.ready = bool(key)
        # max_retries=0: the server does its own single retry inside the deadline instead,
        # so a slow upstream can never push us past Unity's 12 s timeout.
        self._client = anthropic.Anthropic(api_key=key, max_retries=0) if key else None
        del key

    def reply(self, req: NpcRequest) -> Result:
        if self._client is None:
            return Result("", 503, "no_api_key", "server_not_configured")

        system = prompts.build_system(req.npc_id, req.persona, req.knowledge, req.language,
                                      req.mission_context, self.cache_ttl)
        messages = prompts.build_messages(req.history, req.player_message)
        deadline = time.monotonic() + self.deadline_s
        a = self._anthropic
        use_fallbacks = self.use_fallbacks
        retried = False

        while True:
            remaining = deadline - time.monotonic()
            if remaining < 1.0:
                return Result("", 504, "deadline", "timeout")
            try:
                result = self._call(system, messages, deadline, remaining, use_fallbacks)
                if use_fallbacks != self.use_fallbacks:
                    log.warning("Request succeeded without server-side fallbacks after a 400 with them; "
                                "fallbacks are now OFF for this server run.")
                    self.use_fallbacks = use_fallbacks
                return result
            except a.APITimeoutError:
                return Result("", 504, "upstream_timeout", "timeout")
            except a.BadRequestError as e:
                if use_fallbacks and not retried:
                    # Defensive: if the account rejects the fallback beta, try once without it.
                    use_fallbacks, retried = False, True
                    continue
                return Result("", 502, f"bad_request({e.status_code})", "upstream_error",
                              request_id=e.request_id)
            except a.AuthenticationError as e:
                log.error("Claude rejected the API key (401). Check ANTHROPIC_API_KEY and restart.")
                return Result("", 502, "auth_failed", "upstream_error", request_id=e.request_id)
            except a.PermissionDeniedError as e:
                return Result("", 502, "permission_denied", "upstream_error", request_id=e.request_id)
            except a.NotFoundError as e:
                log.error("Model %r not found (404). Check --model.", self.model)
                return Result("", 502, "model_not_found", "upstream_error", request_id=e.request_id)
            except a.RateLimitError as e:
                outcome, code, rid = "upstream_rate_limited", 503, e.request_id
            except a.APIStatusError as e:
                if e.status_code < 500:
                    return Result("", 502, f"api_error({e.status_code})", "upstream_error",
                                  request_id=e.request_id)
                outcome, code, rid = f"upstream_{e.status_code}", 503, e.request_id
            except a.APIConnectionError:
                outcome, code, rid = "connection_error", 503, None

            # Retryable (429 / 5xx / connection): one quick retry if there is time left.
            if not retried and deadline - time.monotonic() > 5.0:
                retried = True
                time.sleep(0.4)
                continue
            return Result("", code, outcome, "upstream_unavailable", request_id=rid)

    def _call(self, system, messages, deadline, remaining, use_fallbacks) -> Result:
        a = self._anthropic
        kwargs = dict(
            model=self.model,
            max_tokens=self.max_tokens,
            system=system,
            messages=messages,
            # Claude Opus 5.5 always thinks adaptively (the `thinking` param is omitted on purpose);
            # effort is the latency/cost control. The model's default is medium, so set it explicitly.
            output_config={"effort": self.effort},
        )
        if use_fallbacks:
            # Server-side fallback on a policy decline (beta). "default" lets the API pick the
            # fallback model per refusal category; if everything declines we still get
            # stop_reason == "refusal" and return an empty reply.
            kwargs["betas"] = [FALLBACK_BETA]
            kwargs["fallbacks"] = "default"

        client = self._client.with_options(
            timeout=a.Timeout(remaining, connect=min(3.0, remaining)))
        # Streamed internally: tokens start flowing early and we can stop at the deadline.
        with client.beta.messages.stream(**kwargs) as stream:
            for _event in stream:
                if time.monotonic() > deadline:
                    return Result("", 504, "deadline_mid_stream", "timeout",
                                  request_id=stream.request_id)
            final = stream.get_final_message()
            request_id = stream.request_id

        u = final.usage
        usage = {
            "in": u.input_tokens,
            "cache_read": u.cache_read_input_tokens or 0,
            "cache_write": u.cache_creation_input_tokens or 0,
            "out": u.output_tokens,
        }
        fallback_used = any(getattr(it, "type", None) == "fallback_message"
                            for it in (u.iterations or []))
        base = dict(usage=usage, request_id=request_id, model=final.model,
                    fallback_used=fallback_used)

        stop = final.stop_reason
        if stop == "refusal":
            category = getattr(final.stop_details, "category", None) if final.stop_details else None
            return Result("", 200, f"refusal({category})", **base)
        if stop not in ("end_turn", "stop_sequence"):
            # max_tokens, pause_turn, tool_use, ...: don't show a cut-off line.
            return Result("", 200, f"stop_{stop}", **base)

        text = clean_reply("".join(b.text for b in final.content if b.type == "text"))
        if not text:
            return Result("", 200, "empty_text", **base)
        return Result(text, 200, "ok", **base)


# ---------------------------------------------------------------------------
# Mock backend (no Claude call, no key needed)
# ---------------------------------------------------------------------------

_ARABIC_SCRIPT = re.compile(r"[؀-ۿ]")
_SENTENCE_SPLIT = re.compile(r"(?<=[.!?])\s+")
_WORD = re.compile(r"[A-Za-z']{4,}")

_GREETINGS = {
    "en": ["Ahlan ya batal, Ramadan Kareem!", "Ramadan Kareem ya basha!",
           "Ahlan wa sahlan, ya shabab!", "Yalla, welcome, welcome!"],
    "masri": ["Ahlan ya batal, Ramadan Kareem!", "Ezzayak ya basha? Kol sana w enta tayeb!",
              "Ahlan wa sahlan ya shabab!", "Ya mit ahlan ya batal!"],
}
_CLOSERS = {
    "en": ["Anything else, habibi?", "Yalla, be careful in the crowd!",
           "Inshallah you find what you need.", "Ask me if you need more help, ya batal."],
    "masri": ["Ayez haga tanya ya habibi?", "Yalla, khally balak men el-zahma!",
              "Rabbena ma'ak ya batal.", "Law ehtagt haga, ana hena."],
}
_PROF_QUESTIONS = [
    "How does Nour's drone find people under rubble, and how did you test it?",
    "What happens to your disaster-alert app when the mobile network goes down?",
    "Zain, how do you stop someone from hijacking the drone or sending fake alerts?",
    "What data did you use for the AI, and how do you protect people's privacy?",
    "What was the hardest technical problem you faced, and how did you solve it?",
    "If you had six more months, what would you improve first, and why?",
]
_PROF_REACTIONS = ["Good, thank you.", "Interesting answer.",
                   "Fair point, but think about the limits.", "Clear explanation, well done."]
_IRREGULAR = {"has": "have", "is": "am", "was": "was", "does": "do", "goes": "go"}
_PAST = {"saw", "heard", "ran", "told", "found", "sold", "lost", "knew", "made", "got", "came", "went"}


def _first_person(sentence: str) -> str:
    """'Saw a thief run to El-Moez.' -> 'I saw a thief run to El-Moez.' (best effort)."""
    words = sentence.split(" ", 1)
    if len(words) < 2:
        return sentence
    first, rest = words[0], words[1]
    w = first.lower()
    if w in ("he", "she"):
        return _first_person(rest[:1].upper() + rest[1:])
    if w in _IRREGULAR:
        verb = _IRREGULAR[w]
    elif w in _PAST or w.endswith("ed"):
        verb = w
    elif w.endswith("ies"):
        verb = w[:-3] + "y"
    elif w.endswith(("ches", "shes", "sses", "xes")):
        verb = w[:-2]
    elif w.endswith("s") and not w.endswith("ss"):
        verb = w[:-1]
    else:
        return sentence
    return f"I {verb} {rest}" if verb != "am" else f"I'm {rest}"


class MockBackend:
    """Plausible in-character lines built from the persona/knowledge text. For pipeline tests."""

    mode = "mock"
    model = "mock"
    effort = "-"
    ready = True

    def reply(self, req: NpcRequest) -> Result:
        turn = len(req.history) // 2
        seed = zlib.crc32(f"{req.npc_id}|{turn}|{req.player_message}".encode("utf-8"))
        masri = req.language == "EgyptianArabic" or (
            req.language == "Auto" and bool(_ARABIC_SCRIPT.search(req.player_message)))
        pool = "masri" if masri else "en"

        if "professor" in req.persona.lower() or req.npc_id.lower().startswith("prof"):
            opener = ("Ahlan ya Zain w ya Nour, welcome to the panel." if turn == 0
                      else _PROF_REACTIONS[seed % len(_PROF_REACTIONS)])
            question = _PROF_QUESTIONS[turn % len(_PROF_QUESTIONS)]
            return Result(f"{opener} {question}", outcome="mock")

        facts = [s.strip() for s in _SENTENCE_SPLIT.split(req.knowledge.strip()) if s.strip()]
        fact = ""
        if facts:
            asked = {w.lower() for w in _WORD.findall(req.player_message)}
            scored = [(len(asked & {w.lower() for w in _WORD.findall(f)}), i) for i, f in enumerate(facts)]
            best_score, best_i = max(scored)
            fact = _first_person(facts[best_i] if best_score > 0 else facts[turn % len(facts)])
        greeting = _GREETINGS[pool][seed % len(_GREETINGS[pool])]
        closer = _CLOSERS[pool][(seed >> 8) % len(_CLOSERS[pool])]
        if fact and fact.rstrip()[-1:] not in ".!?؟":
            fact = fact.rstrip() + "."                        # a knowledge note without a full stop
        line = " ".join(part for part in (greeting, fact, closer) if part)
        return Result(clean_reply(line), outcome="mock")
