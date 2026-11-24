"""首次启动时检查可选依赖；缺失则尝试 pip 安装，失败也不阻止核心启动。"""

from __future__ import annotations

import importlib.util
import subprocess
import sys

OPTIONAL = [
    ("pypdf", "pypdf"),
    ("pywebpush", "pywebpush"),
    ("py_vapid", "py-vapid"),
    ("cryptography", "cryptography"),
    ("boto3", "boto3"),
]


def missing() -> list:
    result = []
    for module, package in OPTIONAL:
        if importlib.util.find_spec(module) is None:
            result.append(package)
    return result


def main() -> int:
    absent = missing()
    if not absent:
        return 0
    print("[deps] missing optional packages: %s" % ", ".join(absent), flush=True)
    print("[deps] installing (first run only)...", flush=True)
    command = [sys.executable, "-m", "pip", "install", "--disable-pip-version-check"]
    command.extend(absent)
    try:
        subprocess.run(command, check=True)
    except Exception as exc:  # noqa: BLE001
        print("[deps] install failed: %s" % exc, flush=True)
        print("[deps] core app still starts; PDF / Web Push / S3 need these packages.", flush=True)
        return 0
    print("[deps] done.", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())