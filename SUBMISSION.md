# Submission pack — 2026 Bittensor Global Hackathon, Track 2

**Project:** yumabench — offline incentive-mechanism sandbox and adversarial harness for Bittensor subnets
**Track:** 2 — Developer Tools & Infrastructure
**Team:** 1 member
**Repository:** https://github.com/drchamchi2-oss/yumabench
**HackQuest project:** https://www.hackquest.io/projects/yumabench
**Submitted:** 2026-12-09 14:03 KST ("Successfully Submit Project")
**Demo video:** https://youtu.be/q-7UIHhEMY0 (unlisted, 1:09, 1080p)
**New code window:** written 2026-12-09, inside the hackathon window (27 Nov 2026 – 12 Jan 2027)

## Problem
A subnet launch is an untested economy: registration TAO, an 18% owner cut, weeks of
recruiting. The mechanism that decides who gets paid is usually never tested, because
on-chain experiments cost a tempo each and a spreadsheet cannot model Yuma.

## What was built
1. `chain.py` freezes a live subnet (weights, stake, permits, hyper-parameters) into a
   portable JSON snapshot.
2. `core.py` reimplements `epoch/run_epoch.rs` + `epoch/math.rs` (stake-weighted median,
   clipping, incentive, bonds EMA, dividends, emission split) in ~400 lines.
3. `validate.py` scores the recomputation against the chain's stored vectors.
4. `sim.py` + `scenarios.py` run six adversarial populations for N epochs with cost/burn
   economics, and compare four miner-side mechanisms.
5. `report.py` produces a self-contained HTML report; `cli.py` is the entry point.

## Evidence
* Fidelity on mainnet subnet 1: Consensus 100.0%, Incentive 98.4%, Dividends 96.5% of
  entries within ±1 u16; MAE 0.012 / 0.13 / 7.3 u16; Spearman 1.0 / 1.0 / 0.99999.
* 19 tests, all offline, `pytest -q` green.
* Findings: consensus copying pays +25.7% dividend per unit stake and compounds; a ring
  with >1-kappa stake takes 100% of miner emission; a copier miner earns 6x per unit cost
  under the default rule, and top-k/threshold mechanisms make it worse while a concave
  transform reduces both copier share and Gini.

## Why it matters for Bittensor
Mechanism design is 30% of a subnet's success and the least tooled part of the developer
experience. yumabench turns "I hope my incentive works" into "here is the attacker, here
is the number, here is the parameter that fixes it" — before the team spends TAO.
