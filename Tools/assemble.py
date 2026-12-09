# Cuts the demo trailer from recorded clips (G:/GTA Egypt/Video/frames/<clip>/f_00000.jpg, 30 fps), the cards
# (G:/GTA Egypt/Video/cards/*.png) and the music (G:/GTA Egypt/Video/music/Trailer_Theme.ogg).
#   python assemble.py            -> G:/GTA Egypt/Video/HeroesOfEgypt_Trailer.mp4
# Every shot is rendered to its own short mp4 first (trim, grade, caption overlay), then they are joined with
# cross-dissolves (xfade) or hard cuts, and the music goes underneath.
import json, os, subprocess, sys
import imageio_ffmpeg

FF = imageio_ffmpeg.get_ffmpeg_exe()
V = "G:/GTA Egypt/Video"
FR = V + "/frames"
CARDS = V + "/cards"
TMP = V + "/_parts"
FPS = 30
GRADE = "eq=contrast=1.06:saturation=1.14:gamma=0.98,colorbalance=rs=0.03:gs=0.01:bs=-0.03:rm=0.02:bm=-0.02,vignette=angle=PI/5"


def sh(args):
    r = subprocess.run(args, capture_output=True, text=True)
    if r.returncode != 0:
        print(" ".join(args)[:600]); print(r.stderr[-2500:]); sys.exit(1)


def part(i, s):
    """One shot -> _parts/NN.mp4 of exactly s['dur'] seconds."""
    out = f"{TMP}/{i:02d}.mp4"
    dur = s["dur"]
    args = [FF, "-y", "-loglevel", "error"]
    if "clip" in s:
        start = s.get("start", 0.0)
        speed = s.get("speed", 1.0)
        have = len([f for f in os.listdir(f"{FR}/{s['clip']}") if f.endswith(".jpg")]) / FPS - start
        if have < dur * speed:                 # a short clip: slow it a little (never below 0.75x) to fill its slot
            speed = max(0.75, have / dur)
            print(f"  {s['clip']}: {have:.2f} s recorded for a {dur:.2f} s slot -> speed {speed:.2f}")
        args += ["-framerate", str(FPS), "-start_number", str(int(round(start * FPS))), "-i", f"{FR}/{s['clip']}/f_%05d.jpg"]
        v = f"[0:v]setpts={1.0 / speed:.4f}*PTS,fps={FPS},"
        if s.get("crop"):   # [x, y, w, h] of the 1920x1080 frame, blown up to full frame (e.g. a small UI panel)
            x, y, cw, chh = s["crop"]
            v += f"crop={cw}:{chh}:{x}:{y},"
        v += "scale=1920:1080:flags=lanczos:in_range=pc:out_range=tv,setsar=1"
        if s.get("zoom"):   # slow push-in, e.g. 1.08 = 8 % over the shot
            z = s["zoom"]; n = int(dur * FPS)
            v += f",zoompan=z='1+({z}-1)*on/{n}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d=1:s=1920x1080:fps={FPS}"
        if s.get("lift"):   # brighten a dark night shot: gamma up, a little brightness
            v += f",eq=gamma={s['lift']}:brightness=0.03"
        if not s.get("nograde"):
            v += "," + GRADE
    else:   # a card on black
        args += ["-f", "lavfi", "-i", f"color=black:s=1920x1080:r={FPS}:d={dur}"]
        v = "[0:v]setsar=1"
    v += f",tpad=stop_mode=clone:stop_duration={dur},trim=duration={dur},setpts=PTS-STARTPTS"
    labels = "[base]"
    graph = [v + labels]
    k = 1
    for ov in s.get("over", []):          # overlays: {"png": name, "t0": s, "t1": s, "fade": s}
        args += ["-loop", "1", "-framerate", str(FPS), "-i", f"{CARDS}/{ov['png']}.png"]
        t0 = ov.get("t0", 0.0); t1 = ov.get("t1", dur); f = ov.get("fade", 0.5)
        fade = f"[{k}:v]format=rgba,trim=duration={dur},fade=t=in:st={t0}:d={f}:alpha=1,fade=t=out:st={max(t0, t1 - f)}:d={f}:alpha=1[o{k}]"
        graph.append(fade)
        graph.append(f"{labels}[o{k}]overlay=0:0:shortest=1[b{k}]")
        labels = f"[b{k}]"; k += 1
    graph.append(f"{labels}format=yuv420p[out]")
    args += ["-filter_complex", ";".join(graph), "-map", "[out]", "-t", str(dur), "-r", str(FPS),
             "-c:v", "libx264", "-preset", "medium", "-crf", "16", "-an", out]
    sh(args)
    return out


def assemble(edl, music, out, xfade=0.45):
    os.makedirs(TMP, exist_ok=True)
    parts = [part(i, s) for i, s in enumerate(edl)]
    # join: s["cut"] = True -> a hard cut into this shot, else a dissolve (or s["trans"] = an xfade transition name)
    args = [FF, "-y", "-loglevel", "error"]
    for p in parts:
        args += ["-i", p]
    graph = []
    cur = "[0:v]"; t = edl[0]["dur"]
    for i in range(1, len(parts)):
        s = edl[i]
        d = 0.04 if s.get("cut") else s.get("xd", xfade)
        tr = "fade" if s.get("cut") else s.get("trans", "fade")
        off = t - d
        graph.append(f"{cur}[{i}:v]xfade=transition={tr}:duration={d}:offset={off:.3f}[x{i}]")
        cur = f"[x{i}]"; t = off + s["dur"]
    total = t
    args += ["-i", music]
    graph.append(f"[{len(parts)}:a]atrim=duration={total:.3f},loudnorm=I=-14:TP=-1.5:LRA=11,aresample=48000,afade=t=in:d=0.3,afade=t=out:st={total - 2.5:.3f}:d=2.5[a]")
    graph.append(f"{cur}fade=t=in:d=0.8,fade=t=out:st={total - 1.2:.3f}:d=1.2,format=yuv420p[v]")
    args += ["-filter_complex", ";".join(graph), "-map", "[v]", "-map", "[a]", "-c:v", "libx264", "-preset", "slow",
             "-crf", "20", "-pix_fmt", "yuv420p", "-color_range", "tv", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", out]
    sh(args)
    print(f"{out}: {total:.1f} s, {len(parts)} shots")
    return total


if __name__ == "__main__":
    edl = json.load(open(sys.argv[1] if len(sys.argv) > 1 else V + "/edl.json", encoding="utf-8"))
    assemble(edl["shots"], edl.get("music", V + "/music/Trailer_Theme.ogg"), edl.get("out", V + "/HeroesOfEgypt_Trailer.mp4"))
