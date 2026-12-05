from contextlib import ExitStack
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from app.cli import build as module
from app.cli import official
from app.cli.runtime import BuildError


def test_complete_layout_and_limits(tmp_path):
    pairs = [("B001", "3.0"), ("B001", "3.1")]
    pairs.extend((f"R{index:03d}", "3.0") for index in range(1, 61))
    with pytest.raises(BuildError, match="artifact_resource_limit"):
        module._layout([*pairs, ("R061", "3.0")])
    files, dirs = layout = module._layout(pairs)
    assert (len(files), len(dirs)) == (498, 434)
    assert len(module._layout(pairs, committed=False)[0]) == 497
    for name in files:
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.touch()
    found, found_dirs = module._scan(tmp_path, layout=layout)
    assert (set(found), found_dirs) == layout
    tool = official.hash_tool(official.sources()[official.HASH_PATH])
    with ExitStack() as stack:
        guards = module.DirectoryLocks(stack)
        pinned = module._read_locked(found, stack, guards)
        assert module._check_files(tmp_path, pinned, tool) == tool.path_digest(tmp_path)
    (tmp_path / "extra").touch()
    with pytest.raises(BuildError, match="artifact_layout_mismatch"):
        module._scan(tmp_path, layout=layout)


def test_scan_byte_limit(tmp_path):
    info = tmp_path / "build_info.json"
    with info.open("wb") as stream:
        stream.truncate(module.MAX_ARTIFACT_BYTES)
    paths, _ = module._scan(tmp_path)
    assert paths == {"build_info.json": info}
    (tmp_path / "artifact_manifest.json").write_bytes(b"x")
    with pytest.raises(BuildError, match="artifact_resource_limit"):
        module._scan(tmp_path)


def test_scan_rejects_unregistered_tree(tmp_path):
    (tmp_path / "engine/R061/3.0/rules").mkdir(parents=True)
    with pytest.raises(BuildError, match="artifact_layout_mismatch"):
        module._scan(tmp_path)


def test_selected_manifest_rejects_surplus_registered_subtree(tmp_path):
    public = official.sources()
    tool = official.hash_tool(public[official.HASH_PATH])
    files, directories = module._layout([("B001", "3.0"), ("B001", "3.1")])
    for directory in directories:
        (tmp_path / directory).mkdir(parents=True, exist_ok=True)
    for name in files:
        (tmp_path / name).write_bytes(b"{}")
    entry = dict(rule_id="B001", rule_version="3.0", artifact_version="v",
                 path="engine/B001/3.0", sha256=tool.path_digest(tmp_path / "engine/B001/3.0"))
    (tmp_path / "artifact_manifest.json").write_bytes(tool.canonical({"entries": [entry]}))
    with pytest.raises(BuildError, match="artifact_layout_mismatch"):
        module.load_build(tmp_path, config=tmp_path / "unused", expected_root_sha256=tool.path_digest(tmp_path))
