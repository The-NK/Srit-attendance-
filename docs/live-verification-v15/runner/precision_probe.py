import sys, re, subprocess, importlib.util, types
sys.path.insert(0, r"C:\agent\repos\Srit-attendance-")
sys.stdout.reconfigure(encoding="utf8")
repo = r"C:\agent\repos\Srit-attendance-"
old_src = subprocess.check_output(["git", "show", "HEAD:portal/pdf_engine/analysis_chain.py"], cwd=repo, text=True, encoding="utf8")
import portal.pdf_engine.analysis_chain as new
old = types.ModuleType("portal.pdf_engine.analysis_chain_old")
old.__package__ = "portal.pdf_engine"
exec(compile(old_src, "old_analysis_chain.py", "exec"), old.__dict__)

SPECS = {
    "pipe": {
        "type": "chain",
        "assumptions": "Full circular pipe flow with uniform velocity",
        "inputs": {
            "D": {"value": 0.3, "unit": "m", "meaning": "Pipe internal diameter"},
            "U": {"value": 1.7, "unit": "m/s", "meaning": "Mean flow velocity"},
            "rho": {"value": 998, "unit": "kg/m^3", "meaning": "Water density"},
        },
        "steps": [
            {"symbol": "A", "label": "Flow area", "expression": "3.14159 * (D / 2)^2", "unit": "m^2"},
            {"symbol": "Q", "label": "Volume flow rate", "expression": "A * U", "unit": "m^3/s"},
            {"symbol": "P", "label": "Kinetic power", "expression": "0.5 * rho * A * U^3", "unit": "W"},
            {"symbol": "F", "label": "Momentum flux", "expression": "rho * A * U^2", "unit": "N"},
        ],
    },
    "disc": {
        "type": "chain",
        "assumptions": "Uniform flow through a disc",
        "inputs": {
            "d": {"value": 7, "unit": "m", "meaning": "Disc diameter"},
            "v": {"value": 3.1, "unit": "m/s", "meaning": "Flow speed"},
            "rho": {"value": 1.2, "unit": "kg/m^3", "meaning": "Air density"},
            "c": {"value": 0.9, "unit": "1", "meaning": "Load coefficient"},
        },
        "steps": [
            {"symbol": "A", "label": "Disc area", "expression": "3.14159 * (d / 2.0)^2", "unit": "m^2"},
            {"symbol": "P", "label": "Flow power", "expression": "0.5 * rho * A * v^3", "unit": "W"},
            {"symbol": "T", "label": "Disc load", "expression": "0.5 * rho * A * v^2 * c", "unit": "N"},
        ],
    },
}


def printed(result):
    text = result["paragraphs"][1]
    return text


for d, v, rho, c in [(12, 2.9, 1000, 0.75), (9, 3.3, 1000, 0.6), (14, 1.9, 1020, 0.85), (11, 2.2, 1000, 0.7)]:
    SPECS[f"big{d}"] = {
        "type": "chain",
        "assumptions": "Uniform flow through a circular intake",
        "inputs": {
            "d": {"value": d, "unit": "m", "meaning": "Intake diameter"},
            "v": {"value": v, "unit": "m/s", "meaning": "Flow speed"},
            "rho": {"value": rho, "unit": "kg/m^3", "meaning": "Fluid density"},
            "c": {"value": c, "unit": "1", "meaning": "Load coefficient"},
        },
        "steps": [
            {"symbol": "A", "label": "Intake area", "expression": "3.14159 * (d / 2.0)^2", "unit": "m^2"},
            {"symbol": "P", "label": "Flow power", "expression": "0.5 * rho * A * v^3", "unit": "W"},
            {"symbol": "T", "label": "Intake load", "expression": "0.5 * rho * A * v^2 * c", "unit": "N"},
        ],
    }

for name, spec in SPECS.items():
    import copy
    for label, mod in (("old", old), ("new", new)):
        try:
            r = mod.solve(copy.deepcopy(spec))
            print(name, label, printed(r))
        except Exception as exc:
            print(name, label, "ERROR", exc)
