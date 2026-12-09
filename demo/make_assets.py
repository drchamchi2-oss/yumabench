"""Build the submission assets: a logo (512x512) and a 6-slide pitch deck PDF."""

import os

from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(HERE, "demo")
SANSB = "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"
SANS = "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf"
MONO = "/usr/share/fonts/truetype/liberation/LiberationMono-Regular.ttf"
MONOB = "/usr/share/fonts/truetype/liberation/LiberationMono-Bold.ttf"

BG = (12, 15, 20)
INK = (236, 240, 245)
MUTED = (140, 152, 170)
ACCENT = (86, 148, 255)
GREEN = (60, 200, 140)
RED = (240, 96, 92)


def logo():
    img = Image.new("RGB", (512, 512), BG)
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([16, 16, 496, 496], 96, outline=(40, 48, 60), width=3)
    # three stake-weighted bars + a median line: the mark of the tool
    bars = [(150, 130), (250, 60), (350, 105)]
    for x, h in bars:
        d.rounded_rectangle([x - 26, 400 - h, x + 26, 400], 12, fill=ACCENT)
    d.line([90, 300, 430, 300], fill=GREEN, width=8)
    d.text((150, 430), "yumabench", font=ImageFont.truetype(SANSB, 62), fill=INK)
    img.save(os.path.join(OUT, "logo.png"))
    return img


def slide(title, lines, foot=None):
    W, H = 1920, 1080
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, W, 10], fill=ACCENT)
    d.text((110, 90), title, font=ImageFont.truetype(SANSB, 68), fill=INK)
    y = 240
    for text, size, colour, gap in lines:
        font = ImageFont.truetype(MONO if size < 40 and text.startswith((" ", "yuma", "python", "github")) else SANS, size)
        d.text((110, y), text, font=font, fill=colour)
        y += gap
    if foot:
        d.text((110, 1000), foot, font=ImageFont.truetype(MONO, 26), fill=MUTED)
    return img


def deck():
    slides = []
    slides.append(slide("yumabench", [
        ("Stress-test a Bittensor subnet's incentive mechanism", 44, MUTED, 70),
        ("before you burn TAO on it.", 44, MUTED, 120),
        ("offline · verified against mainnet · adversarial by design", 34, ACCENT, 60),
    ], "2026 Bittensor Global Hackathon · Track 2 · github.com/drchamchi2-oss/yumabench"))

    slides.append(slide("1 · The problem", [
        ("A subnet launch is an untested economy.", 40, INK, 80),
        ("registration TAO · 18% owner cut · weeks of recruiting", 32, MUTED, 90),
        ("Nobody tests who actually gets paid — because testing on-chain", 34, INK, 50),
        ("costs a tempo per experiment and a spreadsheet cannot model Yuma.", 34, INK, 110),
        ("So teams find out weeks later that", 34, MUTED, 60),
        ("validators copy consensus, copiers out-earn creators, rings capture the pool.", 32, RED, 60),
    ], "the failure is structural, not incidental"))

    slides.append(slide("2 · What it is", [
        ("1  freeze    yumabench fetch --netuid 1   → portable snapshot", 34, INK, 70),
        ("2  recompute epoch engine re-implemented from pallets/subtensor", 34, INK, 70),
        ("3  verify    scored against the chain's own stored vectors", 34, INK, 70),
        ("4  attack    six adversarial populations, 30 epochs, <1 s", 34, INK, 70),
        ("5  decide    four reward rules compared under the same adversary", 34, INK, 90),
        ("one dependency (numpy) · 19 tests · MIT", 30, ACCENT, 60),
    ], "the whole loop runs offline on a laptop"))

    slides.append(slide("3 · Evidence", [
        ("fidelity vs mainnet subnet 1", 34, MUTED, 60),
        ("Consensus 100.0%   Incentive 98.4%   Dividends 96.5%   (±1 u16)", 32, GREEN, 90),
        ("what the scenarios already show", 34, MUTED, 60),
        ("consensus copying pays +25.7% dividend per unit stake, and compounds", 30, INK, 56),
        ("a ring with >1-kappa stake takes 100% of miner emission", 30, INK, 56),
        ("a copier miner earns 6x per unit cost under the default rule", 30, INK, 56),
        ("top-k and threshold make copying worse; concave cuts copier share and Gini", 30, INK, 60),
    ], "numbers, not assertions"))

    slides.append(slide("4 · Who pays", [
        ("new subnet teams     a pre-launch audit of the mechanism", 34, INK, 76),
        ("subnet owners        which hyper-parameter cuts copier share", 34, INK, 76),
        ("validators & miners  which subnet pays an honest participant best", 34, INK, 76),
        ("analysts and funds   mechanism risk as a line item", 34, INK, 100),
        ("model: paid audit per launch + subscription for parameter sweeps,", 30, ACCENT, 50),
        ("open-source tool as the top of the funnel", 30, ACCENT, 60),
    ], "the artefact an audit delivers is already what v0.1 produces"))

    slides.append(slide("5 · Roadmap", [
        ("v0.2  commit-reveal timing + Yuma3 exactness; hyper-parameter Pareto sweep", 32, INK, 70),
        ("v0.3  live mode: alert when a copier advantage or ring stake crosses a line", 32, INK, 70),
        ("v1.0  a reference Validator scoring module + the simulation that justifies it", 32, INK, 100),
        ("github.com/drchamchi2-oss/yumabench", 36, GREEN, 60),
        ("demo: youtu.be/q-7UIHhEMY0", 30, MUTED, 60),
    ], "every step is developable without a chain, which is why it can be trusted"))
    out = os.path.join(OUT, "yumabench_pitch.pdf")
    slides[0].save(out, save_all=True, append_images=slides[1:], resolution=150.0)
    return out


if __name__ == "__main__":
    logo()
    print(deck())
