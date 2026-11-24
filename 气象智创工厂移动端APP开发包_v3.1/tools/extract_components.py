#!/usr/bin/env python3
"""把 16 组件注册表复制到 app/seed/components.json（一次性）。"""

import json
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PROJECT = os.path.dirname(HERE)
DEFAULT_SRC = (
    r"C:\Users\太白金星\Desktop\气象智创工坊_V6_完整交付包_已修复"
    r"\气象智创工坊_V6_完整交付包\03_Components_and_Skills\registry_16_components.json"
)
DEFAULT_OUT = os.path.join(PROJECT, "app", "seed", "components.json")


def main() -> int:
    src = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_SRC
    out = sys.argv[2] if len(sys.argv) > 2 else DEFAULT_OUT
    if not os.path.isfile(src):
        print("[ERROR] 找不到组件注册表：%s" % src)
        return 1
    with open(src, "r", encoding="utf-8") as fh:
        data = json.load(fh)
    if not isinstance(data, list) or len(data) != 16:
        print("[ERROR] 组件数量不是 16")
        return 1
    for item in data:
        for key in ("id", "name", "category"):
            if not item.get(key):
                print("[ERROR] 组件缺少字段 %s" % key)
                return 1
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=1)
    print("[OK] 已复制 %d 个组件到 %s" % (len(data), out))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())