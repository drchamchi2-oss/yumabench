import asyncio
from async_substrate_interface import AsyncSubstrateInterface
URL="wss://entrypoint-finney.opentensor.ai:443"
async def main():
    async with AsyncSubstrateInterface(url=URL) as sub:
        hk = await sub.query("SubtensorModule","Keys",[1,26]); print("hotkey uid26", hk)
        for item in ["TotalHotkeyAlpha","TotalHotkeyShares","Stake","Alpha","SubnetAlphaOut"]:
            try:
                v = await sub.query("SubtensorModule",item,[hk,1] if item!="SubnetAlphaOut" else [1])
                print(item, str(v)[:100])
            except Exception as e:
                print(item,"ERR",type(e).__name__)
        print("last epoch block", await sub.query("SubtensorModule","LastEpochBlock",[1]))
        print("block", await sub.get_block_number(), await sub.get_chain_head())
asyncio.run(asyncio.wait_for(main(),120))
