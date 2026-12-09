"""Render the yumabench demo video (1080p, ~85s) from the real run outputs."""

import json
import os
import subprocess

from PIL import Image, ImageDraw, ImageFont

W, H = 1920, 1080
BG = (12, 15, 20)
INK = (236, 240, 245)
MUTED = (140, 152, 170)
ACCENT = (86, 148, 255)
GREEN = (60, 200, 140)
RED = (240, 96, 92)
AMBER = (245, 176, 66)

MONO = "/usr/share/fonts/truetype/liberation/LiberationMono-Regular.ttf"
MONOB = "/usr/share/fonts/truetype/liberation/LiberationMono-Bold.ttf"
SANS = "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf"
SANSB = "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"


def f(path, size):
    return ImageFont.truetype(path, size)


def frame():
    img = Image.new("RGB", (W, H), BG)
    return img, ImageDraw.Draw(img)


def text(d, xy, s, font, fill=INK, anchor="la"):
    d.text(xy, s, font=font, fill=fill, anchor=anchor)


def title_card():
    img, d = frame()
    d.rectangle([0, 0, W, 8], fill=ACCENT)
    text(d, (120, 360), "yumabench", f(SANSB, 120))
    text(d, (124, 500), "stress-test a Bittensor subnet's incentive mechanism", f(SANS, 44), MUTED)
    text(d, (124, 556), "before you burn TAO on it", f(SANS, 44), MUTED)
    text(d, (124, 700), "offline  ·  verified against mainnet  ·  adversarial by design", f(MONO, 30), ACCENT)
    text(d, (124, 980), "2026 Bittensor Global Hackathon · Track 2", f(MONO, 26), MUTED)
    return img


def step_card(idx, heading, cmd, lines, caption):
    img, d = frame()
    text(d, (120, 90), f"0{idx}", f(MONOB, 40), ACCENT)
    text(d, (200, 90), heading, f(SANSB, 52))
    d.rounded_rectangle([120, 200, W - 120, 860], 18, fill=(20, 25, 33), outline=(40, 48, 60), width=2)
    y = 240
    text(d, (160, y), "$ " + cmd, f(MONOB, 30), GREEN)
    y += 70
    for ln, col in lines:
        text(d, (160, y), ln, f(MONO, 28), col)
        y += 44
    if y > 840:
        raise SystemExit("too many lines")
    text(d, (120, 940), caption, f(SANS, 34), MUTED)
    return img


def table_card(heading, cols, rows, caption, widths):
    img, d = frame()
    text(d, (120, 90), heading, f(SANSB, 52))
    x0, y = 120, 230
    for c, w in zip(cols, widths):
        text(d, (x0, y), c, f(SANSB, 28), MUTED)
        x0 += w
    y += 46
    d.line([120, y, W - 120, y], fill=(48, 56, 70), width=2)
    y += 24
    for r in rows:
        x = 120
        for cell, w in zip(r, widths):
            col = INK
            if isinstance(cell, tuple):
                cell, col = cell
            text(d, (x, y), cell, f(MONO, 28), col)
            x += w
        y += 54
    text(d, (120, 940), caption, f(SANS, 34), MUTED)
    return img


def bars_card(heading, data, caption):
    img, d = frame()
    text(d, (120, 90), heading, f(SANSB, 52))
    y = 230
    vmax = max(v for _, v, _ in data)
    for name, val, col in data:
        text(d, (120, y + 6), name, f(MONOB, 34), INK)
        bw = int((W - 700) * val / vmax)
        d.rounded_rectangle([460, y, 460 + max(4, bw), y + 46], 8, fill=col)
        text(d, (480 + max(4, bw), y + 8), f"{val:.1f}%", f(MONOB, 30), INK)
        y += 96
    text(d, (120, 940), caption, f(SANS, 34), MUTED)
    return img


def closing():
    img, d = frame()
    d.rectangle([0, 0, W, 8], fill=ACCENT)
    text(d, (120, 330), "who it is for", f(SANSB, 64))
    rows = [
        ("new subnet teams", "a pre-launch audit of the mechanism"),
        ("subnet owners", "which hyper-parameter cuts copier share"),
        ("validators & miners", "which subnet pays an honest participant"),
        ("analysts", "mechanism risk as a line item"),
    ]
    y = 450
    for a, b in rows:
        text(d, (120, y), a, f(MONOB, 34), ACCENT)
        text(d, (620, y), b, f(SANS, 34), INK)
        y += 78
    text(d, (120, 860), "github.com/drchamchi2-oss/yumabench", f(MONO, 34), GREEN)
    text(d, (120, 920), "MIT · 19 tests · one dependency (numpy)", f(MONO, 26), MUTED)
    return img


def main():
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    data = json.load(open(os.path.join(here, "reports", "report_data.json")))
    fid = data["fidelity"]
    attacks = data["attacks"]
    mechs = data["mechanisms"]

    scenes = []
    scenes.append((title_card(), 6))

    scenes.append((step_card(
        1, "freeze a real subnet",
        "yumabench fetch --netuid 1 --out snap_1.json",
        [("connected  wss://entrypoint-finney.opentensor.ai:443", GREEN),
         ("block 9682253   netuid 1   uids 256", MUTED),
         ("validator permits   10", INK),
         ("staked uids          25", INK),
         ("weights rows         10", INK),
         ("snapshot written     examples/snap_1.json   (24 KB)", GREEN)],
        "one file holds everything the epoch needs - portable, no chain afterwards"), 9))

    scenes.append((step_card(
        2, "recompute the epoch, then check it",
        "yumabench check --snapshot snap_1.json",
        [("Consensus   exact 100.0%   MAE 0.012 u16   spearman 1.000000", GREEN),
         ("Incentive   exact  98.4%   MAE 0.130 u16   spearman 1.000000", GREEN),
         ("Dividends   exact  96.5%   MAE 7.336 u16   spearman 0.999993", GREEN),
         ("", INK),
         ("residual = stake moved in the 28 blocks since the last epoch", MUTED),
         ("consensus is exact: it only changes when a validator rewrites weights", MUTED)],
        "the second implementation is scored against what the chain actually stored"), 11))

    rows = []
    for s in attacks:
        share = f"{100*s['final_attacker_share']:.0f}%"
        col = RED if s["final_attacker_share"] > 0.5 else (AMBER if s["final_attacker_share"] > 0.05 else GREEN)
        rows.append([
            s["scenario"],
            (share, col),
            f"{s['attacker_roi']:.2f} / {s['honest_roi']:.2f}",
            f"{s['validator_attacker_share']*100:.0f}%",
            f"{s['final_gini']:.2f}",
        ])
    scenes.append((table_card(
        "3 · attack matrix - 30 epochs each",
        ["scenario", "miner emission → attacker", "ROI attacker / honest", "validator div. → attacker", "Gini"],
        rows,
        "the same mechanism, six different adversaries: who actually gets paid?",
        [400, 400, 340, 360, 140]), 13))

    mech = {m["mechanism"]: m for m in mechs}
    scenes.append((bars_card(
        "4 · same copier, four reward rules",
        [("yuma (chain default)", 100 * mech["yuma"]["final_gini"], AMBER),
         ("concave  r^0.5", 100 * mech["concave"]["final_gini"], GREEN),
         ("threshold 2%", 100 * mech["threshold"]["final_gini"], RED),
         ("top-k 25%", 100 * mech["topk"]["final_gini"], RED)],
        "Gini of miner emission under a copier population - lower is fairer"), 11))

    scenes.append((step_card(
        5, "the number that matters",
        "consensus-copying validators, 30 epochs",
        [("copier dividend per unit stake   +25.7%  vs honest", RED),
         ("and the gap grows every epoch (bonds compound)", MUTED),
         ("", INK),
         ("a validator that never evaluates a single miner", INK),
         ("out-earns the validators that do.", INK),
         ("", INK),
         ("that is the structural reason evaluation is under-supplied.", ACCENT)],
        "this is the kind of thing a metagraph tells you weeks too late"), 10))

    scenes.append((closing(), 9))

    frames_dir = os.path.join(here, "demo", "frames")
    os.makedirs(frames_dir, exist_ok=True)
    for i, (img, _) in enumerate(scenes):
        img.save(os.path.join(frames_dir, f"scene_{i:02d}.png"))

    # encode one short clip per scene, then concatenate without re-encoding
    seg_dir = os.path.join(here, "demo", "segments")
    os.makedirs(seg_dir, exist_ok=True)
    segs = []
    for i, (_, secs) in enumerate(scenes):
        seg = os.path.join(seg_dir, f"seg_{i:02d}.mp4")
        subprocess.run([
            "ffmpeg", "-y", "-loop", "1", "-framerate", "30", "-t", str(secs),
            "-i", os.path.join(frames_dir, f"scene_{i:02d}.png"),
            "-vf", "scale=1920:1080,format=yuv420p", "-c:v", "libx264",
            "-preset", "veryfast", "-crf", "22", "-threads", "2", "-g", "60",
            "-pix_fmt", "yuv420p", seg,
        ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        segs.append(seg)
    listfile = os.path.join(here, "demo", "segments.txt")
    with open(listfile, "w") as fh:
        for seg in segs:
            fh.write(f"file '{seg}'\n")
    out = os.path.join(here, "demo", "yumabench_demo.mp4")
    subprocess.run([
        "ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", listfile,
        "-c", "copy", "-movflags", "+faststart", out,
    ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    print("wrote", out, os.path.getsize(out) // 1024, "KB")


if __name__ == "__main__":
    main()
