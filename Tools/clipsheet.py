# First / middle / last frame of each recorded clip, one row per clip:  python clipsheet.py out.jpg clip1 clip2 ...
import os, subprocess, sys
import imageio_ffmpeg

FF = imageio_ffmpeg.get_ffmpeg_exe()
FR = "G:/GTA Egypt/Video/frames"


def clipsheet(out, clips):
    args = [FF, "-y", "-loglevel", "error"]
    graph = []
    k = 0
    for c in clips:
        files = sorted(f for f in os.listdir(f"{FR}/{c}") if f.endswith(".jpg"))
        for f in (files[0], files[len(files) // 2], files[-1]):
            args += ["-i", f"{FR}/{c}/{f}"]
            graph.append(f"[{k}:v]scale=480:270,setsar=1[v{k}]"); k += 1
    rows = []
    for r in range(len(clips)):
        graph.append(f"[v{3*r}][v{3*r+1}][v{3*r+2}]hstack=inputs=3[r{r}]"); rows.append(f"[r{r}]")
    graph.append("".join(rows) + (f"vstack=inputs={len(rows)}[out]" if len(rows) > 1 else "null[out]"))
    args += ["-filter_complex", ";".join(graph), "-map", "[out]", "-frames:v", "1", "-q:v", "3", out]
    subprocess.run(args, check=True)


if __name__ == "__main__":
    clipsheet(sys.argv[1], sys.argv[2:])
