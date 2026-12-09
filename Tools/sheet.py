# Contact sheet of images (stills or clip frames) through ffmpeg xstack:  python sheet.py out.jpg cols img1 img2 ...
import subprocess, sys, imageio_ffmpeg

FF = imageio_ffmpeg.get_ffmpeg_exe()


def sheet(out, cols, imgs, w=640):
    h = w * 9 // 16
    args = [FF, "-y", "-loglevel", "error"]
    for i in imgs:
        args += ["-i", i]
    n = len(imgs)
    rows = (n + cols - 1) // cols
    parts = []
    for k in range(n):
        parts.append(f"[{k}:v]scale={w}:{h},setsar=1[v{k}]")
    # pad the grid with black tiles
    pads = rows * cols - n
    for k in range(pads):
        parts.append(f"color=black:s={w}x{h}:d=1[p{k}]")
    labels = [f"[v{k}]" for k in range(n)] + [f"[p{k}]" for k in range(pads)]
    layout = "|".join(f"{(k % cols) * w}_{(k // cols) * h}" for k in range(rows * cols))
    parts.append("".join(labels) + f"xstack=inputs={rows * cols}:layout={layout}[out]")
    args += ["-filter_complex", ";".join(parts), "-map", "[out]", "-frames:v", "1", "-q:v", "3", out]
    subprocess.run(args, check=True)


if __name__ == "__main__":
    sheet(sys.argv[1], int(sys.argv[2]), sys.argv[3:])
