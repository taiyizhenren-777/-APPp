"""在联网电脑上准备 Windows x64 离线包，权重和运行环境不提交到仓库。"""
import argparse
import hashlib
from http.client import IncompleteRead
from pathlib import Path
import shutil
import tempfile
import urllib.request
import zipfile

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "气象智创工厂移动端APP开发包_v3.1/app"
QWEN = ("https://huggingface.co/Qwen/Qwen2.5-Coder-1.5B-Instruct-GGUF/"
        "resolve/f86cb2c1fa58255f8052cc32aeede1b7482d4361/")
PYTHON = "python-3.14.11-embed-amd64.zip"
LLAMA = "llama-b12675-bin-win-cpu-x64.zip"
MODEL = "qwen2.5-coder-1.5b-instruct-q4_k_m.gguf"
SOURCES = {
    PYTHON: (
        "https://www.python.org/ftp/python/3.14.11/" + PYTHON,
        "52b9775fe08eb7344068fb2ea161482cd78fdccbbe921603271cd60aaaec5964",
    ),
    LLAMA: (
        "https://github.com/ggml-org/llama.cpp/releases/download/b12675/" + LLAMA,
        "bc362be03528651701e6218672bb0cbf48b55ba7acad0eb5006449567f4cf821",
    ),
    MODEL: (QWEN + MODEL, "cc324af070c2ecbfd324a30884d2f951a7ff756aba85cb811a6ec436933bb046"),
    "llama-LICENSE.txt": (
        "https://raw.githubusercontent.com/ggml-org/llama.cpp/b12675/LICENSE",
        "94f29bbed6a22c35b992c5c6ebf0e7c92f13b836b90f36f461c9cf2f0f1d010d",
    ),
    "qwen-LICENSE.txt": (QWEN + "LICENSE", "832dd9e00a68dd83b3c3fb9f5588dad7dcf337a0db50f7d9483f310cd292e92e"),
}


def sha256(path):
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def prepare(cache, name, offline):
    url, digest = SOURCES[name]
    target = cache / name
    print("校验", name, flush=True)
    if target.is_file():
        if sha256(target) != digest:
            raise ValueError(f"缓存校验失败，请移走后重新下载。{target}")
        return
    partial = cache / (name + ".part")
    if partial.is_file() and sha256(partial) == digest:
        partial.replace(target)
        return
    if offline:
        raise FileNotFoundError(target)
    offset = partial.stat().st_size if partial.exists() else 0
    headers = {"Range": f"bytes={offset}-"} if offset else {}
    with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=120) as reply:
        append = offset and reply.status == 206
        if append and not reply.headers.get("Content-Range", "").startswith(f"bytes {offset}-"):
            raise ValueError(f"{name} 续传位置不一致，请核对 {partial}")
        with partial.open("ab" if append else "wb") as output:
            shutil.copyfileobj(reply, output, 1024 * 1024)
    if sha256(partial) != digest:
        raise ValueError(f"{name} 未通过校验。若下载中断可重试，若文件已损坏请先移走 {partial}")
    partial.replace(target)


def assemble(directory, cache):
    runtime = directory / "runtime"
    python = runtime / "python"
    engine = runtime / "llama"
    with zipfile.ZipFile(cache / PYTHON) as library:
        library.extractall(python)
    with zipfile.ZipFile(cache / LLAMA) as library:
        for entry in ("llama-server.exe", "llama-server-impl.dll", "llama-common.dll", "llama.dll",
                      "mtmd.dll", "ggml-base.dll", "ggml.dll", "libomp.dll", "LICENSE-LLVM-OpenMP"):
            library.extract(entry, engine)
        for entry in library.namelist():
            if entry.startswith("ggml-cpu-") and entry.endswith(".dll"):
                library.extract(entry, engine)
    for name in (MODEL, "llama-LICENSE.txt", "qwen-LICENSE.txt"):
        shutil.copyfile(cache / name, runtime / name)
    if sha256(runtime / MODEL) != SOURCES[MODEL][1]:
        raise ValueError("模型复制后校验失败。")
    (runtime / "来源.txt").write_text("\n\n".join(
        f"{name}\n{url}\nSHA-256  {digest}" for name, (url, digest) in SOURCES.items()
    ), encoding="utf-8-sig")
    # 只复制应用源文件、前端和随项目发布的样例。排除账号、日志、上传及数据库。
    app = directory / "app"
    app.mkdir()
    for path in APP.glob("*.py"):
        shutil.copyfile(path, app / path.name)
    for name in ("seed", "web"):
        shutil.copytree(APP / name, app / name, ignore=shutil.ignore_patterns(".*", "__pycache__", "*.log"))
    shutil.copyfile(ROOT / "tools/portable_launcher.py", directory / "launch.py")
    shutil.copyfile(ROOT / "参赛演示/实测风切变复盘.html", directory / "实测风切变复盘.html")
    for filename, flags in (("1 模型自检", "--check"), ("2 启动本地模型版", ""), ("3 启动规则版", "--rules")):
        lines = ['@echo off', 'setlocal', 'chcp 65001 >nul', 'cd /d "%~dp0"',
                 f'"runtime\\python\\python.exe" -X utf8 -B "launch.py" {flags}'.strip(),
                 'set "result=%errorlevel%"', 'pause' if flags == "--check" else 'if not "%result%"=="0" pause',
                 'exit /b %result%']
        (directory / (filename + ".bat")).write_bytes(("\r\n".join(lines) + "\r\n").encode("ascii"))
    (directory / "先读我.txt").write_text(
        "气象智创工厂 3.3    Windows x64 便携演示包\n\n"
        "整包解压到本机可写文件夹。无需预装 Python，无需外部模型密钥。\n"
        "模型服务使用 Microsoft Visual C++ v14 运行库（x64）。若提示缺少 DLL，赛前从微软获取。\n"
        "https://aka.ms/vc14/vc_redist.x64.exe\n\n"
        "1 赛前先双击“1 模型自检”。它用随附数据真跑一道题，结束后按任意键退出。\n"
        "2 双击“2 启动本地模型版”，等浏览器自动打开。首次使用请注册演示账号。\n"
        "3 在应用工坊选 9 月 2 日实测数据，输入“分析 127–142 米矢量风切变，阈值 0.020 s⁻¹。”\n"
        "  点“生成应用”，看页面标出的真实生成来源。预期 26 个时次达到阈值，15 段事件。\n"
        "4 点“大屏回放”，核对 04:20 的读数。打开“对照实验”，把阈值调到 0.030。\n\n"
        "不要同时运行两份服务。保持黑色窗口打开，结束时回到窗口按 Ctrl+C。\n"
        "模型服务只监听 127.0.0.1:17672。工坊地址以启动窗口打印的信息为准。\n"
        "若模型无法启动，可用“3 启动规则版”，或打开“实测风切变复盘.html”断网复算。\n"
        "模型版与规则版分别使用 data-model 和 data-rules。已有用户保存的个人设置优先。\n"
        "首次分发请使用原始压缩包，避免把运行后产生的账号、观测与个人配置转交他人。\n\n"
        "运行时附有 Python、llama.cpp、LLVM OpenMP 和 Qwen 模型的许可及来源。\n",
        encoding="utf-8-sig",
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="新建的便携目录，已有目录不会覆盖")
    parser.add_argument("--cache", type=Path, default=ROOT / "dist/cache")
    parser.add_argument("--offline", action="store_true", help="仅用已核验的本机缓存")
    args = parser.parse_args()
    out, cache = args.output.resolve(), args.cache.resolve()
    if out.exists() or out == cache or out in cache.parents or APP in out.parents or APP in cache.parents:
        parser.error("请选择应用源目录之外的新目录。缓存应独立保留。")
    cache.mkdir(parents=True, exist_ok=True)
    out.parent.mkdir(parents=True, exist_ok=True)
    for name in SOURCES:
        prepare(cache, name, args.offline)
    with tempfile.TemporaryDirectory(dir=out.parent, prefix=".portable-") as temporary:
        package = Path(temporary) / "studio"
        package.mkdir()
        assemble(package, cache)
        package.rename(out)
    print("便携包已就绪，请先运行模型自检。", out)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, IncompleteRead, zipfile.BadZipFile) as exc:
        raise SystemExit(f"准备便携包失败。{exc}") from exc
