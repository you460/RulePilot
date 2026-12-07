"""Forward the five official commands to the deployed RulePilot CLI."""
import os
from pathlib import Path
import subprocess
import sys

root = Path(__file__).resolve().parent
env = dict(os.environ)
default_receipt = root / "trust/build.json"
if default_receipt.is_file():
    env.setdefault("RULEPILOT_BUILD_RECEIPT", str(default_receipt))
# Resolve path arguments before switching to the backend module's directory.
args = list(sys.argv[1:])
module = "build_timing" if args[:1] == ["build"] else "app.cli"
if args[:1] == ["model-annotate"]:
    args.pop(0)
    module = "app.cli.model_annotate"
path_options = {
    "--rules", "--config", "--out", "--input", "--inputs", "--outputs",
    "--artifact-receipt", "--baseline-artifact-receipt", "--baseline-outputs", "--targets", "--artifacts", "--references", "--base", "--feedback",
    "--qwen-cache", "--answers", "--receipt", "--timing-base",
}
for index, argument in enumerate(args):
    option, separator, value = argument.partition("=")
    if option not in path_options:
        continue
    if separator and value:
        args[index] = option + "=" + str(Path(value).resolve())
    elif not separator and index + 1 < len(args):
        args[index + 1] = str(Path(args[index + 1]).resolve())
raise SystemExit(subprocess.call([sys.executable,"-E","-s","-B","-X","utf8","-m",module,*args],cwd=root/"backend",env=env))
