# FinSight 架构优化指南 - 第二阶段

**执行时间：1周**  
**前置条件：第一阶段安全修复已完成**

---

## 步骤1：PostgreSQL迁移（2天）

### 安装PostgreSQL
```bash
sudo apt install postgresql postgresql-contrib -y
sudo systemctl start postgresql
```

### 创建数据库
```bash
sudo -u postgres createuser finsight
sudo -u postgres createdb -O finsight finsight
```

### 更新配置
在 .env 添加：
```
DATABASE_URL=postgresql://finsight:password@localhost:5432/finsight
```

---

## 步骤2：自动清理机制（1天）

安装依赖：
```bash
uv add apscheduler
```

在 main.py 添加定时任务（每天凌晨2点清理）。

---

## 步骤3：Redis缓存（1天）

使用已创建的 services/cache_service.py

在路由中使用缓存装饰器：
```python
from services.cache_service import cache_result

@cache_result("wiki:list", ttl=300)
async def list_companies():
    pass
```

---

## 步骤4：数据库索引（1天）

创建性能索引：
```sql
CREATE INDEX idx_chatmessage_session_id ON chatmessage(session_id);
CREATE INDEX idx_user_username ON users(username);
```

---

## 验收清单
- [ ] PostgreSQL运行
- [ ] 定时清理配置
- [ ] Redis缓存生效
- [ ] 索引创建完成
