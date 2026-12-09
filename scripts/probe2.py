import asyncio, json
from async_substrate_interface import AsyncSubstrateInterface
URL="wss://entrypoint-finney.opentensor.ai:443"
async def q(sub, mod, item, params=None):
    try: return await sub.query(mod, item, params=params or [])
    except Exception as e: return f"ERR:{type(e).__name__}"
async def main():
    async with AsyncSubstrateInterface(url=URL) as sub:
        for item in ["MaxAllowedUids","ValidatorPermit","Consensus","Incentive","Dividends","Bonds","Weights","Keys","Stake","TotalHotkeyAlpha"]:
            v = await q(sub,"SubtensorModule",item,[1])
            s = str(v)
            print(item, type(v).__name__, len(v) if hasattr(v,'__len__') else '', s[:120])
asyncio.run(asyncio.wait_for(main(),120))
