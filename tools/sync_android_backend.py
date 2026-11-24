"""同步 Git 管理的工作台源码与 Android 随附后端。--check 仅报告差异。"""

import argparse
import shutil
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "气象智创工厂移动端APP开发包_v3.1" / "app"
ANDROID = "WeatherStudio-气象智创工厂APP开发产品"
MIRROR = ROOT / ANDROID / ANDROID / "backend" / "app"


def tracked(folder):
    data = subprocess.check_output(
        ["git", "ls-files", "-z", "--", folder.relative_to(ROOT).as_posix()], cwd=ROOT,
    )
    return {Path(name).relative_to(folder.relative_to(ROOT)) for name in data.decode("utf-8").split("\0") if name}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    source_files = {name for name in tracked(SOURCE) if (SOURCE / name).is_file()}
    stale = tracked(MIRROR) - source_files
    mismatch = []
    for name in sorted(source_files):
        source, mirror = SOURCE / name, MIRROR / name
        if mirror.is_file() and source.read_bytes() == mirror.read_bytes():
            continue
        mismatch.append(name)
        if not args.check:
            mirror.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, mirror)
    for name in sorted(stale):
        print("仅存在于 Android 后端，请核对并同步删除:", name)
    print(f"检查 {len(source_files)} 个源码文件，{'差异' if args.check else '已同步'} {len(mismatch)} 个。")
    if args.check:
        for name in mismatch:
            print(name)
    return int(bool(stale or (args.check and mismatch)))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())
