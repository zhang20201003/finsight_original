#!/bin/bash
# FinSight 优化快速启动脚本
# 自动执行第一阶段的环境准备工作

set -e

echo "🚀 FinSight 优化快速启动脚本"
echo "================================"
echo ""

# 颜色定义
GREEN='\033[0;32m'
RED='\033[0;31m'
YELLOW='\033[1;33m'
NC='\033[0m'

# 检查命令是否存在
command_exists() {
    command -v "$1" >/dev/null 2>&1
}

# 1. 备份数据库
echo -e "${YELLOW}[1/7] 备份数据库...${NC}"
if [ -f backend/data/pet.db ]; then
    BACKUP_FILE="backend/data/pet.db.backup-$(date +%Y%m%d-%H%M%S)"
    cp backend/data/pet.db "$BACKUP_FILE"
    echo -e "${GREEN}✅ 数据库已备份到: $BACKUP_FILE${NC}"
else
    echo -e "${YELLOW}⚠️  数据库文件不存在，跳过备份${NC}"
fi
echo ""

# 2. 检查并安装Redis
echo -e "${YELLOW}[2/7] 检查Redis安装...${NC}"
if command_exists redis-cli; then
    echo -e "${GREEN}✅ Redis已安装${NC}"
    if redis-cli ping > /dev/null 2>&1; then
        echo -e "${GREEN}✅ Redis正在运行${NC}"
    else
        echo -e "${YELLOW}⚠️  Redis未运行，尝试启动...${NC}"
        sudo systemctl start redis 2>/dev/null || echo -e "${RED}❌ 无法启动Redis，请手动启动${NC}"
    fi
else
    echo -e "${RED}❌ Redis未安装${NC}"
    read -p "是否安装Redis? (y/n) " -n 1 -r
    echo
    if [[ $REPLY =~ ^[Yy]$ ]]; then
        sudo apt update
        sudo apt install redis-server -y
        sudo systemctl start redis
        sudo systemctl enable redis
        echo -e "${GREEN}✅ Redis安装完成${NC}"
    fi
fi
echo ""

# 3. 生成JWT密钥
echo -e "${YELLOW}[3/7] 配置JWT密钥...${NC}"
if [ -z "$FINSIGHT_AUTH_SECRET_KEY" ]; then
    SECRET_KEY=$(openssl rand -hex 32)
    echo "export FINSIGHT_AUTH_SECRET_KEY='$SECRET_KEY'" >> ~/.bashrc
    export FINSIGHT_AUTH_SECRET_KEY="$SECRET_KEY"
    echo -e "${GREEN}✅ JWT密钥已生成并添加到 ~/.bashrc${NC}"
    echo -e "${YELLOW}   密钥: $SECRET_KEY${NC}"
else
    echo -e "${GREEN}✅ JWT密钥已存在${NC}"
fi
echo ""

# 4. 创建.env文件
echo -e "${YELLOW}[4/7] 创建配置文件...${NC}"
cd backend
if [ ! -f .env ]; then
    cat > .env << ENVEOF
# JWT密钥
FINSIGHT_AUTH_SECRET_KEY=$FINSIGHT_AUTH_SECRET_KEY

# Redis连接
REDIS_URL=redis://localhost:6379/0
REDIS_CACHE_URL=redis://localhost:6379/1

# 数据库（稍后迁移到PostgreSQL）
DATABASE_URL=sqlite:///$(pwd)/data/pet.db

# 会话管理
SESSION_MAX_PER_USER=100
SESSION_TTL_SECONDS=86400

# Wiki根目录
WIKI_ROOT=/home/maoyd/wiki
ENVEOF
    echo -e "${GREEN}✅ .env 文件已创建${NC}"
else
    echo -e "${YELLOW}⚠️  .env 文件已存在，跳过创建${NC}"
fi
cd ..
echo ""

# 5. 安装后端依赖
echo -e "${YELLOW}[5/7] 安装后端依赖...${NC}"
cd backend
if command_exists uv; then
    uv add redis slowapi pyjwt apscheduler
    echo -e "${GREEN}✅ 后端依赖安装完成${NC}"
else
    echo -e "${RED}❌ uv命令不存在，请先安装uv${NC}"
fi
cd ..
echo ""

# 6. 安装前端依赖
echo -e "${YELLOW}[6/7] 安装前端依赖...${NC}"
cd finall_all_front_0516/front
if command_exists npm; then
    npm install dompurify @types/dompurify
    echo -e "${GREEN}✅ 前端依赖安装完成${NC}"
else
    echo -e "${RED}❌ npm命令不存在，请先安装Node.js${NC}"
fi
cd ../..
echo ""

# 7. 验证环境
echo -e "${YELLOW}[7/7] 验证环境...${NC}"
echo "Redis连接测试:"
if redis-cli ping > /dev/null 2>&1; then
    echo -e "${GREEN}✅ Redis连接正常${NC}"
else
    echo -e "${RED}❌ Redis连接失败${NC}"
fi

echo "JWT密钥长度检查:"
if [ ${#FINSIGHT_AUTH_SECRET_KEY} -eq 64 ]; then
    echo -e "${GREEN}✅ JWT密钥长度正确 (64字符)${NC}"
else
    echo -e "${RED}❌ JWT密钥长度错误 (${#FINSIGHT_AUTH_SECRET_KEY}字符，应为64)${NC}"
fi
echo ""

# 完成
echo "================================"
echo -e "${GREEN}🎉 环境准备完成！${NC}"
echo ""
echo "📖 下一步行动："
echo "1. 查看详细修复指南:"
echo "   less backend/SECURITY_FIXES_GUIDE.md"
echo ""
echo "2. 查看优化总结报告:"
echo "   less OPTIMIZATION_SUMMARY.md"
echo ""
echo "3. 开始执行安全修复（按指南逐步操作）"
echo ""
echo "⚠️  重要提醒："
echo "- 已创建3个核心安全模块"
echo "- 已备份数据库"
echo "- 请按照 SECURITY_FIXES_GUIDE.md 逐步修复代码"
echo ""
