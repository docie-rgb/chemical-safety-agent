"""Web interface (FastAPI + Jinja2 + htmx). Fictional users only; signed-cookie session; CSRF on
every POST. Long agent steps run in a background thread; the page polls the run state."""
from __future__ import annotations

import hmac
import json
import os
import secrets
import threading
from pathlib import Path
from typing import Optional

from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from itsdangerous import BadSignature, URLSafeTimedSerializer
from sqlalchemy import select

from app.agent.factory import make_deps_factory
from app.agent.runner import Runner, RunError
from app.config import ROOT, get_settings
from app.db.models import GeneratedDocument, ReviewRun, RunEvent, User
from app.db.repository import WorkspaceRepository
from app.db.seed import seed
from app.db.session import init_db, make_engine, make_sessionmaker
from app.docgen.generate import verify_document
from app.llm.base import MODE_LABELS
from app.llm.budget import BudgetGuard
from app.llm.quota import QuotaConfig, QuotaGuard

settings = get_settings()
DATA = Path(os.environ.get("CSA_DATA_DIR", str(ROOT / "data")))
UPLOADS, OUTPUTS = DATA / "uploads", DATA / "outputs"
UPLOADS.mkdir(parents=True, exist_ok=True)
OUTPUTS.mkdir(parents=True, exist_ok=True)
engine = make_engine(settings.db_url)
init_db(engine)
SM = make_sessionmaker(engine)
with SM() as _s, _s.begin():
    seed(_s)
BUDGET = BudgetGuard(engine, SM, settings.limits)          # legacy paid ledger — paid use not authorised
QUOTA = QuotaGuard(engine, SM, QuotaConfig.load())
RUNNER = Runner(SM, settings.limits, UPLOADS, make_deps_factory(SM, settings, UPLOADS, OUTPUTS, quota=QUOTA))
SECRET = os.environ.get("CSA_SESSION_SECRET") or secrets.token_hex(32)   # ephemeral if unset (dev)
SIGNER = URLSafeTimedSerializer(SECRET, salt="csa-session")
TEMPLATES = Jinja2Templates(directory=str(ROOT / "app" / "templates"))
ALLOWED_MODES = {"mock", "demo", "local", "cloud", "hybrid"}
# Public deployments set CSA_PUBLIC=1: no Ollama (owner's PC is never exposed); Cloud (fictional samples) + Demo.
PUBLIC = os.environ.get("CSA_PUBLIC") == "1"
SAMPLES = {x["id"]: x for x in json.loads((ROOT / "config" / "public_samples.json").read_text(encoding="utf-8"))["samples"]}


def cloud_ready() -> bool:
    return os.environ.get("CSA_ALLOW_CLOUD") == "1" and bool(settings.gemini_api_key)

app = FastAPI(title="Chemical Safety Agent", docs_url=None, redoc_url=None)
from fastapi.staticfiles import StaticFiles  # noqa: E402
app.mount("/static", StaticFiles(directory=str(ROOT / "app" / "static")), name="static")


@app.middleware("http")
async def security_headers(request: Request, call_next):
    resp = await call_next(request)
    resp.headers["X-Content-Type-Options"] = "nosniff"
    resp.headers["X-Frame-Options"] = "DENY"
    resp.headers["Referrer-Policy"] = "no-referrer"
    resp.headers["Content-Security-Policy"] = ("default-src 'self'; script-src 'self'; "
                                               "style-src 'self' 'unsafe-inline'; img-src 'self' data:")
    return resp


class Sess:
    def __init__(self, user_id: str, workspace_id: str, role: str, name: str, csrf: str):
        self.user_id, self.workspace_id, self.role, self.name, self.csrf = user_id, workspace_id, role, name, csrf


def current(request: Request) -> Sess:
    tok = request.cookies.get("csa")
    if not tok:
        raise HTTPException(303, headers={"Location": "/login"})
    try:
        d = SIGNER.loads(tok, max_age=8 * 3600)
    except BadSignature:
        raise HTTPException(303, headers={"Location": "/login"})
    with SM() as s:
        u = s.get(User, d["u"])
        if u is None:
            raise HTTPException(303, headers={"Location": "/login"})
        return Sess(u.id, u.workspace_id, u.role, u.display_name, d["c"])


def check_csrf(sess: Sess, token: str) -> None:
    if not hmac.compare_digest(sess.csrf, token or ""):
        raise HTTPException(403, "CSRF")


def _bg(fn, *a):
    def run():
        try:
            fn(*a)
        except RunError:
            pass
    threading.Thread(target=run, daemon=True).start()


@app.on_event("startup")
def _resume() -> None:
    _bg(RUNNER.resume_stale)


@app.get("/login", response_class=HTMLResponse)
def login_page(request: Request):
    with SM() as s:
        users = list(s.scalars(select(User)))
    return TEMPLATES.TemplateResponse(request, "login.html", {"users": users})


@app.post("/login")
def login(user_id: str = Form(...)):
    with SM() as s:
        if s.get(User, user_id) is None:
            raise HTTPException(400)
    resp = RedirectResponse("/", 303)
    resp.set_cookie("csa", SIGNER.dumps({"u": user_id, "c": secrets.token_urlsafe(24)}), httponly=True, samesite="strict")
    return resp


@app.get("/", response_class=HTMLResponse)
def index(request: Request, sess: Sess = Depends(current)):
    with SM() as s:
        runs = list(s.scalars(select(ReviewRun).where(ReviewRun.workspace_id == sess.workspace_id)
                              .order_by(ReviewRun.created_at.desc()).limit(30)))
        locs = WorkspaceRepository(s, sess.workspace_id).locations()
    live_ok = cloud_ready()
    q = QUOTA.usage("gemini", settings.gemini_model)
    return TEMPLATES.TemplateResponse(request, "index.html", {"sess": sess, "runs": runs, "locs": locs, "labels": MODE_LABELS,
                                                             "live_ok": live_ok, "default_mode": settings.llm_mode,
                                                             "quota": q, "public": PUBLIC, "samples": list(SAMPLES.values())})


@app.post("/runs")
async def create_run(request: Request, sess: Sess = Depends(current), csrf: str = Form(...),
                     file: Optional[UploadFile] = File(None), sample: str = Form(""),
                     mode: str = Form("mock"), per_container: str = Form(""), unit: str = Form(""),
                     count: str = Form(""), location_id: str = Form(""), data_class: str = Form("unspecified"),
                     allow_external: str = Form("")):
    check_csrf(sess, csrf)
    if mode not in ALLOWED_MODES:
        raise HTTPException(400, "mode")
    if PUBLIC and mode in ("local", "hybrid"):
        return HTMLResponse("<p class=err>공개 배포에서는 Local/Hybrid 모드를 제공하지 않습니다(소유자 PC의 Ollama를 노출하지 않음).</p>", 400)
    if mode == "cloud" and not cloud_ready():
        return HTMLResponse("<p class=err>Cloud 모드 비활성 — Gemini 무료 등급 한도를 확인하고 허용하기 전에는 외부 API를 호출하지 않습니다.</p><p><a href='/'>돌아가기</a></p>", 400)
    if data_class not in ("fictional", "public", "authorized", "confidential", "unspecified"):
        raise HTTPException(400, "data_class")
    uploaded = file is not None and bool(file.filename)
    if sample:
        smp = SAMPLES.get(sample)
        if smp is None:
            raise HTTPException(400, "sample")
        if uploaded:
            return HTMLResponse("<p class=err>예제 문서와 업로드 파일을 함께 보낼 수 없습니다.</p><p><a href='/'>돌아가기</a></p>", 400)
        data = (ROOT / smp["path"]).read_bytes()
        data_class, allow_external = "fictional", "yes"     # bundled fictional samples only
    elif PUBLIC:
        # public deployment: arbitrary uploads are disabled (bundled fictional samples only)
        return HTMLResponse("<p class=err>공개 데모에서는 파일 업로드를 받지 않습니다. 제공된 가상 예제 문서를 선택하세요.</p><p><a href='/'>돌아가기</a></p>", 400)
    elif not uploaded:
        return HTMLResponse("<p class=err>MSDS PDF 파일 또는 예제 문서를 선택하세요.</p><p><a href='/'>돌아가기</a></p>", 400)
    else:
        data = await file.read(settings.limits.max_pdf_bytes + 1)      # filename is ignored
    req = {"per_container": per_container or None, "unit": unit or None,
           "count": int(count) if count.isdigit() else None, "location_id": location_id or None,
           "data_class": data_class, "allow_external": allow_external == "yes"}
    try:
        ctx = RUNNER.start(workspace_id=sess.workspace_id, user_id=sess.user_id, data=data, mode=mode, request=req,
                           policy="fixed" if mode == "mock" else "gated")
    except RunError as e:
        return HTMLResponse(f"<p class=err>시작 거부: {e.code} — {e}</p><p><a href='/'>돌아가기</a></p>", 400)
    _bg(RUNNER.advance, ctx.run_id, sess.workspace_id)
    return RedirectResponse(f"/runs/{ctx.run_id}", 303)


def _run_view(run_id: str, sess: Sess) -> dict:
    try:
        ctx = RUNNER.load(run_id, sess.workspace_id)
    except RunError:
        raise HTTPException(404)
    with SM() as s:
        events = list(s.scalars(select(RunEvent).where(RunEvent.run_id == run_id).order_by(RunEvent.seq)))
        docs = list(s.scalars(select(GeneratedDocument).where(GeneratedDocument.run_id == run_id,
                                                             GeneratedDocument.workspace_id == sess.workspace_id)))
        locs = WorkspaceRepository(s, sess.workspace_id).locations()
    return {"ctx": ctx, "events": events, "docs": docs, "locs": locs, "sess": sess, "labels": MODE_LABELS}


@app.get("/runs/{run_id}", response_class=HTMLResponse)
def run_page(request: Request, run_id: str, sess: Sess = Depends(current)):
    return TEMPLATES.TemplateResponse(request, "run.html", _run_view(run_id, sess))


@app.get("/runs/{run_id}/panel", response_class=HTMLResponse)
def run_panel(request: Request, run_id: str, sess: Sess = Depends(current)):
    return TEMPLATES.TemplateResponse(request, "_panel.html", _run_view(run_id, sess))


@app.post("/runs/{run_id}/answer")
async def answer(request: Request, run_id: str, sess: Sess = Depends(current)):
    form = await request.form()
    check_csrf(sess, form.get("csrf", ""))
    answers = {k[2:]: v for k, v in form.items() if k.startswith("q:") and str(v).strip()}
    try:
        RUNNER.load(run_id, sess.workspace_id)
        _bg(RUNNER.answer, run_id, sess.workspace_id, sess.user_id, answers)
    except RunError as e:
        raise HTTPException(400, e.code)
    return RedirectResponse(f"/runs/{run_id}", 303)


@app.post("/runs/{run_id}/location")
def change_location(run_id: str, sess: Sess = Depends(current), csrf: str = Form(...), location_id: str = Form(...)):
    check_csrf(sess, csrf)
    _bg(RUNNER.change_location, run_id, sess.workspace_id, sess.user_id, location_id)
    return RedirectResponse(f"/runs/{run_id}", 303)


@app.post("/runs/{run_id}/decision")
def decision(run_id: str, sess: Sess = Depends(current), csrf: str = Form(...), package_hash: str = Form(...),
             decision: str = Form(...), comment: str = Form("")):
    check_csrf(sess, csrf)
    try:
        # hash/role checks are synchronous so the approver sees a refusal immediately
        ctx = RUNNER.load(run_id, sess.workspace_id)
        if sess.role not in ("approver", "admin"):
            raise RunError("forbidden", "승인 권한 없음")
        if package_hash != ctx.package_hash:
            raise RunError("hash_mismatch", "패키지가 바뀌었음")
    except RunError as e:
        return HTMLResponse(f"<p class=err>승인 거부: {e.code}</p><p><a href='/runs/{run_id}'>돌아가기</a></p>", 409)
    _bg(RUNNER.decide, run_id, sess.workspace_id, sess.user_id, package_hash, decision, comment)
    return RedirectResponse(f"/runs/{run_id}", 303)


@app.post("/runs/{run_id}/resume_quota")
def resume_quota(run_id: str, sess: Sess = Depends(current), csrf: str = Form(...)):
    check_csrf(sess, csrf)
    try:
        RUNNER.load(run_id, sess.workspace_id)
    except RunError:
        raise HTTPException(404)
    _bg(RUNNER.resume_quota, run_id, sess.workspace_id)
    return RedirectResponse(f"/runs/{run_id}", 303)


@app.post("/runs/{run_id}/cancel")
def cancel(run_id: str, sess: Sess = Depends(current), csrf: str = Form(...)):
    check_csrf(sess, csrf)
    RUNNER.cancel(run_id, sess.workspace_id)
    return RedirectResponse(f"/runs/{run_id}", 303)


@app.get("/documents/{doc_id}")
def download(doc_id: str, sess: Sess = Depends(current)):
    p = verify_document(SM, OUTPUTS, doc_id, sess.workspace_id)
    if p is None:
        raise HTTPException(404, "검증된 문서 없음")
    with SM() as s:
        g = s.get(GeneratedDocument, doc_id)
    return FileResponse(p, filename=g.filename)
