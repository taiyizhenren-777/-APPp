#!/usr/bin/env bash
# 阿里云 ECS / 轻量应用服务器 一键部署脚本
# 用法（在服务器上，仓库根目录执行）：
#   bash deploy/aliyun/deploy_ecs.sh            # 默认 8080
#   PORT=80 bash deploy/aliyun/deploy_ecs.sh    # 换端口
set -euo pipefail

APP_DIR="${APP_DIR:-$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)}"
PORT="${PORT:-8080}"
LOG="${LOG:-/var/log/leice-ai-studio.log}"

echo "==> 1/5 检查 Python"
if command -v python3 >/dev/null 2>&1; then
  echo "    python3: $(python3 -V 2>&1)"
else
  echo "    未找到 python3，尝试安装..."
  if command -v apt-get >/dev/null 2>&1; then
    apt-get update -y && apt-get install -y python3
  elif command -v yum >/dev/null 2>&1; then
    yum install -y python3
  else
    echo "[ERROR] 请先安装 Python 3.8+"; exit 1
  fi
fi

echo "==> 2/5 检查代码"
test -f "$APP_DIR/04_Project_Source/backend/radar_server.py" || {
  echo "[ERROR] 未找到 radar_server.py，请在仓库根目录执行本脚本"; exit 1; }

echo "==> 3/5 停止旧实例"
PID_FILE="$APP_DIR/.run/server.pid"
if [ -f "$PID_FILE" ] && kill -0 "$(cat "$PID_FILE")" 2>/dev/null; then
  kill "$(cat "$PID_FILE")" || true; sleep 1
  echo "    已停止旧进程 $(cat "$PID_FILE")"
else
  echo "    无旧进程"
fi
mkdir -p "$APP_DIR/.run"

echo "==> 4/5 后台启动 (0.0.0.0:$PORT)"
cd "$APP_DIR"
nohup python3 04_Project_Source/backend/radar_server.py --host 0.0.0.0 --port "$PORT" \
  > "$LOG" 2>&1 &
echo $! > "$PID_FILE"
echo "    pid=$(cat "$PID_FILE")  日志=$LOG"

echo "==> 5/5 健康检查"
ok=0
for i in $(seq 1 20); do
  if curl -sf "http://127.0.0.1:$PORT/health" >/dev/null 2>&1; then ok=1; break; fi
  sleep 1
done
if [ "$ok" != "1" ]; then
  echo "[ERROR] 启动失败，最近日志："; tail -n 30 "$LOG"; exit 1
fi

PUBIP="$(curl -s --max-time 3 http://100.100.100.200/latest/meta-data/eipv4 2>/dev/null || true)"
[ -z "${PUBIP:-}" ] && PUBIP="$(curl -s --max-time 3 https://ifconfig.me 2>/dev/null || echo '<你的公网IP>')"

echo
echo "==============================================="
echo " 部署成功"
echo "   Web 应用 : http://$PUBIP:$PORT/"
echo "   健康检查 : http://$PUBIP:$PORT/health"
echo "   契约接口 : http://$PUBIP:$PORT/radar/series/"
echo "   停止服务 : kill \$(cat $PID_FILE)"
echo "==============================================="
echo "提示：若浏览器打不开，请到阿里云控制台为该实例的安全组放行 $PORT 端口。"
