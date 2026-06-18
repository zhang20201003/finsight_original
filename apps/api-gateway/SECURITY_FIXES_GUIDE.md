# FinSight 安全修复实施指南

**执行时间：2-3天**  
**严重性：CRITICAL - 必须立即执行**

本指南提供分步骤的安全修复方案，已创建所需的新模块文件。

---

## 📦 已创建的新模块

✅ `backend/services/session_manager.py` - 多租户会话管理（Redis）  
✅ `backend/services/security_utils.py` - 安全验证工具  
✅ `backend/services/auth_dependencies.py` - JWT认证依赖

---

## 🚀 第一步：环境准备（30分钟）

### 1.1 安装Redis

```bash
# Ubuntu/Debian
sudo apt update
sudo apt install redis-server -y
sudo systemctl start redis
sudo systemctl enable redis

# 验证安装
redis-cli ping  # 应返回 PONG
```

### 1.2 安装Python依赖

```bash
cd /home/maoyd/finsight/backend
uv add redis slowapi python-multipart pyjwt
```

### 1.3 生成JWT密钥

```bash
# 生成强密钥并保存到环境变量
SECRET_KEY=$(openssl rand -hex 32)
echo "export FINSIGHT_AUTH_SECRET_KEY='$SECRET_KEY'" >> ~/.bashrc
source ~/.bashrc

# 验证
echo $FINSIGHT_AUTH_SECRET_KEY  # 应显示64字符的十六进制字符串
```

### 1.4 创建配置文件

```bash
cat > /home/maoyd/finsight/backend/.env << EOF
# JWT密钥（生产环境必须修改）
FINSIGHT_AUTH_SECRET_KEY=$FINSIGHT_AUTH_SECRET_KEY

# Redis连接
REDIS_URL=redis://localhost:6379/0

# 数据库
DATABASE_URL=sqlite:///$(pwd)/data/pet.db

# 会话管理
SESSION_MAX_PER_USER=100
SESSION_TTL_SECONDS=86400
EOF
```

---

## 🔧 第二步：修复全局会话变量（2小时）

### 2.1 修改 `routers/chat.py`

在文件开头添加导入：

```python
from services.session_manager import get_session_manager
from services.auth_dependencies import get_current_user
from models import User
```

**删除全局变量：**
```python
# ❌ 删除这两行
HERMES_SESSION_ID = "finsight-assistant-session"
HERMES_SESSION_PREFIX = "finsight-assistant"
```

**修改所有聊天端点，添加用户认证：**

```python
# 示例：修改 @router.post("/chat") 端点
@router.post("/chat", response_model=ChatResponse)
async def chat(
    request: ChatRequest,
    current_user: User = Depends(get_current_user),  # 新增
    sync_session: Session = Depends(get_session),
):
    # 获取会话管理器
    session_mgr = get_session_manager()
    
    # 从请求中获取session_id，如果没有则创建新会话
    session_id = request.session_id or session_mgr.create_session(
        user_id=str(current_user.id),
        profile="assistant"
    )
    
    # 验证会话属于当前用户
    session_mgr.validate_session(session_id, str(current_user.id))
    
    # 原有的聊天逻辑...
    # 将原来使用 HERMES_SESSION_ID 的地方替换为 session_id
```

**需要修改的端点列表：**
- `/chat` (POST)
- `/chat/stream` (POST)
- `/chat/stop` (POST)
- `/chat/active` (GET)
- `/chat/active/stream` (GET)
- `/chat/history` (GET)
- `/chat/sessions` (GET)
- `/chat/session` (POST)
- `/chat/session/{session_id}` (POST)
- `/chat/session` (DELETE)

### 2.2 同样修改其他聊天路由

- `routers/analysis.py` - 分析助手
- `routers/factchecker.py` - 核查助手
- `routers/tracking_agent.py` - 跟踪助手
- `routers/legal.py` - 法务助手

每个文件都需要：
1. 删除全局 `HERMES_SESSION_ID` 变量
2. 导入 `get_session_manager` 和 `get_current_user`
3. 所有端点添加 `current_user: User = Depends(get_current_user)`
4. 使用用户级会话ID替代全局变量

---

## 🛡️ 第三步：修复SQL注入和路径遍历（1小时）

### 3.1 修改 `routers/workflow.py`

在文件开头添加：

```python
from services.security_utils import (
    validate_table_name,
    safe_task_id,
    safe_path_join
)
```

**查找并替换所有 `_safe_task_id` 调用：**

```python
# 原代码（第92-112行附近）
def _safe_task_id(task_id: str) -> str:
    value = task_id.strip()
    if any(ch in value for ch in "/\\.."):
        raise HTTPException(400, "Invalid task_id")
    return value

# ✅ 删除这个函数，改用导入的 safe_task_id
```

**查找并替换所有SQL操作：**

```python
# 原代码（第792行附近）
cur.execute(f"insert or replace into {table} ({column_sql}) values ({placeholders})", values)

# ✅ 修改为
table = validate_table_name(table)  # 先验证
cur.execute(f"insert or replace into {table} ({column_sql}) values ({placeholders})", values)
```

**查找第803行、834行的类似SQL语句，都添加 `validate_table_name(table)`**

### 3.2 修改 `routers/downloads.py`

```python
from services.security_utils import safe_path_join

# 在文件访问的地方使用 safe_path_join
# 原代码：
file_path = REPORT_DOWNLOADS_ROOT / relative_path

# ✅ 修改为：
file_path = safe_path_join(REPORT_DOWNLOADS_ROOT, relative_path)
```

### 3.3 修改 `routers/wiki.py`

同样添加路径验证：

```python
from services.security_utils import safe_path_join, validate_company_dir, validate_file_extension

# 在公司目录访问时
company_dir = validate_company_dir(company_dir)

# 在文件访问时
file_path = safe_path_join(WIKI_ROOT, company_dir, filename)

# 在返回文件前验证扩展名
ALLOWED_EXTENSIONS = {'.html', '.json', '.md', '.csv', '.txt', '.png', '.jpg', '.jpeg', '.svg'}
validate_file_extension(filename, ALLOWED_EXTENSIONS)
```

---

## 🔐 第四步：启用全局认证（30分钟）

### 4.1 修改 `main.py`

```python
from services.auth_dependencies import get_current_user

# 删除或注释掉 "/api/auth" 的认证依赖（认证端点自身不需要认证）
app.include_router(auth.router, prefix="/api")

# ✅ 为所有业务路由添加认证依赖
app.include_router(
    pet.router, 
    prefix="/api",
    dependencies=[Depends(get_current_user)]
)

app.include_router(
    chat.router, 
    prefix="/api",
    dependencies=[Depends(get_current_user)]
)

app.include_router(
    achievements.router, 
    prefix="/api",
    dependencies=[Depends(get_current_user)]
)

app.include_router(
    analysis.router, 
    prefix="/api",
    dependencies=[Depends(get_current_user)]
)

app.include_router(
    factchecker.router, 
    prefix="/api",
    dependencies=[Depends(get_current_user)]
)

app.include_router(
    legal.router, 
    prefix="/api",
    dependencies=[Depends(get_current_user)]
)

app.include_router(
    tracking_agent.router, 
    prefix="/api",
    dependencies=[Depends(get_current_user)]
)

app.include_router(
    wiki.router, 
    prefix="/api",
    dependencies=[Depends(get_current_user)]
)

app.include_router(
    settings.router, 
    prefix="/api",
    dependencies=[Depends(get_current_user)]
)

app.include_router(
    system.router, 
    prefix="/api",
    dependencies=[Depends(get_current_user)]
)

app.include_router(
    downloads.router, 
    prefix="/api",
    dependencies=[Depends(get_current_user)]
)

app.include_router(
    workflow.router, 
    prefix="/api",
    dependencies=[Depends(get_current_user)]
)

app.include_router(
    source.router, 
    prefix="/api",
    dependencies=[Depends(get_current_user)]
)

app.include_router(
    eval_e2e.router, 
    prefix="/api",
    dependencies=[Depends(get_current_user)]
)
```

---

## ⚡ 第五步：添加速率限制和CORS收紧（30分钟）

### 5.1 修改 `main.py` - 添加速率限制

在文件开头添加：

```python
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.util import get_remote_address
from slowapi.errors import RateLimitExceeded
```

在 `app = FastAPI(...)` 之后添加：

```python
# 初始化速率限制器
limiter = Limiter(key_func=get_remote_address, default_limits=["100/minute"])
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
```

### 5.2 修改 `main.py` - 收紧CORS

```python
# 原代码：
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "tauri://localhost", "https://tauri.localhost"],
    allow_credentials=True,
    allow_methods=["*"],  # ❌ 太宽松
    allow_headers=["*"],  # ❌ 太宽松
)

# ✅ 修改为：
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "tauri://localhost",
        "https://tauri.localhost"
    ],
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "Authorization", "X-Session-ID", "Accept"],
    max_age=3600,
)
```

### 5.3 在关键端点添加自定义限流

```python
from slowapi import Limiter
from fastapi import Request

# 在 chat.py 中
@router.post("/chat")
@limiter.limit("10/minute")  # 每分钟10次聊天
async def chat(request: Request, ...):
    ...

@router.post("/chat/stream")
@limiter.limit("10/minute")
async def chat_stream(request: Request, ...):
    ...
```

---

## 🧪 第六步：测试验证（1小时）

### 6.1 启动服务

```bash
cd /home/maoyd/finsight/backend

# 加载环境变量
source .env

# 启动后端
WIKI_ROOT=/home/maoyd/wiki uv run uvicorn main:app --reload --host 0.0.0.0 --port 10081
```

### 6.2 测试认证

```bash
# 1. 注册用户
curl -X POST http://localhost:10081/api/auth/register \
  -H "Content-Type: application/json" \
  -d '{
    "username": "testuser",
    "email": "test@example.com",
    "password": "SecurePass123!",
    "full_name": "Test User"
  }'

# 2. 登录获取token
TOKEN=$(curl -X POST http://localhost:10081/api/auth/login \
  -H "Content-Type: application/json" \
  -d '{"username": "testuser", "password": "SecurePass123!"}' \
  | jq -r '.access_token')

echo "Token: $TOKEN"

# 3. 测试受保护的端点
curl http://localhost:10081/api/wiki/companies/list \
  -H "Authorization: Bearer $TOKEN"

# 4. 测试未授权访问（应该返回401）
curl http://localhost:10081/api/wiki/companies/list
```

### 6.3 测试会话隔离

```bash
# 创建两个用户，验证会话不互相干扰
# 用户A创建会话
curl -X POST http://localhost:10081/api/chat/session \
  -H "Authorization: Bearer $TOKEN_A"

# 用户B创建会话（应该获得不同的session_id）
curl -X POST http://localhost:10081/api/chat/session \
  -H "Authorization: Bearer $TOKEN_B"

# 用户A尝试访问用户B的会话（应该返回403）
curl -X POST http://localhost:10081/api/chat/session/{B_SESSION_ID} \
  -H "Authorization: Bearer $TOKEN_A"
```

### 6.4 测试路径遍历防护

```bash
# 应该被拒绝
curl "http://localhost:10081/api/wiki/companies/../../../etc/passwd" \
  -H "Authorization: Bearer $TOKEN"

# 应该被拒绝（无效UUID）
curl "http://localhost:10081/api/workflow/task/../../etc/passwd/status" \
  -H "Authorization: Bearer $TOKEN"
```

### 6.5 测试速率限制

```bash
# 快速发送请求，应该在超过限制后返回429
for i in {1..15}; do
  curl -X POST http://localhost:10081/api/chat \
    -H "Authorization: Bearer $TOKEN" \
    -H "Content-Type: application/json" \
    -d '{"message": "test"}' &
done
wait
```

---

## 📝 第七步：更新前端配置（30分钟）

前端需要修改以支持JWT认证。

### 7.1 创建认证存储

```bash
cd /home/maoyd/finsight/finall_all_front_0516/front/src
mkdir -p utils
```

创建 `src/utils/auth.ts`:

```typescript
// Token管理
export const setAuthToken = (token: string) => {
  localStorage.setItem('finsight_token', token);
};

export const getAuthToken = (): string | null => {
  return localStorage.getItem('finsight_token');
};

export const removeAuthToken = () => {
  localStorage.removeItem('finsight_token');
};

// API请求包装器
export const authFetch = async (url: string, options: RequestInit = {}) => {
  const token = getAuthToken();
  
  const headers = {
    ...options.headers,
    ...(token ? { Authorization: `Bearer ${token}` } : {}),
  };

  const response = await fetch(url, { ...options, headers });

  if (response.status === 401) {
    removeAuthToken();
    window.location.href = '/login';
  }

  return response;
};
```

### 7.2 修改所有API调用

在所有组件中，将 `fetch` 替换为 `authFetch`:

```typescript
// 原代码
const response = await fetch('/api/chat', { method: 'POST', ... });

// ✅ 修改为
import { authFetch } from '../utils/auth';
const response = await authFetch('/api/chat', { method: 'POST', ... });
```

---

## ✅ 验收清单

完成后检查以下项目：

- [ ] Redis服务运行正常
- [ ] JWT密钥已设置（64字符十六进制）
- [ ] 所有聊天路由使用用户级会话
- [ ] 所有数据库表名经过白名单验证
- [ ] 所有文件路径经过边界检查
- [ ] 所有业务路由启用认证
- [ ] CORS配置收紧到最小权限
- [ ] 速率限制已添加
- [ ] 测试通过：认证、会话隔离、路径遍历防护、速率限制
- [ ] 前端使用JWT token访问API

---

## 🚨 常见问题排查

### 问题1：Redis连接失败

```bash
# 检查Redis是否运行
redis-cli ping

# 如果未运行
sudo systemctl start redis

# 检查端口
netstat -tlnp | grep 6379
```

### 问题2：JWT验证失败

```bash
# 验证密钥是否设置
echo $FINSIGHT_AUTH_SECRET_KEY

# 如果未设置
export FINSIGHT_AUTH_SECRET_KEY="$(openssl rand -hex 32)"
```

### 问题3：认证后仍返回401

检查 `auth.py` 中的 `User` model 是否存在 `is_active` 字段。如果不存在，添加：

```python
class User(SQLModel, table=True):
    # ...existing fields...
    is_active: bool = Field(default=True)
```

然后运行数据库迁移。

---

## 📊 修复进度跟踪

| 步骤 | 预计时间 | 完成状态 |
|------|---------|---------|
| 1. 环境准备 | 30分钟 | ⬜ |
| 2. 修复全局会话 | 2小时 | ⬜ |
| 3. SQL注入和路径遍历 | 1小时 | ⬜ |
| 4. 启用全局认证 | 30分钟 | ⬜ |
| 5. 速率限制和CORS | 30分钟 | ⬜ |
| 6. 测试验证 | 1小时 | ⬜ |
| 7. 更新前端 | 30分钟 | ⬜ |
| **总计** | **6小时** | **0/7** |

---

## 📞 需要帮助？

如果遇到问题，检查日志：

```bash
# 后端日志
tail -f /home/maoyd/finsight/backend/backend_runtime.log

# Redis日志
sudo tail -f /var/log/redis/redis-server.log
```

**下一步：** 完成这些修复后，继续第二阶段的架构优化（PostgreSQL迁移、自动清理机制等）。
