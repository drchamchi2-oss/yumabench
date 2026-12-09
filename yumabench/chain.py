"""
yumabench.chain — pull a real subnet's state off Bittensor and freeze it into a
portable snapshot.

Why: a designer cannot iterate on an incentive mechanism against a live chain
(every experiment costs TAO and blocks), and a judge cannot reproduce a claim
that depends on "whatever the chain was doing at the time".  A snapshot is a
small JSON file holding exactly the inputs the epoch needs (weights, stake,
permits, hyper-parameters) plus the outputs the chain stored for the last epoch
(consensus / incentive / dividends) so fidelity can be checked.

Verified storage items on opentensor/subtensor (main repo, pallets/subtensor):
    SubtensorModule.{Tempo, Kappa, BondsMovingAverage, ImmunityPeriod,
                     MinAllowedWeights, MaxWeightsLimit, MaxAllowedUids,
                     CommitRevealWeightsEnabled, LastEpochBlock}
    SubtensorModule.ValidatorPermit[netuid] -> Vec<bool>
    SubtensorModule.Consensus[netuid]      -> Vec<u16>   (stored, last epoch)
    SubtensorModule.Incentive[netuid]      -> Vec<u16>
    SubtensorModule.Dividends[netuid]      -> Vec<u16>
    SubtensorModule.Keys[(netuid, uid)]    -> hotkey
    SubtensorModule.TotalHotkeyAlpha[(hotkey, netuid)] -> rao
    SubtensorModule.Weights[(netuid, uid_i)] -> Vec<(uid_j, u16)>
    SubtensorModule.Bonds[(netuid, uid_i)]   -> Vec<(uid_j, u16)>
"""

from __future__ import annotations

import asyncio
import json
import time

DEFAULT_RPC = "wss://entrypoint-finney.opentensor.ai:443"
RAO = 1_000_000_000.0


def _num(v):
    """Unwrap scalecodec values (they expose `.value`) into an int/float."""
    if v is None:
        return None
    return getattr(v, "value", v)


async def _q(sub, item, params):
    try:
        return await sub.query("SubtensorModule", item, params=params)
    except Exception:
        return None


def _plain(v):
    """Recursively convert scalecodec containers to plain python."""
    if v is None:
        return None
    if isinstance(v, (list, tuple)):
        return [_plain(x) for x in v]
    return getattr(v, "value", v)


async def fetch_subnet(netuid: int, url: str = DEFAULT_RPC, max_iter: int = 20000):
    from async_substrate_interface import AsyncSubstrateInterface

    async with AsyncSubstrateInterface(url=url) as sub:
        block = await sub.get_block_number()
        head = await sub.get_chain_head()
        tempo = await _q(sub, "Tempo", [netuid])
        kappa_u16 = await _q(sub, "Kappa", [netuid])
        bma = await _q(sub, "BondsMovingAverage", [netuid])
        immunity = await _q(sub, "ImmunityPeriod", [netuid])
        min_allowed = await _q(sub, "MinAllowedWeights", [netuid])
        max_weight_limit = await _q(sub, "MaxWeightsLimit", [netuid])
        max_uids = await _q(sub, "MaxAllowedUids", [netuid])
        commit_reveal = await _q(sub, "CommitRevealWeightsEnabled", [netuid])
        last_epoch = await _q(sub, "LastEpochBlock", [netuid])
        permits = await _q(sub, "ValidatorPermit", [netuid])
        consensus = await _q(sub, "Consensus", [netuid])
        incentive = await _q(sub, "Incentive", [netuid])
        dividends = await _q(sub, "Dividends", [netuid])

        if permits is None:
            raise RuntimeError(f"netuid {netuid} not found")

        n = len(permits)
        keys = []
        chunk = 64
        for start in range(0, n, chunk):
            batch = [("Keys", [netuid, uid]) for uid in range(start, min(n, start + chunk))]
            try:
                res = await sub.query_multi(batch)
                keys.extend([str(r[1]) if isinstance(r, tuple) and r[1] is not None else None for r in res])
            except Exception:
                for uid in range(start, min(n, start + chunk)):
                    kk = await _q(sub, "Keys", [netuid, uid])
                    keys.append(str(kk) if kk is not None else None)
        stakes = []
        for start in range(0, n, chunk):
            batch = [("TotalHotkeyAlpha", [keys[uid], netuid]) if uid < len(keys) and keys[uid] else None
                     for uid in range(start, min(n, start + chunk))]
            real = [b for b in batch if b is not None]
            got = {}
            if real:
                try:
                    res = await sub.query_multi(real)
                    for b, r in zip(real, res):
                        got[b[1][0]] = r[1] if isinstance(r, tuple) else None
                except Exception:
                    pass
            for uid in range(start, min(n, start + chunk)):
                hk = keys[uid] if uid < len(keys) else None
                if hk is None:
                    stakes.append(0.0)
                elif hk in got and got[hk] is not None:
                    stakes.append(int(_num(got[hk])) / RAO)
                else:
                    a = await _q(sub, "TotalHotkeyAlpha", [hk, netuid])
                    stakes.append(int(_num(a)) / RAO if a is not None else 0.0)

        weights = {}
        try:
            res = await sub.query_map(
                module="SubtensorModule", storage_function="Weights", params=[netuid]
            )
            count = 0
            async for uid_i, row in res:
                weights[int(uid_i)] = [[int(j), int(w)] for j, w in (row or [])]
                count += 1
                if count >= max_iter:
                    break
        except Exception as exc:  # chain may not expose the map to this node
            weights = {"_error": str(exc)}

        bonds = {}
        try:
            res = await sub.query_map(
                module="SubtensorModule", storage_function="Bonds", params=[netuid]
            )
            count = 0
            async for uid_i, row in res:
                bonds[int(uid_i)] = [[int(j), int(w)] for j, w in (row or [])]
                count += 1
                if count >= max_iter:
                    break
        except Exception:
            bonds = {}

        snap = {
            "schema": "yumabench/snapshot/1",
            "netuid": netuid,
            "fetched_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "source": {"rpc": url, "block": block, "chain_head": head},
            "hyperparameters": {
                "tempo": _num(tempo),
                "kappa": (_num(kappa_u16) or 32767) / 65535.0,
                "kappa_u16": _num(kappa_u16),
                "bonds_moving_average": (_num(bma) or 900000) / 1_000_000.0,
                "bonds_moving_average_u": _num(bma),
                "immunity_period": immunity,
                "min_allowed_weights": min_allowed,
                "max_weight_limit": _num(max_weight_limit),
                "max_uids": _num(max_uids),
                "commit_reveal_weights_enabled": bool(_num(commit_reveal)) if commit_reveal is not None else None,
                "last_epoch_block": last_epoch,
            },
            "n": n,
            "permits": [bool(_num(x)) for x in permits],
            "hotkeys": keys,
            "stake": stakes,
            "weights": {str(k): v for k, v in weights.items()},
            "bonds": {str(k): v for k, v in bonds.items()},
            "onchain": {
                "consensus": _plain(list(consensus or [])),
                "incentive": _plain(list(incentive or [])),
                "dividends": _plain(list(dividends or [])),
            },
        }
        return snap


def matrix_from_sparse(sparse: dict, n: int) -> "list[list[float]]":
    m = [[0.0] * n for _ in range(n)]
    for k, row in sparse.items():
        if k.startswith("_"):
            continue
        i = int(k)
        if i >= n:
            continue
        for j, w in row:
            if j < n:
                m[i][j] = float(w) / 65535.0
    return m


def _clean(v):
    if isinstance(v, dict):
        return {str(k): _clean(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [_clean(x) for x in v]
    if hasattr(v, "value") and not isinstance(v, (str, int, float, bool)):
        return _clean(v.value)
    if isinstance(v, (bool, int, float, str)) or v is None:
        return v
    try:
        return int(v)
    except Exception:
        return str(v)


def save(snap: dict, path: str) -> str:
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(_clean(snap), fh, separators=(",", ":"))
    return path


def load(path: str) -> dict:
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def fetch_sync(netuid: int, path: str, url: str = DEFAULT_RPC) -> dict:
    snap = asyncio.run(fetch_subnet(netuid, url=url))
    save(snap, path)
    return snap
