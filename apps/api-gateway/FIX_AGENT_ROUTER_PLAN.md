# agent_chat_router.py 修复计划

## 问题分析

agent_chat_router.py 是一个通用路由生成器，被4个助手文件使用：
- analysis.py（分析助手）
- factchecker.py（事实核查助手）
- tracking_agent.py（跟踪助手）
- legal.py（法务助手）

当前问题：
1. 使用 AgentChatSessionState 类存储全局会话状态
2. 所有用户共享同一个session_id
3. 没有用户认证

## 修复策略

### 方案A：重构为用户级会话（彻底）
完全重写 agent_chat_router.py，移除全局状态，每个端点都：
- 添加 `current_user: User = Depends(get_current_user)`
- 调用 `get_or_create_session(user_id, profile)`
- 验证会话所有权

**优点：** 与chat.py保持一致，完全安全
**缺点：** 需要重写275行代码，耗时1小时

### 方案B：简化修复（快速）⭐ 推荐
直接修改4个调用文件（analysis.py等），不使用通用生成器：
- 删除对 create_agent_chat_router 的调用
- 复制chat.py的端点代码
- 修改profile参数

**优点：** 快速（30分钟），逻辑清晰
**缺点：** 代码重复（但更容易维护）

### 方案C：混合方案（平衡）
保留 agent_chat_router.py 作为工具函数，但：
- 移除全局状态类
- 每个调用文件自己定义端点
- 使用工具函数处理公共逻辑

**优点：** 代码复用，逻辑清晰
**缺点：** 需要同时修改多个文件

## 推荐：方案B

理由：
1. 最快完成（30分钟 vs 1小时）
2. 代码更清晰易懂
3. 与chat.py保持一致
4. 避免复杂的抽象

## 实施步骤（方案B）

对每个文件（analysis.py, factchecker.py, tracking_agent.py, legal.py）：

1. **删除旧代码**
   ```python
   # 删除这些
   ANALYSIS_SESSION_ID = "..."
   ANALYSIS_SESSION_PREFIX = "..."
   _set_analysis_session_id()
   _routes = create_agent_chat_router(...)
   ```

2. **添加导入**
   ```python
   from fastapi import APIRouter, Depends, HTTPException, Request
   from services.session_manager import get_session_manager
   from services.auth_dependencies import get_current_user
   from models import User
   ```

3. **创建路由和辅助函数**
   ```python
   router = APIRouter(tags=["analysis"])
   
   def get_or_create_session(user_id: str, profile: str = "analysis", session_id: str = None) -> str:
       # 复制chat.py的实现
   ```

4. **复制chat.py的端点**
   - POST /chat → POST /analysis/chat
   - 修改profile参数为对应的助手名称

## 预计时间

- analysis.py: 8分钟
- factchecker.py: 7分钟
- tracking_agent.py: 7分钟
- legal.py: 7分钟
- 测试验证: 5分钟
**总计：** 35分钟

## 后续优化（可选）

完成方案B后，如果需要，可以：
1. 提取公共逻辑到新的工具模块
2. 创建端点装饰器简化代码
3. 重构为类似chat.py的结构

但这些都不是必须的，当前方案已经足够安全和清晰。
