#!/usr/bin/env python3
"""
Render a Claude Wrapped page (made by render_wrapped.py) into a vertical MP4 with its music.

The page is filmed frame by frame on a virtual clock, so every animation is smooth no matter how slow the
machine is, and each slide change lands on a musical bar. The soundtrack is the page's own synthesized
tech house loop, rendered offline, so picture and sound match exactly.

Needs: python playwright (pip install playwright && playwright install chromium) and ffmpeg.

Usage:
  python3 render_video.py claude-wrapped-2026.html claude-wrapped-2026.mp4
  python3 render_video.py page.html out.mp4 --size 720x1280 --no-music
"""
import argparse
import base64
import os
import platform
import shutil
import subprocess
import sys
import tempfile

# how long each slide stays on screen, in bars of music (1 bar at 124 bpm = 1.94 s)
BARS = {"intro": 2, "statement": 2, "stat": 2, "list": 3, "bars": 2, "months": 2, "hours": 2,
        "mosaic": 3, "archetype": 3, "text": 2, "quote": 2, "summary": 4}

SYNC_JS = """
(() => {
  const born = new WeakMap();
  // CSS animations and transitions run on the real clock; pin them to the virtual one.
  window.__syncAnims = (vt) => {
    for (const a of document.getAnimations()) {
      if (!born.has(a)) { born.set(a, vt); a.pause(); }
      a.currentTime = vt - born.get(a);
    }
  };
})();
"""


def ffmpeg_scene(path, fps, fade_in=0.0, fade_out_at=None):
    vf = ["format=yuv420p"]
    if fade_in:
        vf.append(f"fade=t=in:st=0:d={fade_in}")
    if fade_out_at is not None:
        vf.append(f"fade=t=out:st={fade_out_at:.3f}:d=1.2")
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "image2pipe", "-framerate", str(fps), "-c:v", "mjpeg", "-i", "-",
           "-vf", ",".join(vf), "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p",
           "-r", str(fps), "-movflags", "+faststart", path]
    return subprocess.Popen(cmd, stdin=subprocess.PIPE)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("html")
    ap.add_argument("out")
    ap.add_argument("--fps", type=int, default=30)
    ap.add_argument("--size", default="1080x1920", help="WIDTHxHEIGHT, vertical 9:16 recommended")
    ap.add_argument("--no-music", action="store_true")
    ap.add_argument("--software-gl", action="store_true", help="Force software WebGL (default on Linux)")
    ap.add_argument("--work", help="Folder for intermediate scenes; rerunning with the same folder resumes")
    a = ap.parse_args()

    if not shutil.which("ffmpeg"):
        sys.exit("ffmpeg not found")
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        sys.exit("pip install playwright && playwright install chromium")

    W, H = (int(x) for x in a.size.lower().split("x"))
    scale = 3 if W >= 1000 else 2
    work = a.work or tempfile.mkdtemp(prefix="wrapped-video-")
    os.makedirs(work, exist_ok=True)
    args = []
    if a.software_gl or platform.system() == "Linux":
        args = ["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"]

    with sync_playwright() as p:
        browser = p.chromium.launch(args=args)
        page = browser.new_page(viewport={"width": W // scale, "height": H // scale}, device_scale_factor=scale)
        page.clock.install(time=0)
        page.add_init_script(SYNC_JS)
        page.goto("file://" + os.path.abspath(a.html))
        page.evaluate("document.fonts.ready.then(() => true)")
        page.evaluate("document.body.classList.add('recording')")
        cdp = page.context.new_cdp_session(page)

        def shot():  # CDP capture is much faster than page.screenshot for this many frames
            r = cdp.send("Page.captureScreenshot", {"format": "jpeg", "quality": 92, "optimizeForSpeed": True,
                                                     "captureBeyondViewport": False,
                                                     "clip": {"x": 0, "y": 0, "width": W // scale, "height": H // scale, "scale": scale}})
            return base64.b64decode(r["data"])
        kinds = page.evaluate("__wrapped.kinds()")
        bar = page.evaluate("__wrapped.bar")
        bars = [BARS.get(k, 2) for k in kinds]
        total = sum(bars) * bar
        print(f"{len(kinds)} slides · {sum(bars)} bars · {total:.1f}s at {W}x{H} {a.fps}fps", flush=True)

        wav = os.path.join(work, "music.wav")
        if not a.no_music and not os.path.exists(wav):
            with open(wav, "wb") as f:
                f.write(base64.b64decode(page.evaluate("s => __wrapped.renderAudio(s)", total)))

        scenes, frame, vt = [], 0, 0
        start = 0.0
        for i, nb in enumerate(bars):
            end = start + nb * bar
            n_frames = round(end * a.fps) - round(start * a.fps)
            last = i == len(bars) - 1
            tmp = os.path.join(work, f"scene_{i:02d}.tmp.mp4")
            final = tmp.replace(".tmp.mp4", ".mp4")
            if os.path.exists(final):  # resume: jump the page to the end of this scene without filming it
                if i > 0:
                    page.evaluate(f"__wrapped.go({i})")
                frame += n_frames
                target = round(frame * 1000 / a.fps)
                page.clock.fast_forward(target - vt)
                vt = target
                page.evaluate(f"__syncAnims({vt + 60000})")
                scenes.append(final)
                print(f"  scene {i + 1}/{len(bars)} already rendered", flush=True)
                start = end
                continue
            proc = ffmpeg_scene(tmp, a.fps, fade_in=0.4 if i == 0 else 0.0,
                                fade_out_at=(n_frames / a.fps - 1.2) if last else None)
            if i > 0:
                page.evaluate(f"__wrapped.go({i})")
            for _ in range(n_frames):
                target = round(frame * 1000 / a.fps)
                if target > vt:
                    page.clock.run_for(target - vt)
                    vt = target
                page.evaluate(f"__syncAnims({vt})")
                proc.stdin.write(shot())
                frame += 1
            proc.stdin.close()
            if proc.wait() != 0:
                sys.exit(f"ffmpeg failed on scene {i}")
            os.replace(tmp, final)
            scenes.append(final)
            print(f"  scene {i + 1}/{len(bars)} ({kinds[i]}) done", flush=True)
            start = end
        browser.close()

    lst = os.path.join(work, "scenes.txt")
    with open(lst, "w") as f:
        f.writelines(f"file '{s}'\n" for s in scenes)
    silent = os.path.join(work, "video.mp4")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", lst, "-c", "copy", silent], check=True)
    if a.no_music:
        shutil.move(silent, a.out)
    else:
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", silent, "-i", os.path.join(work, "music.wav"),
                        "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-shortest",
                        "-movflags", "+faststart", a.out], check=True)
    if not a.work:
        shutil.rmtree(work, ignore_errors=True)
    print(f"Video → {a.out}")


if __name__ == "__main__":
    main()
