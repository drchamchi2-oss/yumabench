import asyncio, time
from async_substrate_interface import AsyncSubstrateInterface
URL="wss://entrypoint-finney.opentensor.ai:443"
async def main():
    async with AsyncSubstrateInterface(url=URL) as sub:
        t=time.time()
        try:
            res = await sub.query_map(module="SubtensorModule", storage_function="Weights", params=[1])
            print("type", type(res))
            items=[]
            if hasattr(res,'__aiter__'):
                async for k,v in res:
                    items.append((k,v))
                    if len(items)>=5: break
            else:
                for k,v in list(res)[:5]:
                    items.append((k,v))
            print("n",len(items), items[:3], "elapsed", round(time.time()-t,1))
        except Exception as e:
            print("ERR", type(e).__name__, str(e)[:300])
asyncio.run(asyncio.wait_for(main(),120))
