# FinSight 性能与监控优化 - 第三阶段

**执行时间：1周**

---

## 步骤1：前端XSS防护（半天）

### 安装DOMPurify
```bash
cd /home/maoyd/finsight/finall_all_front_0516/front
npm install dompurify @types/dompurify
```

### 使用方式
```typescript
import DOMPurify from 'dompurify';

<div dangerouslySetInnerHTML={{ 
  __html: DOMPurify.sanitize(htmlContent)
}} />
```

---

## 步骤2：速率限制已实现（见第一阶段）

在 main.py 中已添加 slowapi 支持。

在关键端点使用：
```python
@router.post("/chat")
@limiter.limit("10/minute")
async def chat(request: Request, ...):
    pass
```

---

## 步骤3：结构化日志（1天）

### 安装依赖
```bash
uv add structlog python-json-logger
```

### 配置日志
```python
import structlog

logger = structlog.get_logger()

@router.post("/chat")
async def chat(...):
    logger.info("chat_request", user_id=user.id, session_id=session_id)
    try:
        result = await process_chat()
        logger.info("chat_success", user_id=user.id)
        return result
    except Exception as e:
        logger.error("chat_error", user_id=user.id, error=str(e))
        raise
```

---

## 步骤4：健康检查增强（半天）

在 routers/system.py 添加详细检查：

```python
@router.get("/system/health/detailed")
async def detailed_health():
    return {
        "database": check_database_connection(),
        "redis": check_redis_connection(),
        "hermes_agents": check_hermes_agents(),
        "disk_space": check_disk_space(),
        "memory": check_memory_usage()
    }
```

---

## 步骤5：审计日志（1天）

创建 services/audit_service.py：

```python
def log_audit(user_id: int, action: str, resource: str, details: dict):
    with Session(engine) as session:
        log = AuditLog(
            user_id=user_id,
            action=action,
            resource=resource,
            details=json.dumps(details),
            ip_address=request.client.host,
            created_at=datetime.utcnow()
        )
        session.add(log)
        session.commit()
```

在关键操作中调用审计日志。

---

## 验收清单
- [ ] DOMPurify集成
- [ ] 速率限制工作
- [ ] 结构化日志记录
- [ ] 健康检查详细
- [ ] 审计日志记录
