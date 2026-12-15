"""供 build_portable.py 复制到便携目录。只在本机运行，沿用工坊的账号和校验逻辑。"""
import argparse
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from contextlib import contextmanager, nullcontext

ROOT = Path(__file__).resolve().parent
ALIAS = "qwen2.5-coder-1.5b-instruct"
MODEL = ALIAS + "-q4_k_m.gguf"
HOST = "127.0.0.1"
PORT = 17672


@contextmanager
def inference():
    """与工坊共用命令窗口。端口已占用时不向未知服务提交试题。"""
    with socket.socket() as probe:
        try:
            probe.bind((HOST, PORT))
        except OSError as exc:
            raise RuntimeError(f"端口 {PORT} 已占用，请先关闭另一份本地模型。") from exc
    runtime = ROOT / "runtime"
    if sys.platform == "win32":
        system = Path(os.environ["SystemRoot"]) / "System32"
        for name in ("msvcp140.dll", "vcruntime140.dll", "vcruntime140_1.dll"):
            if not (system / name).is_file() and not (runtime / "llama" / name).is_file():
                raise RuntimeError(
                    f"缺少 {name}。请在赛前从微软安装 Visual C++ v14 运行库（x64），"
                    "再重新自检。https://aka.ms/vc14/vc_redist.x64.exe"
                )
    url = f"http://{HOST}:{PORT}"
    threads = max(1, min(8, (os.cpu_count() or 2) // 2))
    args = [
        str(runtime / "llama/llama-server.exe"), "--model", MODEL, "--alias", ALIAS,
        "--host", HOST, "--port", str(PORT), "--ctx-size", "8192", "--parallel", "1",
        "--threads", str(threads), "--threads-batch", str(min(12, threads * 2)),
        "--offline", "--no-ui", "--no-warmup", "--cors-origins", "localhost",
        "--no-cors-credentials", "--log-colors", "off", "-lv", "1",
    ]
    print("正在加载本地 Qwen2.5-Coder 1.5B …", flush=True)
    # llama-server 继承当前控制台。用户可一次关闭整个窗口。
    proc = subprocess.Popen(args, cwd=runtime)
    try:
        client = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        deadline = time.monotonic() + 100
        while time.monotonic() < deadline:
            if proc.poll() is not None:
                raise RuntimeError(f"模型服务已退出，退出码 {proc.returncode}。")
            try:
                with client.open(url + "/health", timeout=2) as response:
                    if response.status == 200 and proc.poll() is None:
                        break
            except OSError:
                pass  # 模型加载期间会短暂拒绝连接或返回 503。
            time.sleep(0.3)
        else:
            raise RuntimeError("等待模型就绪超时。请在本机磁盘解压后重试。")
        print("本地模型已就绪。", flush=True)
        yield url + "/v1"
    finally:
        if proc.poll() is None:
            proc.terminate()
        proc.wait(timeout=10)


def check_model():
    import db
    import studio

    # 自检不创建演示账号，也不读取比赛时的账号、数据或模型设置。
    with tempfile.TemporaryDirectory(dir=ROOT) as scratch:
        db.set_data_dir(scratch)
        db.init_db()
        day = json.loads((ROOT / "app/seed/dbs_2026-09-02.json").read_text(encoding="utf-8"))
        result = studio.compile_app("分析 127–142 米矢量风切变，阈值 0.020 s⁻¹。", day)
        spec = result["spec"]
        if (result["mode"] != "model" or spec["metric"] != "vector_shear"
                or (spec["lower_m"], spec["upper_m"], spec["threshold"]) != (127, 142, 0.02)):
            raise RuntimeError(f"本次未通过模型生成检查。{result.get('notice', '')}")
        print("自检通过。本机模型已生成风切变模块，并通过语法和数据绑定校验。", flush=True)


def main():
    parser = argparse.ArgumentParser(description="启动气象智创工厂便携版")
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--check", action="store_true")
    modes.add_argument("--rules", action="store_true")
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()
    os.environ.pop("DATABASE_URL", None)
    os.environ["STORAGE_BACKEND"] = "local"
    os.environ["NO_PROXY"] = os.environ["no_proxy"] = "127.0.0.1,localhost"
    os.environ["COOKIE_SECURE"] = "0"
    sys.path.insert(0, str(ROOT / "app"))
    import db
    import server

    # 只改这个便携进程的默认值，已保存的用户配置仍由工坊优先读取。
    db.DEFAULT_SETTINGS.update(net_weather="0", net_literature="0", net_datasource="0", net_search="0")
    with (nullcontext(None) if args.rules else inference()) as endpoint:
        if endpoint:
            db.DEFAULT_SETTINGS.update(llm_backend="custom", llm_provider="ollama",
                                       llm_endpoint=endpoint, llm_model=ALIAS)
        else:
            db.DEFAULT_SETTINGS["llm_backend"] = "off"
        if args.check:
            check_model()
            return 0
        folder = "data-model" if endpoint else "data-rules"
        print("首次使用请在浏览器中注册。账号仅保存在本目录下的 " + folder, flush=True)
        sys.argv = [sys.argv[0], "--host", HOST, "--data-dir", str(ROOT / folder)]
        if args.no_browser:
            sys.argv.append("--no-browser")
        return server.main()


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        raise SystemExit(130)
    except (RuntimeError, ValueError, OSError, subprocess.TimeoutExpired) as error:
        print(f"启动失败。{error}", file=sys.stderr)
        print("请检查运行环境。也可用规则版或直接打开实测风切变复盘 HTML。", file=sys.stderr)
        raise SystemExit(1)
