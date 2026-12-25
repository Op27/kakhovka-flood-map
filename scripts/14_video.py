"""Short silent video of the flood by date (1080 x 1350, MP4) for LinkedIn.

Input : content/common.json, content/video.json, templates/video.html.j2, tables and base.gpkg (see report_lib)
Output: outputs/linkedin/kakhovka_flood.mp4, outputs/linkedin/video_cover.png (9 June, for the thumbnail)

Usage:
    python scripts/14_video.py
"""
import pathlib
import sys
import tempfile

import imageio_ffmpeg
import numpy as np
from PIL import Image

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import report_lib as R  # noqa: E402

OUT = R.ROOT / "outputs" / "linkedin"
FPS, FADE = 25, 0.5                                # frames per second, cross-fade in seconds
HEAD = 234                                         # height of band + date heading in px (templates/video.html.j2)
HOLD = [2.0, 1.8, 1.8, 1.8, 1.8, 2.4, 5.5]         # seconds: before, five dates, closing figures

if __name__ == "__main__":
    n = R.numbers()
    dates = [{**d, "label": d["label"] + ("*" if d["id"] == "s2_0613" else "")} for d in n["raw"]["dates"]]
    few = {t: R.TOWNS[t] for t in ("Kherson", "Oleshky", "Nova Kakhovka")}
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        pdf = pathlib.Path(tmp) / "frames.pdf"
        R.to_pdf(R.render("video.html.j2", "video", m=R.Maps(), n=n, dates=dates, few=few, top=max(d["total"] for d in dates)), pdf)
        pages = R.to_png(pdf, f"{tmp}/f{{i}}.png", 96)
        assert pages == len(HOLD), f"{pages} pages instead of {len(HOLD)}"
        still = [np.asarray(Image.open(f"{tmp}/f{i + 1}.png").convert("RGB").resize((1080, 1350))).astype(np.float32) for i in range(pages)]
        Image.open(f"{tmp}/f4.png").save(OUT / "video_cover.png")
    writer = imageio_ffmpeg.write_frames(str(OUT / "kakhovka_flood.mp4"), (1080, 1350), fps=FPS, codec="libx264", quality=None,
                                         output_params=["-crf", "18", "-preset", "medium", "-movflags", "+faststart"], macro_block_size=2)
    writer.send(None)
    for i, (img, hold) in enumerate(zip(still, HOLD)):
        frame = img.astype(np.uint8).tobytes()
        for _ in range(round(hold * FPS)):
            writer.send(frame)
        if i + 1 < len(still):
            steps = round(FADE * FPS)
            for s in range(1, steps + 1):
                a = s / (steps + 1)
                mix = img * (1 - a) + still[i + 1] * a
                if i + 2 < len(still):  # between dates the heading switches at once, so two dates never overlap
                    mix[:HEAD] = (img if a < 0.5 else still[i + 1])[:HEAD]
                writer.send(mix.astype(np.uint8).tobytes())
    writer.close()
    print(f"video written, {sum(HOLD) + FADE * (len(HOLD) - 1):.1f} s")
