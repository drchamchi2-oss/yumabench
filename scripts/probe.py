import asyncio, json
from async_substrate_interface import AsyncSubstrateInterface

URL="wss://entrypoint-finney.opentensor.ai:443"

async def q(sub, mod, item, params=None):
    try:
        return await sub.query(mod, item, params=params or [])
    except Exception as e:
        return f"ERR:{type(e).__name__}:{e}"

async def main():
    async with AsyncSubstrateInterface(url=URL) as sub:
        n = await q(sub,"SubtensorModule","TotalNetworks")
        print("nets", n)
        for netuid in [1,4,8,64]:
            for item in ["MaxUids","Tempo","Kappa","MaxValidators","MinAllowedWeights","BondsMovingAverage","ImmunityPeriod","MaxWeightsLimit","CommitRevealWeightsEnabled","Yuma3Enabled"]:
                v = await q(sub,"SubtensorModule",item,[netuid])
                print(netuid,item,v)
            print("---")
asyncio.run(asyncio.wait_for(main(), 120))
