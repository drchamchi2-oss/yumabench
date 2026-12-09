import asyncio, time
from async_substrate_interface import AsyncSubstrateInterface
URL="wss://entrypoint-finney.opentensor.ai:443"
async def main():
    async with AsyncSubstrateInterface(url=URL) as sub:
        t=time.time()
        try:
            res = sub.query_map(module="SubtensorModule", storage_function="Weights", params=[1])
            out=[]
            async for k,v in res:
                out.append((k,v))
                if len(out)>=5: break
            print("query_map ok", out[:3], "elapsed", time.time()-t)
        except Exception as e:
            print("query_map ERR", type(e).__name__, str(e)[:200])
        # also peek Bonds raw for netuid 1, uid 0..2
        try:
            b = await sub.query("SubtensorModule","Bonds",[1,0])
            print("bonds row0", str(b)[:200])
        except Exception as e:
            print("bonds ERR", type(e).__name__, str(e)[:120])
asyncio.run(asyncio.wait_for(main(),120))
