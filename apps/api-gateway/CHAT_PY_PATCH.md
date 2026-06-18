# chat.py 会话管理修复补丁

本文档提供 chat.py 的具体修复步骤。

---

## 🔴 当前问题

**第45-46行：全局会话变量**
```python
HERMES_SESSION_ID = "finsight-assistant-session"  # ❌ 所有用户共享
HERMES_SESSION_PREFIX = "finsight-assistant"
```

这导致：
- 用户A创建会话时覆盖用户B的会话
- 所有用户看到相同的聊天记录
- 严重的隐私泄露问题

---

## ✅ 修复方案

### 步骤1：删除全局变量（第45-46行）

```python
# ❌ 删除这两行
HERMES_SESSION_ID = "finsight-assistant-session"
HERMES_SESSION_PREFIX = "finsight-assistant"
```

### 步骤2：在文件开头添加导入（第42行后）

```python
from services.session_manager import get_session_manager
from services.auth_dependencies import get_current_user
from models import User
```

### 步骤3：创建会话辅助函数（第90行前）

```python
def get_or_create_session(user_id: str, profile: str = "assistant", session_id: str = None) -> str:
    """获取或创建用户会话"""
    session_mgr = get_session_manager()
    
    if session_id:
        # 验证会话属于当前用户
        try:
            session_mgr.validate_session(session_id, user_id)
            return session_id
        except:
            pass  # 会话无效，创建新的
    
    # 创建新会话
    return session_mgr.create_session(user_id, profile)
```

### 步骤4：修改所有聊天端点

#### 4.1 修改 POST /chat（第494行）

**原代码：**
```python
@router.post("/chat", response_model=ChatResponse)
async def chat(
    req: ChatRequest,
    sync_session: Session = Depends(get_session),
    async_session: AsyncSession = Depends(get_async_session),
):
```

**修改为：**
```python
@router.post("/chat", response_model=ChatResponse)
async def chat(
    req: ChatRequest,
    current_user: User = Depends(get_current_user),  # 新增
    sync_session: Session = Depends(get_session),
    async_session: AsyncSession = Depends(get_async_session),
):
    # 获取用户级会话ID
    session_id = get_or_create_session(
        user_id=str(current_user.id),
        profile="assistant",
        session_id=req.session_id if hasattr(req, 'session_id') else None
    )
```

然后替换所有 `HERMES_SESSION_ID` 为 `session_id`：
- 第501行：`HERMES_SESSION_ID` → `session_id`
- 第502行：`HERMES_SESSION_ID` → `session_id`
- 第508行：`session_id=HERMES_SESSION_ID` → `session_id=session_id`

#### 4.2 修改 POST /chat/stream（第525行）

**原代码：**
```python
@router.post("/chat/stream")
async def chat_stream(
    req: ChatRequest,
    request: Request,
    async_session: AsyncSession = Depends(get_async_session),
):
```

**修改为：**
```python
@router.post("/chat/stream")
async def chat_stream(
    req: ChatRequest,
    request: Request,
    current_user: User = Depends(get_current_user),  # 新增
    async_session: AsyncSession = Depends(get_async_session),
):
    # 获取用户级会话ID
    session_id = get_or_create_session(
        user_id=str(current_user.id),
        profile="assistant",
        session_id=req.session_id if hasattr(req, 'session_id') else None
    )
```

替换：
- 第542行：`HERMES_SESSION_ID` → `session_id`
- 第543行：`HERMES_SESSION_ID` → `session_id`
- 第558行：`session_id=HERMES_SESSION_ID` → `session_id=session_id`

#### 4.3 修改 POST /chat/stop（第570行）

**原代码：**
```python
@router.post("/chat/stop")
async def stop_chat():
    return await stop_active_run("finsight_assistant", HERMES_SESSION_ID)
```

**修改为：**
```python
@router.post("/chat/stop")
async def stop_chat(
    current_user: User = Depends(get_current_user),
    session_id: str = None  # 从请求参数获取
):
    if not session_id:
        raise HTTPException(400, "session_id is required")
    
    # 验证会话
    session_mgr = get_session_manager()
    session_mgr.validate_session(session_id, str(current_user.id))
    
    return await stop_active_run("finsight_assistant", session_id)
```

#### 4.4 修改 GET /chat/active（第575行）

**原代码：**
```python
@router.get("/chat/active")
async def active_chat():
    return get_active_run_snapshot("finsight_assistant", HERMES_SESSION_ID)
```

**修改为：**
```python
@router.get("/chat/active")
async def active_chat(
    current_user: User = Depends(get_current_user),
    session_id: str = None
):
    if not session_id:
        raise HTTPException(400, "session_id is required")
    
    # 验证会话
    session_mgr = get_session_manager()
    session_mgr.validate_session(session_id, str(current_user.id))
    
    return get_active_run_snapshot("finsight_assistant", session_id)
```

#### 4.5 修改 GET /chat/active/stream（第580行）

**原代码：**
```python
@router.get("/chat/active/stream")
async def active_chat_stream(request: Request, offset: int = 0):
    if not has_active_run("finsight_assistant", HERMES_SESSION_ID):
        raise HTTPException(404, "No active run")
    
    async def gen():
        async for event in stream_active_run_events(
            "finsight_assistant",
            session_id=HERMES_SESSION_ID,
            offset=offset,
        ):
            yield event
    return EventSourceResponse(gen())
```

**修改为：**
```python
@router.get("/chat/active/stream")
async def active_chat_stream(
    request: Request,
    offset: int = 0,
    session_id: str = None,
    current_user: User = Depends(get_current_user)
):
    if not session_id:
        raise HTTPException(400, "session_id is required")
    
    # 验证会话
    session_mgr = get_session_manager()
    session_mgr.validate_session(session_id, str(current_user.id))
    
    if not has_active_run("finsight_assistant", session_id):
        raise HTTPException(404, "No active run")
    
    async def gen():
        async for event in stream_active_run_events(
            "finsight_assistant",
            session_id=session_id,
            offset=offset,
        ):
            yield event
    return EventSourceResponse(gen())
```

#### 4.6 修改 GET /chat/history（第594行）

**原代码：**
```python
@router.get("/chat/history")
async def chat_history(
    limit: int = HISTORY_LIMIT,
    async_session: AsyncSession = Depends(get_async_session),
):
    return await chat_history_response(async_session, HERMES_SESSION_ID, limit=limit)
```

**修改为：**
```python
@router.get("/chat/history")
async def chat_history(
    limit: int = HISTORY_LIMIT,
    session_id: str = None,
    current_user: User = Depends(get_current_user),
    async_session: AsyncSession = Depends(get_async_session),
):
    # 如果没有提供session_id，获取用户最新的会话
    if not session_id:
        session_mgr = get_session_manager()
        sessions = session_mgr.list_user_sessions(str(current_user.id), "assistant", limit=1)
        if sessions:
            session_id = sessions[0]["session_id"]
        else:
            return {"messages": [], "session_id": None}
    
    # 验证会话
    session_mgr = get_session_manager()
    session_mgr.validate_session(session_id, str(current_user.id))
    
    return await chat_history_response(async_session, session_id, limit=limit)
```

#### 4.7 修改 GET /chat/sessions（第602行）

**原代码：**
```python
@router.get("/chat/sessions")
async def chat_sessions(
    limit: int = 20,
    async_session: AsyncSession = Depends(get_async_session),
):
    statement = (
        select(ChatMessage.session_id, ...)
        .where(ChatMessage.session_id.startswith(HERMES_SESSION_PREFIX))
        ...
    )
```

**修改为：**
```python
@router.get("/chat/sessions")
async def chat_sessions(
    limit: int = 20,
    current_user: User = Depends(get_current_user),
    async_session: AsyncSession = Depends(get_async_session),
):
    # 直接从Redis获取用户的会话列表
    session_mgr = get_session_manager()
    sessions = session_mgr.list_user_sessions(
        str(current_user.id),
        "assistant",
        limit=limit
    )
    
    return {"sessions": sessions}
```

#### 4.8 修改 POST /chat/session（第653行）

**原代码：**
```python
@router.post("/chat/session")
async def create_session():
    global HERMES_SESSION_ID
    HERMES_SESSION_ID = f"finsight-assistant-{uuid.uuid4().hex[:8]}"
    return {"session_id": HERMES_SESSION_ID}
```

**修改为：**
```python
@router.post("/chat/session")
async def create_session(current_user: User = Depends(get_current_user)):
    session_mgr = get_session_manager()
    session_id = session_mgr.create_session(
        user_id=str(current_user.id),
        profile="assistant"
    )
    return {"session_id": session_id}
```

#### 4.9 修改 POST /chat/session/{session_id}（第660行左右）

**原代码：**
```python
@router.post("/chat/session/{session_id}")
async def switch_session(session_id: str):
    global HERMES_SESSION_ID
    HERMES_SESSION_ID = session_id
    return {"session_id": session_id}
```

**修改为：**
```python
@router.post("/chat/session/{session_id}")
async def switch_session(
    session_id: str,
    current_user: User = Depends(get_current_user)
):
    # 验证会话属于当前用户
    session_mgr = get_session_manager()
    session_mgr.validate_session(session_id, str(current_user.id))
    
    return {"session_id": session_id}
```

#### 4.10 修改 DELETE /chat/session（第670行左右）

**原代码：**
```python
@router.delete("/chat/session")
async def delete_session(async_session: AsyncSession = Depends(get_async_session)):
    # 删除当前会话的所有消息
    statement = delete(ChatMessage).where(ChatMessage.session_id == HERMES_SESSION_ID)
    await async_session.exec(statement)
    await async_session.commit()
    
    # 创建新会话
    global HERMES_SESSION_ID
    HERMES_SESSION_ID = f"finsight-assistant-{uuid.uuid4().hex[:8]}"
    return {"session_id": HERMES_SESSION_ID}
```

**修改为：**
```python
@router.delete("/chat/session")
async def delete_session(
    session_id: str = None,
    current_user: User = Depends(get_current_user),
    async_session: AsyncSession = Depends(get_async_session)
):
    if not session_id:
        raise HTTPException(400, "session_id is required")
    
    # 验证并删除会话
    session_mgr = get_session_manager()
    session_mgr.delete_session(session_id, str(current_user.id))
    
    # 删除数据库中的聊天记录
    from sqlmodel import delete
    statement = delete(ChatMessage).where(ChatMessage.session_id == session_id)
    await async_session.exec(statement)
    await async_session.commit()
    
    # 创建新会话
    new_session_id = session_mgr.create_session(
        user_id=str(current_user.id),
        profile="assistant"
    )
    
    return {"session_id": new_session_id}
```

---

## 📝 修改总结

**需要修改的行数：**
- 删除：2行（全局变量）
- 添加导入：3行
- 添加辅助函数：15行
- 修改端点：10个函数（约50行修改）

**总计：约70行代码修改**

---

## ✅ 验证修改

修改后运行测试：

```bash
# 1. 创建两个用户
curl -X POST http://localhost:10081/api/auth/register \
  -H "Content-Type: application/json" \
  -d '{"username": "user1", "email": "user1@test.com", "password": "pass123"}'

curl -X POST http://localhost:10081/api/auth/register \
  -H "Content-Type: application/json" \
  -d '{"username": "user2", "email": "user2@test.com", "password": "pass123"}'

# 2. 登录获取token
TOKEN1=$(curl -X POST http://localhost:10081/api/auth/login \
  -d '{"username": "user1", "password": "pass123"}' | jq -r '.access_token')

TOKEN2=$(curl -X POST http://localhost:10081/api/auth/login \
  -d '{"username": "user2", "password": "pass123"}' | jq -r '.access_token')

# 3. 用户1创建会话
SESSION1=$(curl -X POST http://localhost:10081/api/chat/session \
  -H "Authorization: Bearer $TOKEN1" | jq -r '.session_id')

# 4. 用户2创建会话（应该不同）
SESSION2=$(curl -X POST http://localhost:10081/api/chat/session \
  -H "Authorization: Bearer $TOKEN2" | jq -r '.session_id')

# 5. 验证会话ID不同
echo "User1 Session: $SESSION1"
echo "User2 Session: $SESSION2"
test "$SESSION1" != "$SESSION2" && echo "✅ 会话隔离成功" || echo "❌ 会话隔离失败"

# 6. 用户1尝试访问用户2的会话（应该返回403）
curl -X GET "http://localhost:10081/api/chat/history?session_id=$SESSION2" \
  -H "Authorization: Bearer $TOKEN1"
```

预期结果：
- 两个用户的session_id不同
- 用户1无法访问用户2的会话（返回403）
- 每个用户只能看到自己的聊天记录

---

## 🚨 注意事项

1. **备份原文件**
   ```bash
   cp backend/routers/chat.py backend/routers/chat.py.backup
   ```

2. **分批修改**
   - 先修改导入和辅助函数
   - 然后逐个修改端点
   - 每修改一个就测试一次

3. **如果出错**
   ```bash
   # 回滚
   mv backend/routers/chat.py.backup backend/routers/chat.py
   ```

4. **同样修改其他4个路由文件**
   - `routers/analysis.py`
   - `routers/factchecker.py`
   - `routers/tracking_agent.py`
   - `routers/legal.py`

---

完成这个文件后，继续修复其他文件！
