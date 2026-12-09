# from hoepatch import patch; patch("Editor/CaptureBridge.cs", [(old, new), ...]) - exact, unique replacements in a game script
import os, sys
ROOT = os.environ.get("HOE_ROOT", r"G:/GTA Egypt/HeroesOfEgypt/Assets/_Project/Scripts")
def patch(rel, pairs):
    p = os.path.join(ROOT, rel)
    s = open(p, encoding="utf-8").read()
    crlf = "\r\n" in s
    if crlf: s = s.replace("\r\n", "\n")
    for old, new in pairs:
        n = s.count(old)
        if n != 1: sys.exit(f"FAILED {rel}: {n} matches for: {old[:80]!r}")
        s = s.replace(old, new)
    if crlf: s = s.replace("\n", "\r\n")
    open(p, "w", encoding="utf-8", newline="").write(s)
    print("ok", rel)
