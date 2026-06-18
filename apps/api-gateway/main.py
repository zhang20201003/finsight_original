import os
from contextlib import asynccontextmanager
from fastapi import FastAPI, Depends
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from database import create_db_and_tables
from routers import pet, chat, achievements, analysis, factchecker, legal, tracking_agent, wiki, settings, system, downloads, workflow, source, eval_e2e, auth, workspace
from services.auth_dependencies import get_current_user
from seed import seed_data

FRONT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "front"))


@asynccontextmanager
async def lifespan(app: FastAPI):
    create_db_and_tables()
    seed_data()
    yield


app = FastAPI(title="FinSight API", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "tauri://localhost", "https://tauri.localhost"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 认证路由（无需认证）
app.include_router(auth.router, prefix="/api/auth")

# 只读展示路由。报告 iframe、来源链接和 PDF 页码链接不能携带 Bearer 头，
# 因此 GET 展示入口保持公开；写操作在各 router 内单独加认证依赖。
app.include_router(wiki.router, prefix="/api")
app.include_router(source.router, prefix="/api")

# 业务路由
app.include_router(pet.router, prefix="/api", dependencies=[Depends(get_current_user)])
app.include_router(chat.router, prefix="/api", dependencies=[Depends(get_current_user)])
app.include_router(achievements.router, prefix="/api", dependencies=[Depends(get_current_user)])
app.include_router(analysis.router, prefix="/api", dependencies=[Depends(get_current_user)])
app.include_router(factchecker.router, prefix="/api", dependencies=[Depends(get_current_user)])
app.include_router(legal.router, prefix="/api", dependencies=[Depends(get_current_user)])
app.include_router(tracking_agent.router, prefix="/api", dependencies=[Depends(get_current_user)])
app.include_router(settings.router, prefix="/api", dependencies=[Depends(get_current_user)])
app.include_router(system.router, prefix="/api", dependencies=[Depends(get_current_user)])
app.include_router(downloads.router, prefix="/api", dependencies=[Depends(get_current_user)])
app.include_router(workflow.router, prefix="/api", dependencies=[Depends(get_current_user)])
app.include_router(eval_e2e.router, prefix="/api", dependencies=[Depends(get_current_user)])
app.include_router(workspace.router, prefix="/api", dependencies=[Depends(get_current_user)])
app.include_router(workspace.pdf_router, prefix="/api", dependencies=[Depends(get_current_user)])


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/", include_in_schema=False)
def chat_page():
    index_path = os.path.join(FRONT_DIR, "index.html")
    return FileResponse(index_path)
