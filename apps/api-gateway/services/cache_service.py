# FinSight 项目深度分析与优化建议报告

**日期：** 2026-06-03
**分析者角色：** 资深程序员 + 财务总监
**项目规模：** 15个服务进程 | 93MB后端 | 517MB前端 | 2.4GB解析服务

---

## 📋 执行摘要

FinSight是一个**多智能体财务分析工作台**，技术栈先进（React 19、FastAPI、Hermes智能体），功能完整（财报下载→解析→分析→核查→跟踪→法务），但存在**架构复杂、资源低效、成本控制不足**的问题。

**关键发现：**
- ✅ **优势**：技术创新性强，证据可追溯，多智能体分工合理
- ⚠️ **警告**：15个独立进程无统一管理，LLM调用成本不透明，缺乏性能监控
- 🔴 **严重**：无容灾备份，敏感数据保护不足，缺乏成本预算控制

---

## 🔧 一、技术架构优化（程序员视角）

### 1.1 服务编排与部署 ⚠️⚠️⚠️

**问题诊断：**
```
现状：15个独立进程 → 手动启动 → 无监控 → 故障难定位
端口：5173(前端) → 10081(后端) → 8000(下载) → 5000(解析) → 8642-8652(5个Agent)
启动：start_all.sh仅启动3个服务，其余12个需手动执行
```

**解决方案：**
- ✅ 已创建 `docker-compose.yml` - 容器化编排
- ✅ 已创建 `supervisord.conf` - 进程管理
- ✅ 已创建 `tools/health_check.py` - 统一健康检查

**实施步骤：**
```bash
# 方案1：使用Supervisor（推荐生产环境）
sudo apt install supervisor
sudo cp supervisord.conf /etc/supervisor/conf.d/finsight.conf
sudo supervisorctl reread
sudo supervisorctl update
sudo supervisorctl status  # 查看所有服务状态

# 方案2：使用Docker Compose（推荐开发环境）
docker-compose up -d
docker-compose ps  # 查看服务状态
```

**预期效果：**
- 一键启动所有服务：从15步 → 1步
- 自动故障重启：可用性从 ~85% → 99%+
- 日志集中管理：排查时间从30分钟 → 5分钟

---

### 1.2 数据库架构优化 ⚠️⚠️

**问题诊断：**
```
当前使用：
- SQLite × 3 (backend/data/pet.db, pdf2md_web/tasks.db, backend/financial_metrics.db)
- PostgreSQL × 1 (pdf2md schema)
- Milvus × 1 (法律向量库)

问题：
1. SQLite不支持并发写入 → 多Agent同时访问会锁表
2. 3个SQLite文件 → 无法跨库关联查询
3. 缺乏事务一致性保护
```

**优化方案：**
```python
# 统一迁移到PostgreSQL
# 在 backend/database.py 中修改

from sqlalchemy import create_engine
from sqlalchemy.pool import QueuePool

# 替换SQLite
# OLD: engine = create_engine("sqlite:///./data/pet.db")

# NEW: 使用PostgreSQL连接池
DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql://postgres@localhost:5432/finsight"
)

engine = create_engine(
    DATABASE_URL,
    poolclass=QueuePool,
    pool_size=10,           # 连接池大小
    max_overflow=20,        # 最大溢出连接
    pool_pre_ping=True,     # 连接健康检查
    pool_recycle=3600,      # 1小时回收连接
    echo=False
)
```

**数据迁移脚本：**
```bash
# 1. 导出SQLite数据
sqlite3 backend/data/pet.db .dump > pet_dump.sql

# 2. 转换为PostgreSQL格式
sed 's/INTEGER PRIMARY KEY AUTOINCREMENT/SERIAL PRIMARY KEY/g' pet_dump.sql > pet_pg.sql

# 3. 导入PostgreSQL
psql -U postgres -d finsight -f pet_pg.sql
```

---

### 1.3 缓存策略优化 🔴

**问题诊断：**
```
现状：无缓存层 → 每次请求都查数据库/文件系统
影响：
- Wiki文件频繁读取：同一份年报可能被读取100+次
- LLM重复调用：相同问题重复消耗Token
- 数据库查询未缓存：报告列表每次都全表扫描
```

**解决方案：添加Redis缓存**

<function_calls>
<invoke name="Write">
<parameter name="content"># backend/services/cache_service.py
"""
Redis缓存服务 - 减少数据库查询和文件读取
"""
import json
import hashlib
from typing import Any, Optional
from redis import Redis
from functools import wraps

# Redis连接
redis_client = Redis(
    host=os.getenv("REDIS_HOST", "localhost"),
    port=int(os.getenv("REDIS_PORT", 6379)),
    db=0,
    decode_responses=True,
    socket_connect_timeout=5,
    socket_timeout=5,
)

def cache_key(*args, **kwargs) -> str:
    """生成缓存键"""
    key_str = f"{args}:{sorted(kwargs.items())}"
    return hashlib.md5(key_str.encode()).hexdigest()

def cached(ttl: int = 300):
    """缓存装饰器

    Args:
        ttl: 过期时间（秒），默认5分钟
    """
    def decorator(func):
        @wraps(func)
        async def wrapper(*args, **kwargs):
            # 生成缓存键
            key = f"finsight:{func.__name__}:{cache_key(*args, **kwargs)}"

            # 尝试从缓存获取
            try:
                cached_value = redis_client.get(key)
                if cached_value:
                    return json.loads(cached_value)
            except Exception as e:
                print(f"缓存读取失败: {e}")

            # 执行原函数
            result = await func(*args, **kwargs)

            # 写入缓存
            try:
                redis_client.setex(
                    key,
                    ttl,
                    json.dumps(result, ensure_ascii=False)
                )
            except Exception as e:
                print(f"缓存写入失败: {e}")

            return result
        return wrapper
    return decorator

def invalidate_cache(pattern: str):
    """清除缓存"""
    try:
        keys = redis_client.keys(f"finsight:{pattern}:*")
        if keys:
            redis_client.delete(*keys)
    except Exception as e:
        print(f"缓存清除失败: {e}")


# 使用示例：在 routers/wiki.py 中
from services.cache_service import cached, invalidate_cache

@router.get("/wiki/companies/list")
@cached(ttl=600)  # 缓存10分钟
async def get_companies_list():
    # 原有逻辑
    pass

@router.delete("/wiki/companies/{company_dir}/{result_type}/{filename}")
async def delete_report(company_dir: str, result_type: str, filename: str):
    # 删除操作
    ...
    # 清除相关缓存
    invalidate_cache(f"get_companies_list")
    invalidate_cache(f"get_company_reports:{company_dir}")
