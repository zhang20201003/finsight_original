#!/bin/bash

# FinSight 后端启动脚本

cd /home/maoyd/finsight/backend

# 清除可能冲突的环境变量
unset DATABASE_URL

# 设置正确的环境变量
export WIKI_ROOT=/home/maoyd/wiki
export FINSIGHT_AUTH_SECRET_KEY=$(openssl rand -hex 32)
export FINSIGHT_ALLOW_REGISTRATION=1

# 启动后端服务
echo "🚀 启动 FinSight 后端服务..."
echo "   监听地址: 0.0.0.0:10081"
echo "   允许注册: 是"
echo "   WIKI_ROOT: $WIKI_ROOT"
echo ""

uv run uvicorn main:app --host 0.0.0.0 --port 10081 --reload
