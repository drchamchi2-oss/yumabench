"""
yumabench.cli — command line entry point.

    python -m yumabench.cli fetch   --netuid 1 --out examples/snap_1.json
    python -m yumabench.cli check   --snapshot examples/snap_1.json
    python -m yumabench.cli run     --scenario consensus_copying --mechanism yuma
    python -m yumabench.cli matrix
    python -m yumabench.cli compare --scenario copier_miner
    python -m yumabench.cli report  --out reports/report.html
"""

from __future__ import annotations

import argparse
import json
import os
import time

from . import __version__, chain, report, scenarios, sim, validate

ATTACKS = ["mainnet_like", "consensus_copying", "collusion_ring", "sybil_farm",
           "copier_miner", "stake_capture"]


def _outdir(path: str) -> str:
    os.makedirs(path, exist_ok=True)
    return path


def cmd_fetch(args):
    snap = chain.fetch_sync(args.netuid, args.out, url=args.rpc)
    print(json.dumps({
        "netuid": snap["netuid"], "n": snap["n"], "block": snap["source"]["block"],
        "out": args.out,
    }, indent=1))


def cmd_check(args):
    snap = chain.load(args.snapshot)
    v = validate.validate(snap)
    print(json.dumps(v, indent=1))
    print(validate.verdict(v))


def cmd_run(args):
    scn = scenarios.ALL[args.scenario]()
    scn.mechanism = args.mechanism
    scn.epochs = args.epochs
    out = sim.run(scn)
    path = os.path.join(_outdir(args.outdir), f"run_{args.scenario}_{args.mechanism}.json")
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=1)
    s = out["summary"]
    print(f"{s['scenario']:18s} {s['mechanism']:10s} attacker_share={s['final_attacker_share']:.3f} "
          f"attacker_roi={s['attacker_roi']:.2f} honest_roi={s['honest_roi']:.2f} "
          f"gini={s['final_gini']:.3f} ic_ok={s['ic_ok']}  -> {path}")


def cmd_matrix(args):
    rows = []
    for name in ATTACKS:
        scn = scenarios.ALL[name]()
        scn.epochs = args.epochs
        rows.append(sim.run(scn)["summary"])
        s = rows[-1]
        print(f"{name:18s} attacker_share={s['final_attacker_share']:.3f} val_attacker={s['validator_attacker_share']:.3f} "
              f"attacker_roi={s['attacker_roi']:.2f} honest_roi={s['honest_roi']:.2f} "
              f"gini={s['final_gini']:.3f} ic_ok={s['ic_ok']}")
    path = os.path.join(_outdir(args.outdir), "matrix.json")
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(rows, fh, indent=1)
    print("->", path)


def cmd_compare(args):
    rows = sim.compare(scenarios.ALL[args.scenario]())
    for s in rows:
        print(f"{s['mechanism']:10s} attacker_share={s['final_attacker_share']:.3f} "
              f"attacker_roi={s['attacker_roi']:.2f} honest_roi={s['honest_roi']:.2f} "
              f"gini={s['final_gini']:.3f} ic_ok={s['ic_ok']}")
    path = os.path.join(_outdir(args.outdir), f"compare_{args.scenario}.json")
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(rows, fh, indent=1)
    print("->", path)


def cmd_report(args):
    fidelity = None
    if args.snapshot and os.path.exists(args.snapshot):
        fidelity = validate.validate(chain.load(args.snapshot))
    attack_rows, histories = [], {}
    for name in ATTACKS:
        out = sim.run(scenarios.ALL[name]())
        attack_rows.append(out["summary"])
        histories[name] = out
    mechanism_rows = sim.compare(scenarios.ALL["copier_miner"]())
    html_text = report.build(
        fidelity, attack_rows, mechanism_rows, histories,
        {"generated": report.now(), "tool": "yumabench", "version": __version__},
    )
    path = report.write(args.out, html_text)
    with open(os.path.join(os.path.dirname(path) or ".", "report_data.json"), "w", encoding="utf-8") as fh:
        json.dump({"fidelity": fidelity, "attacks": attack_rows,
                   "mechanisms": mechanism_rows}, fh, indent=1)
    print("->", path)


def main(argv=None):
    p = argparse.ArgumentParser(prog="yumabench", description="offline incentive-mechanism sandbox for Bittensor subnets")
    p.add_argument("--version", action="version", version=__version__)
    sub = p.add_subparsers(dest="cmd", required=True)

    f = sub.add_parser("fetch", help="freeze a live subnet into a snapshot")
    f.add_argument("--netuid", type=int, default=1)
    f.add_argument("--out", default="examples/snap.json")
    f.add_argument("--rpc", default=chain.DEFAULT_RPC)
    f.set_defaults(func=cmd_fetch)

    c = sub.add_parser("check", help="recompute an epoch and score it against the chain")
    c.add_argument("--snapshot", required=True)
    c.set_defaults(func=cmd_check)

    r = sub.add_parser("run", help="run one scenario")
    r.add_argument("--scenario", choices=ATTACKS, default="consensus_copying")
    r.add_argument("--mechanism", default="yuma")
    r.add_argument("--epochs", type=int, default=30)
    r.add_argument("--outdir", default="reports")
    r.set_defaults(func=cmd_run)

    m = sub.add_parser("matrix", help="run every attack scenario under Yuma")
    m.add_argument("--epochs", type=int, default=30)
    m.add_argument("--outdir", default="reports")
    m.set_defaults(func=cmd_matrix)

    cmp_p = sub.add_parser("compare", help="compare mechanisms under one scenario")
    cmp_p.add_argument("--scenario", choices=ATTACKS, default="copier_miner")
    cmp_p.add_argument("--outdir", default="reports")
    cmp_p.set_defaults(func=cmd_compare)

    rp = sub.add_parser("report", help="build the HTML report")
    rp.add_argument("--snapshot", default="examples/snap_1.json")
    rp.add_argument("--out", default="reports/yumabench_report.html")
    rp.set_defaults(func=cmd_report)

    args = p.parse_args(argv)
    t = time.time()
    args.func(args)
    if args.cmd in ("matrix", "report"):
        print(f"done in {time.time() - t:.1f}s")


if __name__ == "__main__":
    main()
