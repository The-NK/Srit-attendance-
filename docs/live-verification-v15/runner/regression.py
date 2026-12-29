import os, re, sys, subprocess, time, json
from pathlib import Path

repo = Path(sys.argv[1])
out = Path(sys.argv[2])
out.mkdir(parents=True, exist_ok=True)
env = dict(os.environ)
for k in [n for n in env if re.fullmatch(r"(?:GEMINI|GOOGLE|OPENAI|ANTHROPIC|CLAUDE|XAI|GROK|GROQ|DEEPSEEK|MISTRAL|OPENROUTER)_API_KEYS?(?:_\d+)?", n, re.I)]:
    env.pop(k, None)
env["PYTHONIOENCODING"] = "utf-8"
commands = [
    ("unittest", ["python", "-m", "unittest", "discover", "-v"]),
    ("pytest", ["python", "-m", "pytest", "-q", "--tb=short", "--disable-warnings", "-p", "no:cacheprovider", "tests/"]),
    ("frontend-syntax", ["node", "-e", "const fs=require('fs'),cp=require('child_process');for(const f of fs.readdirSync('static/tools').filter(f=>f.endsWith('.js')))cp.execFileSync(process.execPath,['--check','static/tools/'+f],{stdio:'inherit'});"]),
    ("frontend", ["node", "--test", "tests/assignment_preview.test.js", "tests/draft_recovery.test.js", "tests/notes_assistant_ui.test.js"]),
    ("offline-pdf", ["python", "scripts/verify_assignment_pdfs.py", "--cases", "all", str(out / "offline-pdf")]),
    ("student-tools", ["python", "scripts/verify_student_tools.py", str(out / "student-tools")]),
]
results = {"commit": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=repo, text=True).strip(), "checks": {}}
for name, cmd in commands:
    start = time.time()
    with (out / f"{name}.log").open("w", encoding="utf8") as f:
        r = subprocess.run(cmd, cwd=repo, env=env, stdout=f, stderr=subprocess.STDOUT)
    results["checks"][name] = dict(command=cmd, exitCode=r.returncode, seconds=round(time.time()-start, 2))
    (out / "results.json").write_text(json.dumps(results, indent=2), encoding="utf8")
    print(name, r.returncode, round(time.time()-start, 2), flush=True)
