"""
认证与权限管理路由
提供用户登录、注册、权限验证等API
"""
from datetime import timedelta
import os
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, status, Request
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlmodel import Session, select

from database import get_session
from services.auth_service import (
    User, AuditLog, ReportReview,
    AuthService, PermissionChecker, AuditLogger, ReportSignature,
    LoginRequest, LoginResponse, UserCreate, UserUpdate, ReportReviewCreate,
    UserRole,
)

router = APIRouter(prefix="/auth", tags=["authentication"])
security = HTTPBearer()


def _demo_mode_enabled() -> bool:
    return os.getenv("FINSIGHT_DEMO_MODE", "1").strip().lower() not in {"0", "false", "no", "off"}


def _login_response_for_user(user: User) -> LoginResponse:
    access_token = AuthService.create_access_token(
        data={"sub": user.username, "role": user.role}
    )
    return LoginResponse(
        access_token=access_token,
        user={
            "id": user.id,
            "username": user.username,
            "email": user.email,
            "full_name": user.full_name,
            "role": user.role,
        }
    )

# ============ 依赖注入 ============

async def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security),
    session: Session = Depends(get_session),
) -> User:
    """获取当前登录用户"""
    token = credentials.credentials
    payload = AuthService.decode_token(token)

    if payload is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="无效的访问令牌",
            headers={"WWW-Authenticate": "Bearer"},
        )

    username: str = payload.get("sub")
    if username is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="令牌格式错误",
        )

    user = session.exec(select(User).where(User.username == username)).first()
    if user is None or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="用户不存在或已被禁用",
        )

    return user


def require_permission(permission: str):
    """权限依赖工厂"""
    async def permission_checker(current_user: User = Depends(get_current_user)):
        if not PermissionChecker.has_permission(current_user, permission):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"权限不足：需要 {permission} 权限",
            )
        return current_user
    return permission_checker


# ============ 认证接口 ============

@router.post("/login", response_model=LoginResponse)
def login(
    login_data: LoginRequest,
    request: Request,
    session: Session = Depends(get_session),
):
    """用户登录"""
    # 查找用户
    user = session.exec(select(User).where(User.username == login_data.username)).first()

    if not user or not AuthService.verify_password(login_data.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="用户名或密码错误",
        )

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="用户已被禁用",
        )

    # 更新最后登录时间
    from datetime import datetime
    user.last_login = datetime.utcnow()
    session.add(user)
    session.commit()

    # 记录审计日志
    AuditLogger.log_action(
        session=session,
        user_id=user.id,
        action="LOGIN",
        resource_type="auth",
        resource_id=str(user.id),
        ip_address=request.client.host if request.client else None,
        user_agent=request.headers.get("user-agent"),
    )

    return _login_response_for_user(user)


@router.post("/demo-login", response_model=LoginResponse)
def demo_login(
    request: Request,
    session: Session = Depends(get_session),
):
    """演示模式自动登录。生产环境可通过 FINSIGHT_DEMO_MODE=0 关闭。"""
    if not _demo_mode_enabled():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="演示登录未启用")

    username = os.getenv("FINSIGHT_DEMO_USERNAME", "admin")
    user = session.exec(select(User).where(User.username == username)).first()
    if user is None or not user.is_active:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="演示用户不可用")

    from datetime import datetime
    user.last_login = datetime.utcnow()
    session.add(user)
    session.commit()

    AuditLogger.log_action(
        session=session,
        user_id=user.id,
        action="DEMO_LOGIN",
        resource_type="auth",
        resource_id=str(user.id),
        ip_address=request.client.host if request.client else None,
        user_agent=request.headers.get("user-agent"),
    )

    return _login_response_for_user(user)


@router.post("/logout")
def logout(
    request: Request,
    current_user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
):
    """用户登出"""
    AuditLogger.log_action(
        session=session,
        user_id=current_user.id,
        action="LOGOUT",
        resource_type="auth",
        resource_id=str(current_user.id),
        ip_address=request.client.host if request.client else None,
    )

    return {"message": "登出成功"}


@router.get("/me")
def get_current_user_info(current_user: User = Depends(get_current_user)):
    """获取当前用户信息"""
    return {
        "id": current_user.id,
        "username": current_user.username,
        "email": current_user.email,
        "full_name": current_user.full_name,
        "role": current_user.role,
        "is_active": current_user.is_active,
        "created_at": current_user.created_at,
        "last_login": current_user.last_login,
    }


# ============ 用户管理接口（需要管理员权限） ============

@router.post("/users", dependencies=[Depends(require_permission("user.manage"))])
def create_user(
    user_data: UserCreate,
    request: Request,
    current_user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
):
    """创建用户"""
    # 检查用户名是否已存在
    existing = session.exec(select(User).where(User.username == user_data.username)).first()
    if existing:
        raise HTTPException(status_code=400, detail="用户名已存在")

    # 检查邮箱是否已存在
    existing = session.exec(select(User).where(User.email == user_data.email)).first()
    if existing:
        raise HTTPException(status_code=400, detail="邮箱已存在")

    # 创建用户
    new_user = User(
        username=user_data.username,
        email=user_data.email,
        hashed_password=AuthService.hash_password(user_data.password),
        full_name=user_data.full_name,
        role=user_data.role,
    )
    session.add(new_user)
    session.commit()
    session.refresh(new_user)

    # 记录审计日志
    AuditLogger.log_action(
        session=session,
        user_id=current_user.id,
        action="CREATE_USER",
        resource_type="user",
        resource_id=str(new_user.id),
        details={"username": new_user.username, "role": new_user.role},
        ip_address=request.client.host if request.client else None,
    )

    return {"message": "用户创建成功", "user_id": new_user.id}


@router.get("/users", dependencies=[Depends(require_permission("user.manage"))])
def list_users(
    skip: int = 0,
    limit: int = 100,
    session: Session = Depends(get_session),
):
    """列出所有用户"""
    users = session.exec(select(User).offset(skip).limit(limit)).all()
    return [
        {
            "id": user.id,
            "username": user.username,
            "email": user.email,
            "full_name": user.full_name,
            "role": user.role,
            "is_active": user.is_active,
            "created_at": user.created_at,
            "last_login": user.last_login,
        }
        for user in users
    ]


@router.patch("/users/{user_id}", dependencies=[Depends(require_permission("user.manage"))])
def update_user(
    user_id: int,
    user_data: UserUpdate,
    request: Request,
    current_user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
):
    """更新用户信息"""
    user = session.get(User, user_id)
    if not user:
        raise HTTPException(status_code=404, detail="用户不存在")

    # 更新字段
    if user_data.email is not None:
        user.email = user_data.email
    if user_data.full_name is not None:
        user.full_name = user_data.full_name
    if user_data.role is not None:
        user.role = user_data.role
    if user_data.is_active is not None:
        user.is_active = user_data.is_active

    session.add(user)
    session.commit()

    # 记录审计日志
    AuditLogger.log_action(
        session=session,
        user_id=current_user.id,
        action="UPDATE_USER",
        resource_type="user",
        resource_id=str(user_id),
        details=user_data.dict(exclude_unset=True),
        ip_address=request.client.host if request.client else None,
    )

    return {"message": "用户更新成功"}


# ============ 报告审核接口 ============

@router.post("/reports/review", dependencies=[Depends(require_permission("report.review"))])
def create_report_review(
    review_data: ReportReviewCreate,
    request: Request,
    current_user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
):
    """创建报告审核记录"""
    import json
    from pathlib import Path

    # 读取报告内容计算哈希
    report_path = Path(review_data.report_path)
    if not report_path.exists():
        raise HTTPException(status_code=404, detail="报告文件不存在")

    content = report_path.read_text(encoding="utf-8")
    content_hash = ReportSignature.calculate_hash(content)
    signature = ReportSignature.sign_report(content, current_user.id)

    # 创建审核记录
    from datetime import datetime
    review = ReportReview(
        report_path=review_data.report_path,
        company_id=review_data.company_id,
        report_year=review_data.report_year,
        report_type=review_data.report_type,
        reviewer_id=current_user.id,
        status=review_data.status,
        review_result=json.dumps(review_data.review_result, ensure_ascii=False) if review_data.review_result else None,
        reviewed_at=datetime.utcnow(),
        generated_by="system",  # TODO: 从报告元数据获取
        generated_at=datetime.utcnow(),
        content_hash=content_hash,
        signature=signature,
    )
    session.add(review)
    session.commit()
    session.refresh(review)

    # 记录审计日志
    AuditLogger.log_action(
        session=session,
        user_id=current_user.id,
        action="REVIEW_REPORT",
        resource_type="report",
        resource_id=review_data.report_path,
        details={"status": review_data.status, "review_id": review.id},
        ip_address=request.client.host if request.client else None,
    )

    return {"message": "审核记录创建成功", "review_id": review.id}


@router.get("/reports/reviews")
def list_report_reviews(
    company_id: Optional[str] = None,
    status: Optional[str] = None,
    skip: int = 0,
    limit: int = 100,
    current_user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
):
    """列出报告审核记录"""
    query = select(ReportReview)

    if company_id:
        query = query.where(ReportReview.company_id == company_id)
    if status:
        query = query.where(ReportReview.status == status)

    # 非超级管理员只能看自己的审核记录
    if current_user.role != UserRole.SUPER_ADMIN:
        query = query.where(ReportReview.reviewer_id == current_user.id)

    reviews = session.exec(query.offset(skip).limit(limit)).all()

    return [
        {
            "id": review.id,
            "report_path": review.report_path,
            "company_id": review.company_id,
            "report_year": review.report_year,
            "report_type": review.report_type,
            "status": review.status,
            "reviewer": review.reviewer.full_name if review.reviewer else None,
            "reviewed_at": review.reviewed_at,
            "generated_at": review.generated_at,
        }
        for review in reviews
    ]


# ============ 审计日志接口 ============

@router.get("/audit-logs", dependencies=[Depends(require_permission("audit.view"))])
def list_audit_logs(
    action: Optional[str] = None,
    user_id: Optional[int] = None,
    skip: int = 0,
    limit: int = 100,
    session: Session = Depends(get_session),
):
    """列出审计日志"""
    query = select(AuditLog)

    if action:
        query = query.where(AuditLog.action == action)
    if user_id:
        query = query.where(AuditLog.user_id == user_id)

    logs = session.exec(query.order_by(AuditLog.created_at.desc()).offset(skip).limit(limit)).all()

    return [
        {
            "id": log.id,
            "user": log.user.username if log.user else None,
            "action": log.action,
            "resource_type": log.resource_type,
            "resource_id": log.resource_id,
            "details": log.details,
            "ip_address": log.ip_address,
            "created_at": log.created_at,
        }
        for log in logs
    ]
