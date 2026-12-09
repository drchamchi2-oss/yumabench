import json, sys
from yumabench import chain, validate
path = sys.argv[1] if len(sys.argv)>1 else "examples/snap_1.json"
snap = chain.load(path)
v = validate.validate(snap)
print(json.dumps(v, indent=1))
print(validate.verdict(v))
