"""
yumabench.report — self-contained HTML report (no JS, no external assets).

Judges and subnet teams read the HTML, not the JSON: it shows the fidelity check
against mainnet, the attack matrix, and a mechanism comparison, with inline SVG
charts generated from the run history.
"""

from __future__ import annotations

import html
import json
import time


def _bar_chart(values: list[float], labels: list[str], width: int = 640, height: int = 180,
               color: str = "#4c8bf5", fmt: str = "{:.2f}") -> str:
    if not values:
        return ""
    vmax = max(max(values), 1e-9)
    n = len(values)
    bw = width / max(1, n)
    bars = []
    for i, (v, lab) in enumerate(zip(values, labels)):
        h = (v / vmax) * (height - 40)
        x = i * bw + bw * 0.15
        y = height - 25 - h
        bars.append(
            f'<rect x="{x:.1f}" y="{y:.1f}" width="{bw * 0.7:.1f}" height="{h:.1f}" fill="{color}" rx="2"/>'
            f'<text x="{x + bw * 0.35:.1f}" y="{height - 30:.1f}" font-size="9" fill="#475467" '
            f'transform="rotate(-35 {x + bw * 0.35:.1f} {height - 30:.1f})">{html.escape(lab)}</text>'
            f'<text x="{x + bw * 0.35:.1f}" y="{y - 3:.1f}" font-size="8" fill="#667085" '
            f'text-anchor="middle">{fmt.format(v)}</text>'
        )
    return (f'<svg viewBox="0 0 {width} {height}" width="100%" height="{height}" '
            f'xmlns="http://www.w3.org/2000/svg">'
            f'<line x1="0" y1="{height - 25}" x2="{width}" y2="{height - 25}" stroke="#d0d5dd"/>'
            + "".join(bars) + "</svg>")


def _line_chart(series: list[list[float]], names: list[str], width: int = 640, height: int = 200) -> str:
    colors = ["#4c8bf5", "#f2994a", "#27ae60", "#9b51e0"]
    all_v = [v for s in series for v in s]
    if not all_v:
        return ""
    vmax = max(max(all_v), 1e-9)
    n = max(len(s) for s in series)
    paths = []
    for k, s in enumerate(series):
        pts = []
        for i, v in enumerate(s):
            x = 30 + (width - 40) * i / max(1, n - 1)
            y = height - 25 - (v / vmax) * (height - 45)
            pts.append(f"{x:.1f},{y:.1f}")
        paths.append(f'<polyline fill="none" stroke="{colors[k % len(colors)]}" stroke-width="2" points="{" ".join(pts)}"/>')
    legend = "".join(
        f'<text x="{40 + 120 * k}" y="12" font-size="10" fill="{colors[k % len(colors)]}">■ {html.escape(nm)}</text>'
        for k, nm in enumerate(names)
    )
    return (f'<svg viewBox="0 0 {width} {height}" width="100%" height="{height}" '
            f'xmlns="http://www.w3.org/2000/svg">'
            f'<line x1="30" y1="{height - 25}" x2="{width - 10}" y2="{height - 25}" stroke="#d0d5dd"/>'
            f'<line x1="30" y1="20" x2="30" y2="{height - 25}" stroke="#d0d5dd"/>'
            + "".join(paths) + legend + "</svg>")


def _table(rows: list[list[str]], header: list[str]) -> str:
    th = "".join(f"<th>{html.escape(h)}</th>" for h in header)
    trs = []
    for r in rows:
        trs.append("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>")
    return f'<table><thead><tr>{th}</tr></thead><tbody>{"".join(trs)}</tbody></table>'


def build(fidelity: dict | None, attack_rows: list[dict], mechanism_rows: list[dict],
          histories: dict[str, dict], meta: dict) -> str:
    css = """
    :root{--ink:#101828;--muted:#667085;--line:#e4e7ec;--bg:#fbfcfe;--accent:#4c8bf5}
    *{box-sizing:border-box} body{margin:0;font:15px/1.55 -apple-system,BlinkMacSystemFont,'Segoe UI',Inter,sans-serif;
      color:var(--ink);background:var(--bg)}
    header{padding:36px 40px 20px;border-bottom:1px solid var(--line);background:#fff}
    h1{margin:0 0 6px;font-size:26px;letter-spacing:-.02em}
    h2{margin:34px 0 10px;font-size:19px}
    h3{margin:22px 0 6px;font-size:15px;color:var(--muted);text-transform:uppercase;letter-spacing:.06em}
    main{padding:8px 40px 60px;max-width:1080px}
    p{color:#344054} .muted{color:var(--muted)}
    table{border-collapse:collapse;width:100%;margin:10px 0 18px;font-size:13.5px;background:#fff}
    th,td{border-bottom:1px solid var(--line);padding:7px 9px;text-align:left}
    th{background:#f8fafc;font-weight:600;color:#344054}
    code{background:#f2f4f7;padding:1px 5px;border-radius:4px;font-size:12.5px}
    .pill{display:inline-block;padding:2px 9px;border-radius:999px;font-size:12px;font-weight:600}
    .ok{background:#ecfdf3;color:#027a48}.bad{background:#fef3f2;color:#b42318}
    .card{background:#fff;border:1px solid var(--line);border-radius:12px;padding:18px 20px;margin:14px 0}
    .grid{display:grid;grid-template-columns:1fr 1fr;gap:16px}
    footer{padding:24px 40px;color:var(--muted);font-size:12px;border-top:1px solid var(--line)}
    """
    parts = [
        "<!doctype html><html lang='en'><head><meta charset='utf-8'>",
        "<meta name='viewport' content='width=device-width,initial-scale=1'>",
        "<title>yumabench report</title><style>", css, "</style></head><body>",
        "<header><h1>yumabench — incentive mechanism report</h1>",
        f"<div class='muted'>generated {html.escape(meta.get('generated', ''))} · "
        f"{html.escape(meta.get('tool', 'yumabench'))}</div></header><main>",
    ]

    # fidelity
    if fidelity:
        v = fidelity
        ok = (min([v[k]["exact_share"] for k in ("consensus", "incentive", "dividend")
                   if v.get(k, {}).get("available")] or [0]) >= 0.9)
        pill = f"<span class='pill {'ok' if ok else 'bad'}'>{'fidelity OK' if ok else 'check fidelity'}</span>"
        rows = []
        for name in ("consensus", "incentive", "dividend"):
            d = v.get(name, {})
            if not d.get("available"):
                continue
            rows.append([name, f"{d['exact_share']:.1%}", f"{d['mae_u16']:.2f}",
                         f"{d['max_u16']:.0f}", f"{d['spearman']:.6f}"])
        parts += [
            "<h2>1 · Fidelity against mainnet</h2>",
            f"<p>Recomputed epoch for <b>netuid {v['netuid']}</b> from the same weights, stake and "
            f"permits the chain had at its last epoch, then compared with the vectors the chain stored. {pill}</p>",
            _table(rows, ["vector", "exact share (±1 u16)", "mean abs error (u16)", "max error", "Spearman"]),
            f"<p class='muted'>permitted validators: {v['permitted_validators']} · "
            f"staked uids: {v['staked_uids']} · validator rows with weights: {v['weights_rows']}</p>",
        ]

    # attack matrix
    if attack_rows:
        rows = []
        for s in attack_rows:
            verdict = "<span class='pill ok'>IC holds</span>" if s["ic_ok"] else "<span class='pill bad'>attacker out-earns</span>"
            rows.append([
                html.escape(s["scenario"]), html.escape(s["mechanism"]),
                f"{s['final_attacker_share']:.1%}", f"{s['attacker_roi']:.2f}",
                f"{s['honest_roi']:.2f}", f"{s['final_gini']:.3f}", f"{s['final_top1_share']:.1%}", verdict,
            ])
        parts += [
            "<h2>2 · Attack matrix</h2>",
            "<p>Each row is an independent population run for 30 epochs under the chain's Yuma "
            "consensus. <b>Attacker ROI</b> is emission per unit of attacker cost; <b>honest ROI</b> is "
            "the same for miners that actually do the work. A mechanism is incentive-compatible (IC) "
            "only when honest ROI is at least the attacker's.</p>",
            _table(rows, ["scenario", "mechanism", "attacker emission share", "attacker ROI",
                          "honest ROI", "Gini (miners)", "top-1 share", "verdict"]),
        ]

    # mechanism comparison
    if mechanism_rows:
        rows = []
        for s in mechanism_rows:
            rows.append([
                html.escape(s["mechanism"]), f"{s['final_attacker_share']:.1%}",
                f"{s['attacker_roi']:.2f}", f"{s['honest_roi']:.2f}",
                f"{s['final_gini']:.3f}", f"{s['final_top1_share']:.1%}",
                "<span class='pill ok'>yes</span>" if s["ic_ok"] else "<span class='pill bad'>no</span>",
            ])
        parts += [
            "<h2>3 · Mechanism comparison (same adversary, different reward rule)</h2>",
            "<p>The same copier population is paid under four miner-side transforms layered on Yuma. "
            "The transform that flattens or truncates the reward tail is the one that changes who wins — "
            "this is the dial a subnet team can actually turn.</p>",
            _table(rows, ["mechanism", "attacker emission share", "attacker ROI", "honest ROI",
                          "Gini", "top-1 share", "IC"]),
        ]

    # history charts
    if histories:
        parts.append("<h2>4 · How the attack develops</h2>")
        for name, out in histories.items():
            h = out["history"]
            attacker = [x["attacker_share"] for x in h]
            top1 = [x["top1_share"] for x in h]
            gini = [x["gini_miners"] for x in h]
            parts.append(f"<div class='card'><h3>{html.escape(name)}</h3>")
            parts.append(_line_chart([attacker, top1, gini], ["attacker share", "top-1 share", "Gini"]))
            parts.append("</div>")

    parts += [
        "<h2>5 · What this means for a launch</h2>",
        "<ul>"
        "<li><b>Consensus copying is cheap for validators and expensive for miners.</b> A validator "
        "that republishes last epoch's consensus cannot be clipped below consensus, so it keeps its "
        "dividend while contributing no evaluation. The attacker's share table shows the price of "
        "that in miner emission.</li>"
        "<li><b>Weighted medians bound a minority, not a majority.</b> Once a ring or a single whale "
        "holds more than <code>1 - kappa</code> of active stake it sets consensus for every miner; "
        "the honest validators' weights are then clipped down to the attacker's number.</li>"
        "<li><b>Reward flatness is the main lever.</b> Top-k and threshold mechanisms cut copier and "
        "Sybil revenue; concave transforms keep the tail but reduce the winner-takes-all gap.</li>"
        "<li><b>Sybils are priced by the registration burn and by validator quality floors.</b> With "
        "a quality floor in the validators' scoring, cheap registrations earn nothing; with uniform "
        "or lazy weights they dilute honest miners.</li>"
        "</ul>",
        "<p class='muted'>Numbers are from the bundled scenarios; every run is reproducible from "
        "<code>python -m yumabench.cli run --scenario …</code>. JSON for each run is written next to "
        "this report.</p>",
        "</main><footer>yumabench · offline incentive-mechanism sandbox for Bittensor subnets · "
        f"{html.escape(meta.get('version', ''))}</footer></body></html>",
    ]
    return "".join(parts)


def write(path: str, html_text: str) -> str:
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(html_text)
    return path


def now() -> str:
    return time.strftime("%Y-%m-%d %H:%M:%SZ", time.gmtime())
