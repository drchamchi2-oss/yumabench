import json, sys, time
from yumabench import chain, validate
netuid = int(sys.argv[1]) if len(sys.argv)>1 else 1
t=time.time()
snap = chain.fetch_sync(netuid, f"examples/snap_{netuid}.json")
print("fetched", netuid, "in", round(time.time()-t,1),"s", "n",snap["n"], "block", snap["source"]["block"])
v = validate.validate(snap)
print(json.dumps(v, indent=1))
print(validate.verdict(v))
