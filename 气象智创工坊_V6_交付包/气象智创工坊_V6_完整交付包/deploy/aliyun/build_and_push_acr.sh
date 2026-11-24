#!/usr/bin/env bash
# 阿里云容器镜像服务（ACR）构建并推送；随后可在函数计算 FC / 云托管用自定义容器部署
# 用法：bash deploy/aliyun/build_and_push_acr.sh registry.cn-hangzhou.aliyuncs.com <命名空间> <镜像名> [标签]
set -euo pipefail

REGISTRY="${1:-registry.cn-hangzhou.aliyuncs.com}"
NAMESPACE="${2:?用法: $0 <registry> <namespace> <image> [tag]}"
IMAGE="${3:?缺少镜像名}"
TAG="${4:-6.2}"

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
FULL="$REGISTRY/$NAMESPACE/$IMAGE:$TAG"

echo "==> 1/4 登录 ACR（需要先在控制台设置固定密码）"
docker login "$REGISTRY"

echo "==> 2/4 构建镜像"
docker build -f "$REPO_ROOT/04_Project_Source/Dockerfile" -t "$FULL" "$REPO_ROOT"

echo "==> 3/4 推送镜像"
docker push "$FULL"

echo "==> 4/4 完成"
echo "镜像地址：$FULL"
echo
echo "接下来在阿里云控制台："
echo "  函数计算 FC → 创建函数 → 自定义容器 → 镜像 $FULL → 监听端口 8080 → 创建 HTTP 触发器"
echo "  或 云托管 / ACK → 使用同一镜像 → 服务端口 8080"
