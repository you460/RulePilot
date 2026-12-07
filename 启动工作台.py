"""Install the R64 offline candidate RulePilot release using only the accompanying wheels."""
import argparse
import ctypes
import hashlib
import json
import os
from pathlib import Path
import platform
import sysconfig
import shutil
import subprocess
import sys
import zipfile

HERE = Path(__file__).resolve().parent / "安装资源"
PACKAGE_SHA = "80c55350d7d3e4248b90c7efd56752e3102dcbd777f26a8218a1f05b400bdd9b"


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def preflight(package, official, out):
    if (sys.platform != "win32" or platform.python_implementation() != "CPython"
            or sys.version_info[:2] != (3, 12) or sys.maxsize <= 2**32
            or sysconfig.get_platform().lower() != "win-amd64"):
        raise ValueError("需要 Windows x64 上的 64 位 CPython 3.12，请使用该解释器的完整路径。")
    if not package.is_file() or sha(package) != PACKAGE_SHA:
        raise ValueError("引擎文件清单 不存在或 SHA-256 不符，请重新解压完整交付包。")
    if not (official/"01_规则包/进阶规则60条.jsonl").is_file():
        raise ValueError("--official 应指向含 01_规则包 的官方资料包根目录。")
    if out.exists() or not out.parent.is_dir() or out.is_relative_to(official) or out.is_relative_to(HERE.parent):
        raise ValueError("--out 应是已有父目录下的全新目录，且在资料包和安装工具目录以外。")
    volume = ctypes.create_unicode_buffer(32768)
    fs = ctypes.create_unicode_buffer(64)
    dll = ctypes.windll.kernel32
    if not (dll.GetVolumePathNameW(str(out.parent), volume, len(volume))
            and dll.GetVolumeInformationW(volume.value, None, 0, None, None, None, fs, len(fs))
            and fs.value.upper() == "NTFS" and dll.GetDriveTypeW(volume.value) == 3):
        raise ValueError("--out 需要位于本机固定 NTFS 磁盘上。")
    wheels = HERE/"wheels"
    hashes = json.loads((HERE/"wheels.sha256.json").read_bytes())
    if set(hashes) != {f.name for f in wheels.iterdir()}:
        raise ValueError("wheel 文件集合与配套清单不一致，请重新解压完整配套包。")
    for name, expected in hashes.items():
        if sha(wheels/name) != expected:
            raise ValueError("wheel 摘要不符，请重新解压：" + name)
    shell = shutil.which("powershell.exe")
    if not shell:
        raise ValueError("缺少 Windows PowerShell 5.1；请确认 powershell.exe 可执行。")
    cmd = """$ErrorActionPreference='Stop'
if($PSVersionTable.PSVersion -lt [version]'5.1'){exit 1}
$lang=[Windows.Globalization.Language,Windows.Globalization,ContentType=WindowsRuntime]::new('zh-Hans-CN')
$ocr=[Windows.Media.Ocr.OcrEngine,Windows.Foundation,ContentType=WindowsRuntime]::TryCreateFromLanguage($lang)
if(!$ocr){exit 2}
Write-Output $ocr.RecognizerLanguage.LanguageTag"""
    probe = subprocess.run([shell,"-NoProfile","-NonInteractive","-Command",cmd],capture_output=True)
    if probe.returncode:
        raise ValueError("Windows PowerShell 5.1 或 Windows 简体中文 OCR 不可用；请在具备中文 OCR 的 Windows 环境重试。")
    return probe.stdout.decode("ascii","replace").strip()


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    for key in ("official","out"):
        ap.add_argument("--"+key,type=Path,required=True)
    ap.add_argument("--no-browser", action="store_true", help="只输出本地访问地址")
    ap.add_argument("--port", type=int, default=5173, help="首选本机端口")
    args = ap.parse_args()
    if not 1 <= args.port <= 65535:
        ap.error("端口范围为 1 至 65535")
    package = HERE.parent/"引擎/files.sha256.json"
    official,out = args.official.resolve(),args.out.resolve()
    if (out/"安装结果.json").is_file():
        previous = json.loads((out/"安装结果.json").read_bytes())
        receipt = json.loads((out/"work/trust/build.json").read_bytes())
        if (previous.get("engine_manifest_sha256") != PACKAGE_SHA or sha(package) != PACKAGE_SHA
                or previous.get("root_sha256") != receipt.get("root_sha256")
                or previous.get("official") != str(official)):
            raise ValueError("运行目录或官方资料路径与此交付包不匹配，请核对路径或选择新目录。")
        return launch(out,args)
    language = preflight(package, official, out)
    out.mkdir()
    src = package.parent
    env = {k:v for k,v in os.environ.items() if k not in ("PYTHONPATH","PYTHONHOME","RULEPILOT_QWEN_LIVE","RULEPILOT_BUILD_RECEIPT","RULEPILOT_QWEN_CACHE","DASHSCOPE_API_KEY")}
    def run(step, argv, capture=False):
        print(step, flush=True)
        result = subprocess.run(argv, env=env, stdout=subprocess.PIPE if capture else None)
        if result.returncode:
            raise ValueError(f"{step}失败（退出码 {result.returncode}）。请检查上方输出，保留 {out} 排查，并使用新的 --out 重试。")
        return result.stdout
    for rel, expected in json.loads(package.read_bytes()).items():
        file = (src/rel).resolve(strict=True)
        if not file.is_relative_to(src) or sha(file) != expected:
            raise ValueError("交付文件摘要不符：" + rel)
    run("创建独立 Python 环境",[sys.executable,"-I","-m","venv",str(out/"env")])
    py = str(out/"env/Scripts/python.exe")
    pip = [py,"-I","-m","pip","--isolated","--disable-pip-version-check","--no-cache-dir"]
    run("从配套 wheels 离线安装",[*pip,"install","--no-index","--only-binary=:all:","--find-links",str(HERE/"wheels"),"-r",str(src/"backend/requirements.lock.txt")])
    run("核对依赖关系",[*pip,"check"])
    pins = (src/"backend/requirements.lock.txt").read_text("utf8").splitlines()
    versions = json.loads(run("核对安装版本",[*pip,"list","--format=json"],capture=True))
    import re
    norm = lambda name: re.sub(r"[-_.]+","-",name).lower()
    installed = {norm(p["name"]):p["version"] for p in versions}
    for line in filter(None,pins):
        name, version = line.split("==")
        if installed.get(norm(name)) != version:
            raise ValueError("安装版本与锁不一致：" + name)
    run("校验原包并重建规则",[py,"-I","-B","-X","utf8",str(src/"setup_project.py"),"--official",str(official),"--out",str(out/"work")])
    receipt = json.loads((out/"work/trust/build.json").read_bytes())
    if receipt.get("status") != "complete" or len(receipt["artifact_versions"]) != 62:
        raise ValueError("部署收据未确认 62 个版本，请保留目录以供排查。")
    report = dict(official=str(official), python=sys.version.split()[0], ocr=language, pins=len(pins), engine_manifest_sha256=PACKAGE_SHA,
                  root_sha256=receipt["root_sha256"], versions=len(receipt["artifact_versions"]))
    (out/"安装结果.json").write_text(json.dumps(report,ensure_ascii=False,indent=2),"utf8")
    print("安装完成。",flush=True)
    return launch(out,args)


def launch(out,args):
    command = [str(out/"env/Scripts/python.exe"),"-B","-X","utf8",str(out/"work/workbench.py"),"--port",str(args.port)]
    if args.no_browser:
        command.append("--no-browser")
    env = {k:v for k,v in os.environ.items() if k not in ("DASHSCOPE_API_KEY","RULEPILOT_QWEN_LIVE","RULEPILOT_QWEN_CACHE","RULEPILOT_BUILD_RECEIPT")}
    return subprocess.call(command,cwd=out/"work",env=env)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        pass
    except (OSError, ValueError, zipfile.BadZipFile) as error:
        sys.exit("启动失败：" + str(error))
