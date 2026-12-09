"""Send sample NPC requests to the dialogue server, like Unity's NpcDialogueClient does.

  python test_client.py                          # lantern maker, one request
  python test_client.py --npc all                # lantern maker, witness, professor
  python test_client.py --message "Where did the thief go?" --language English
  python test_client.py --checks                 # also test error handling (bad JSON, too big, ...)

Only the Python standard library is used. Exit code 0 = the server kept the JSON contract.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.error
import urllib.request

SAMPLES = {
    "lantern_maker": {
        "npcId": "lantern_maker",
        "persona": ("An old lantern maker in Taht el-Rab' near Bab Zuweila. Warm, proud of his craft, "
                    "jokes a lot, speaks Egyptian Arabic (Masri) and simple English with tourists. "
                    "Loves Ramadan."),
        "knowledge": ("Knows how a fanous is made from tin and coloured glass. "
                      "Saw a pickpocket run toward El-Moez Street."),
        "language": "Auto",
        "missionContext": "Mission 3 - The Lantern Workshop. It is the first night of Ramadan, after Iftar.",
        "history": [
            {"role": "player", "text": "Ramadan Kareem! Your lanterns are beautiful."},
            {"role": "npc", "text": "Allahu akram ya batal! Forty years I make them with these hands."},
        ],
        "playerMessage": "Can you teach me how to make a fanous?",
    },
    "witness": {
        "npcId": "witness_sobia_seller",
        "persona": ("A cheerful young sobia seller with a cart near Al-Hussein square. Talks fast, "
                    "notices everything in the crowd, a bit nervous after what she saw."),
        "knowledge": ("Saw a thin man in a grey hoodie take a tourist's wallet near the mosque steps. "
                      "He ran into the alleys of Khan el-Khalili toward the mirror cafe. "
                      "A police officer is standing at the corner of Al-Azhar Street."),
        "language": "EgyptianArabic",
        "missionContext": "Mission 2 - Pickpocket in the crowd. A tourist's wallet was just stolen.",
        "history": [],
        "playerMessage": "Did you see where the thief went?",
    },
    "professor": {
        "npcId": "prof_sutech_ai",
        "persona": ("A SUTech professor of Artificial Intelligence on the Graduation Project panel. "
                    "Calm, precise, friendly but demanding."),
        "knowledge": ("The students built an AI rescue drone with a thermal camera and a disaster-alert "
                      "app, secured by Zain. The demo game uses Claude for NPC dialogue through a server."),
        "language": "English",
        "missionContext": "Graduation Project finale at SUTech. The panel has just started.",
        "history": [],
        "playerMessage": "Good morning, we are ready to present our rescue system.",
    },
}


def post(url: str, body: bytes, timeout: float, content_type: str = "application/json; charset=utf-8"):
    req = urllib.request.Request(url, data=body, method="POST",
                                 headers={"Content-Type": content_type})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, resp.read().decode("utf-8")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", errors="replace")


def check_contract(status: int, text: str) -> tuple[bool, dict | None, str]:
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        return False, None, "response is not JSON"
    if not isinstance(data, dict) or not isinstance(data.get("reply"), str):
        return False, data, 'response has no string "reply" field'
    if "Traceback" in text or 'File "' in text:
        return False, data, "response leaks a stack trace"
    return True, data, ""


def run_sample(base: str, name: str, args) -> bool:
    payload = dict(SAMPLES[name])
    if args.message:
        payload["playerMessage"] = args.message
    if args.language:
        payload["language"] = args.language
    t0 = time.monotonic()
    try:
        status, text = post(base + "/npc/reply", json.dumps(payload).encode("utf-8"), args.timeout)
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        print(f"[{name}] FAILED to reach {base}: {e}")
        return False
    dt = time.monotonic() - t0
    ok, data, problem = check_contract(status, text)
    print(f"[{name}] HTTP {status} in {dt:.2f}s")
    print(f"   player: {payload['playerMessage']}")
    print(f"   json:   {json.dumps(data, ensure_ascii=False) if data is not None else text[:200]}")
    if not ok:
        print(f"   CONTRACT PROBLEM: {problem}")
        return False
    if data["reply"].strip():
        print(f"   npc:    {data['reply']}")
    else:
        print("   npc:    (empty reply -> Unity would show the persona's offline fallback line)")
    if dt > 12:
        print("   WARNING: slower than Unity's 12 s timeout")
    return True


def run_checks(base: str, timeout: float) -> bool:
    """Error paths: each must answer fast with a JSON body, never an HTML page or a stack trace."""
    cases = [
        ("invalid JSON", "/npc/reply", b"{not json", 400),
        ("wrong field type", "/npc/reply", json.dumps({"playerMessage": 5}).encode(), 400),
        ("unknown path", "/nope", b"{}", 404),
        ("body too large", "/npc/reply", b"{" + b" " * 70000 + b"}", 413),
    ]
    all_ok = True
    for label, path, body, expected in cases:
        try:
            status, text = post(base + path, body, timeout)
        except (urllib.error.URLError, OSError) as e:
            # A server may close the socket while a huge body is still uploading; that is fine too.
            ok = expected == 413
            print(f"[check] {label}: connection closed ({e.__class__.__name__}) -> {'OK' if ok else 'FAIL'}")
            all_ok &= ok
            continue
        ok_json, _, problem = check_contract(status, text)
        ok = status == expected and ok_json
        print(f"[check] {label}: HTTP {status} {text.strip()[:80]} -> {'OK' if ok else 'FAIL ' + problem}")
        all_ok &= ok
    try:
        with urllib.request.urlopen(base + "/health", timeout=timeout) as resp:
            print(f"[check] health: HTTP {resp.status} {resp.read().decode('utf-8')}")
    except (urllib.error.URLError, OSError) as e:
        print(f"[check] health: FAILED {e}")
        all_ok = False
    return all_ok


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="backslashreplace")
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--url", default="http://localhost:8787", help="server base URL")
    p.add_argument("--npc", default="lantern_maker", choices=[*SAMPLES, "all"])
    p.add_argument("--message", help="override the player's line")
    p.add_argument("--language", choices=["EgyptianArabic", "English", "Auto"])
    p.add_argument("--timeout", type=float, default=15.0)
    p.add_argument("--checks", action="store_true", help="also test error handling")
    args = p.parse_args()

    base = args.url.rstrip("/")
    names = list(SAMPLES) if args.npc == "all" else [args.npc]
    ok = all([run_sample(base, n, args) for n in names])
    if args.checks:
        ok = run_checks(base, args.timeout) and ok
    print("RESULT:", "OK" if ok else "PROBLEMS FOUND")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
