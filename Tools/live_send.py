"""
Send Python to the live Blender session (Tools/blender_live.py) and print what it printed.

    python Tools/live_send.py -c "print(len(bpy.data.objects))"
    python Tools/live_send.py some_script.py              # the whole file as one command
    python Tools/live_send.py some_script.py --steps      # split at '#%%' lines, one command per step (the
                                                          # viewport updates between steps)
"""
import os, sys, time, uuid

LIVE = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "Captures", "blender_live"))


def send(code, timeout=900):
    os.makedirs(LIVE, exist_ok=True)
    cid = time.strftime("%H%M%S") + "_" + uuid.uuid4().hex[:6]
    tmp = os.path.join(LIVE, f"tmp_{cid}.txt")
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(code)
    os.replace(tmp, os.path.join(LIVE, f"cmd_{cid}.py"))
    res = os.path.join(LIVE, f"res_{cid}.txt")
    t0 = time.time()
    while not os.path.exists(res):
        if time.time() - t0 > timeout:
            print("TIMEOUT waiting for", cid)
            return False
        time.sleep(0.2)
    time.sleep(0.05)
    out = open(res, encoding="utf-8").read()
    os.remove(res)
    sys.stdout.write(out)
    sys.stdout.flush()
    return out.rstrip().splitlines()[-1].startswith("OK")


if __name__ == "__main__":
    args = sys.argv[1:]
    if args and args[0] == "-c":
        ok = send(args[1])
    else:
        src = open(args[0], encoding="utf-8").read()
        if "--steps" in args:
            chunks, cur = [], []
            for line in src.splitlines(keepends=True):
                if line.startswith("#%%") and cur:
                    chunks.append("".join(cur)); cur = []
                cur.append(line)
            if cur:
                chunks.append("".join(cur))
            ok = True
            first = int(args[args.index("--from") + 1]) if "--from" in args else 0      # step numbers as in '#%% N ...'
            last = int(args[args.index("--to") + 1]) if "--to" in args else 10 ** 6
            for i, ch in enumerate(chunks):
                head = ch.splitlines()[0] if ch.strip() else ""
                num = head.split()[1] if head.startswith("#%%") and len(head.split()) > 1 else str(i)
                if num.isdigit() and not (first <= int(num) <= last):
                    continue
                print(f"--- step {i + 1}/{len(chunks)} {head}")
                if not send(ch):
                    ok = False
                    break
        else:
            ok = send(src)
    sys.exit(0 if ok else 1)
