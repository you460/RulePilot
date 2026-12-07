"""Collect rule-local construction intervals without changing the sealed engine or its receipts."""
import argparse
import ast
import csv
import inspect
import io
import json
from pathlib import Path
import shutil
import sys
import tempfile
from contextlib import redirect_stdout
from time import perf_counter_ns

from app.cli import build as engine
from app.cli.__main__ import main as cli


class RuleClock:
    """Observe the actual production plan loop and exclusive writes, excluding verifier replays."""

    def __init__(self):
        lines, first = inspect.getsourcelines(engine._plan)
        fn = ast.parse("".join(lines)).body[0]
        loops = [s for s in fn.body if isinstance(s, ast.For) and
                 ast.unparse(s.target) == "(key, record)"]
        if len(loops) != 1:
            raise ValueError("unsupported rule planning loop")
        loop = loops[0]
        self.first_body = first + loop.body[0].lineno - 1
        self.loop_line = first + loop.lineno - 1
        self.plan_start = None
        self.events = {}

    def watch(self, frame, event, arg):
        if event != "call":
            return None
        code = frame.f_code
        if code is engine._plan.__code__ and frame.f_back.f_code is engine.build.__code__:
            return self.plan
        if code is engine._new_file.__code__ and frame.f_back.f_code is engine._publish.__code__:
            root = frame.f_back.f_locals["root"]
            parts = frame.f_locals["path"].relative_to(root).parts
            if len(parts) >= 4 and parts[0] == "engine" and parts[1].startswith("R"):
                start = perf_counter_ns()
                frame.f_trace_lines = False
                def finish(write_frame, write_event, value):
                    if write_event == "return":
                        self.events[(parts[1],parts[2])].append(["write", "/".join(parts[3:]), start, perf_counter_ns()])
                    return finish
                return finish
        return None

    def plan(self, frame, event, arg):
        if event == "line":
            if frame.f_lineno == self.first_body:
                self.plan_start = perf_counter_ns()
            elif frame.f_lineno == self.loop_line and self.plan_start is not None:
                stop = perf_counter_ns()
                rid, version = engine.RULE_PAIRS[frame.f_locals["key"]]
                if rid.startswith("R"):
                    self.events[(rid,version)] = [["plan","",self.plan_start,stop]]
                self.plan_start = None
        return self.plan


def seconds(ns):
    return f"{ns // 1_000_000_000}.{ns % 1_000_000_000:09d}"


def read_json(path):
    return json.loads(path.read_bytes())


def validated_records(baseline):
    """Verify inherited rows against their original sealed construction and raw intervals."""
    info = read_json(baseline/"build_info.json")
    if info.get("format") != "rulepilot-build-timing-v1":
        raise ValueError("基线轨迹格式不符")
    public = engine.official.sources()
    tool = engine.official.hash_tool(public[engine.official.HASH_PATH])
    checked = {}
    records = info["construction_records"]
    for rid, item in records.items():
        root = Path(item["source_artifacts"])
        if root not in checked:
            checked[root] = (tool.path_digest(root), read_json(root/"build_info.json")["construction_records"])
        digest, built = checked[root]
        if digest != item["root_sha256"] or any(item[k] != v for k,v in built[rid].items()):
            raise ValueError(f"{rid} 计时与基线构建记录不符")
        if item["path"] != f"engine/{rid}/{item['rule_version']}":
            raise ValueError(f"{rid} 计时版本不符")
        intervals = item["intervals_ns"]
        if ([e[:2] for e in intervals] != [["plan",""]] + [["write",n] for n in sorted(engine.ENTRY_FILES)]
                or any(type(start) is not int or type(stop) is not int or start < 0 or stop < start
                       for _,_,start,stop in intervals)
                or seconds(sum(end-start for _,_,start,end in intervals)) != item["build_seconds"]):
            raise ValueError(f"{rid} 基线计时无法复算")
    return records


def save_sidecar(root, receipt, events, baseline, inherited):
    target = root.with_name(root.name + ".timing")
    if receipt["reused"]:
        if not target.exists():
            print("已有产物未经本计时入口创建，本次复用无新的实测耗时。",file=sys.stderr)
        else:
            info = read_json(target/"build_info.json")
            if (info["root_sha256"] != receipt["root_sha256"]
                    or (baseline and str(baseline) != info["baseline"])):
                raise ValueError("现有计时记录的根摘要或基线不匹配")
        return
    if not (root/"ledger.csv").exists():
        return
    with (root/"ledger.csv").open(encoding="utf-8-sig") as f:
        ledger = list(csv.DictReader(f))
    records = dict(inherited)
    built = read_json(root/"build_info.json")["construction_records"]
    for row in ledger:
        rid,version = row["rule_id"],row["rule_version"]
        if row["build_status"] == "built":
            intervals = events[(rid,version)]
            writes = [name for phase,name,start,stop in intervals if phase=="write"]
            if intervals[0][0]!="plan" or sorted(writes)!=sorted(engine.ENTRY_FILES):
                raise ValueError(f"{rid} {version} 的实测区间不完整")
            elapsed = sum(stop-start for _,_,start,stop in intervals)
            row.update(build_seconds=seconds(elapsed),trace_path="build_info.json")
            records[rid] = dict(**built[rid],rule_version=version,build_seconds=row["build_seconds"],
                                root_sha256=receipt["root_sha256"],source_artifacts=str(root),
                                intervals_ns=intervals)
        elif rid in records:
            previous = records[rid]
            if previous["rule_version"] != version:
                raise ValueError(f"{rid} 基线版本不符")
            row.update(build_status="built",artifact_version=previous["artifact_version"],
                       artifact_sha256=previous["sha256"],shared_capabilities=previous["shared_capabilities"],
                       trace_path="build_info.json",build_seconds=previous["build_seconds"])
    info = dict(format="rulepilot-build-timing-v1",root_sha256=receipt["root_sha256"],
                clock="perf_counter_ns",scope="rule plan + eight exclusive file writes including fsync",
                source_build_info=str(root/"build_info.json"),baseline=str(baseline) if baseline else None,
                measured_rules=sorted(built),construction_records=records)
    tmp = Path(tempfile.mkdtemp(prefix=".build-timing-",dir=root.parent))
    try:
        (tmp/"build_info.json").write_text(json.dumps(info,ensure_ascii=False,indent=2),"utf8")
        with (tmp/"ledger.csv").open("w",encoding="utf-8-sig",newline="") as f:
            writer=csv.DictWriter(f,fieldnames=engine.LEDGER_FIELDS);writer.writeheader();writer.writerows(ledger)
        tmp.rename(target)
    finally:
        if tmp.exists():
            shutil.rmtree(tmp)


def main(argv):
    if "-h" in argv or "--help" in argv:
        return cli(argv)
    timing = argparse.ArgumentParser(add_help=False,allow_abbrev=False)
    timing.add_argument("--timing-base",type=Path)
    options,args = timing.parse_known_args(argv)
    base = options.timing_base.resolve(strict=True) if options.timing_base else None
    if base and not (base/"build_info.json").is_file():
        raise ValueError("--timing-base 应指向基线的 .timing 目录")
    inherited = validated_records(base) if base else {}
    clock = RuleClock()
    buffer = io.StringIO()
    previous = sys.gettrace()
    try:
        sys.settrace(clock.watch)
        with redirect_stdout(buffer):
            code = cli(args)
    finally:
        sys.settrace(previous)
    output=buffer.getvalue()
    if not code and output.lstrip().startswith("{"):
        receipt=json.loads(output)
        save_sidecar(Path(receipt["path"]), receipt, clock.events, base, inherited)
    sys.stdout.write(output)
    return code


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except (OSError,ValueError,KeyError) as exc:
        print(json.dumps(dict(status="error",error="build_timing_error",detail=str(exc)),ensure_ascii=False),file=sys.stderr)
        sys.exit(1)
