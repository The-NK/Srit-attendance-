import json, shutil, sys

case = sys.argv[1]
path = rf"C:\tmp\srit-v15\checkpoints\{case}.json"
shutil.copy(path, path + ".before-reassembly")
data = json.load(open(path, encoding="utf8"))
outputs = data["outputs"]
dropped = [k for k in outputs if k == "validated_plan" or k.startswith(("independent-review-", "render_pdf:"))]
for key in dropped:
    outputs.pop(key)
with open(path, "w", encoding="utf8") as f:
    json.dump(data, f)
print("dropped", len(dropped), sorted({k.split(":")[0] for k in dropped}))
