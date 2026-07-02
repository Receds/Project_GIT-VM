"""VM Portal — FastAPI application.

Run (after `source`-ing your openrc so Terraform has credentials):
    uvicorn app.main:app --reload --port 8000
"""
import asyncio
import json
from datetime import datetime, timezone

from fastapi import FastAPI, Request, Form
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.middleware.sessions import SessionMiddleware

from . import config, db, security, terraform_runner
from .reaper import reaper_loop

app = FastAPI(title="VM Portal")
app.add_middleware(SessionMiddleware, secret_key=config.SESSION_SECRET)
app.mount("/static", StaticFiles(directory=config.APP_DIR / "static"), name="static")

templates = Jinja2Templates(directory=str(config.APP_DIR / "templates"))


# --- lifecycle -----------------------------------------------------------

@app.on_event("startup")
async def _startup():
    db.init_db()
    config.RUNS_DIR.mkdir(exist_ok=True)
    asyncio.create_task(reaper_loop())


# --- template helpers ----------------------------------------------------

def render(request: Request, name: str, **ctx) -> HTMLResponse:
    user = security.current_user(request)
    base = {
        "request": request,
        "user": user,
        "presets": config.PRESETS,
        "roles": config.ROLES,
        "simulate": config.SIMULATE_PROVISION,
        "allow_signup": config.ALLOW_SIGNUP,
    }
    base.update(ctx)
    return templates.TemplateResponse(name, base)


def redirect(url: str) -> RedirectResponse:
    return RedirectResponse(url, status_code=303)


# --- auth ----------------------------------------------------------------

@app.get("/login", response_class=HTMLResponse)
async def login_form(request: Request):
    if security.current_user(request):
        return redirect("/")
    return render(request, "login.html", error=None)


@app.post("/login")
async def login_submit(request: Request,
                       username: str = Form(...), password: str = Form(...)):
    row = db.get_user_by_username(username.strip())
    if row is None or not security.verify_password(password, row["password_hash"]):
        return render(request, "login.html",
                      error="Wrong username or password.")
    security.login_user(request, row["id"])
    return redirect("/")


@app.get("/logout")
async def logout(request: Request):
    security.logout_user(request)
    return redirect("/login")


@app.get("/signup", response_class=HTMLResponse)
async def signup_form(request: Request):
    if not config.ALLOW_SIGNUP:
        return redirect("/login")
    if security.current_user(request):
        return redirect("/")
    return render(request, "signup.html", error=None, form={})


@app.post("/signup")
async def signup_submit(
    request: Request,
    username: str = Form(...),
    full_name: str = Form(""),
    password: str = Form(...),
    confirm: str = Form(...),
):
    if not config.ALLOW_SIGNUP:
        return redirect("/login")

    username = username.strip()
    full_name = full_name.strip()

    def err(msg):
        return render(request, "signup.html", error=msg,
                      form={"username": username, "full_name": full_name})

    if len(username) < 3 or not all(c.isalnum() or c in "._-" for c in username):
        return err("Username must be at least 3 characters (letters, numbers, . _ - only).")
    if len(password) < 8:
        return err("Password must be at least 8 characters.")
    if password != confirm:
        return err("The two passwords don't match.")
    if db.get_user_by_username(username):
        return err("That username is already taken.")

    # Role is forced to 'student' — never taken from user input.
    uid = db.create_user(username, full_name,
                         security.hash_password(password), "student")
    security.login_user(request, uid)
    return redirect("/")


# --- dashboard -----------------------------------------------------------

@app.get("/", response_class=HTMLResponse)
async def home(request: Request):
    user = security.current_user(request)
    if user is None:
        return redirect("/login")
    if user["role"] in config.APPROVER_ROLES:
        return redirect("/admin")
    reqs = db.list_requests_for_user(user["id"])
    return render(request, "dashboard.html", requests=_decorate(reqs))


# --- student: create a request ------------------------------------------

@app.get("/request", response_class=HTMLResponse)
async def new_request_form(request: Request):
    user = security.require_login(request)
    return render(request, "new_request.html",
                  max_workers=config.MAX_WORKERS, error=None)


@app.post("/request")
async def new_request_submit(
    request: Request,
    preset: str = Form(...),
    worker_count: int = Form(1),
    start_date: str = Form(...),
    end_date: str = Form(...),
    ssh_key: str = Form(...),
    purpose: str = Form(""),
):
    user = security.require_login(request)

    def err(msg):
        return render(request, "new_request.html",
                      max_workers=config.MAX_WORKERS, error=msg)

    if preset not in config.PRESET_BY_ID:
        return err("Pick a valid preset.")
    if not ssh_key.strip().startswith(("ssh-", "ecdsa-")):
        return err("That doesn't look like a public SSH key.")
    worker_count = max(1, min(worker_count, config.MAX_WORKERS))
    try:
        sd = datetime.fromisoformat(start_date)
        ed = datetime.fromisoformat(end_date)
    except ValueError:
        return err("Please give valid start and end dates.")
    if ed <= sd:
        return err("The end date must be after the start date.")

    db.create_request(
        user_id=user["id"], preset_id=preset, worker_count=worker_count,
        ssh_key=ssh_key, purpose=purpose.strip(),
        # store the exact wall-clock time the user picked (server local time),
        # so the reaper and the displayed time match what was selected
        start_date=sd.isoformat(),
        end_date=ed.isoformat(),
    )
    return redirect("/")


# --- teacher/admin: review queue ----------------------------------------

@app.get("/admin", response_class=HTMLResponse)
async def admin_queue(request: Request):
    user = security.require_roles(request, *config.APPROVER_ROLES)
    reqs = db.list_all_requests()
    return render(request, "admin.html", requests=_decorate(reqs))


@app.post("/admin/approve/{req_id}")
async def approve(request: Request, req_id: int):
    user = security.require_roles(request, *config.APPROVER_ROLES)
    req = db.get_request(req_id)
    if req and req["status"] == "pending":
        db.update_request(req_id, status="approved", decided_by=user["id"])
        terraform_runner.provision_async(req_id)   # runs terraform apply
    return redirect("/admin")


@app.post("/admin/deny/{req_id}")
async def deny(request: Request, req_id: int, reason: str = Form("")):
    user = security.require_roles(request, *config.APPROVER_ROLES)
    req = db.get_request(req_id)
    if req and req["status"] == "pending":
        db.update_request(req_id, status="denied", decided_by=user["id"],
                          deny_reason=reason.strip())
    return redirect("/admin")


@app.post("/admin/destroy/{req_id}")
async def destroy_now(request: Request, req_id: int):
    """Manual early teardown."""
    security.require_roles(request, *config.APPROVER_ROLES)
    req = db.get_request(req_id)
    if req and req["status"] in ("running", "error"):
        terraform_runner.destroy_async(req_id)
    return redirect("/admin")


@app.get("/admin/request/{req_id}", response_class=HTMLResponse)
async def request_detail(request: Request, req_id: int):
    security.require_roles(request, *config.APPROVER_ROLES)
    req = db.get_request(req_id)
    if req is None:
        return redirect("/admin")
    return render(request, "detail.html", req=_decorate([req])[0])


# --- admin: user management ---------------------------------------------

@app.get("/users", response_class=HTMLResponse)
async def users_page(request: Request):
    security.require_roles(request, "admin")
    return render(request, "users.html", users=db.list_users(), error=None)


@app.post("/users")
async def create_user_submit(
    request: Request,
    username: str = Form(...), full_name: str = Form(""),
    password: str = Form(...), role: str = Form("student"),
):
    security.require_roles(request, "admin")
    if role not in config.ROLES:
        role = "student"
    if db.get_user_by_username(username.strip()):
        return render(request, "users.html", users=db.list_users(),
                      error="That username is taken.")
    db.create_user(username.strip(), full_name.strip(),
                   security.hash_password(password), role)
    return redirect("/users")


@app.post("/users/{user_id}/role")
async def change_role(request: Request, user_id: int, role: str = Form(...)):
    security.require_roles(request, "admin")
    if role in config.ROLES:
        db.set_user_role(user_id, role)
    return redirect("/users")


# --- helpers -------------------------------------------------------------

# Which lifecycle stage each status maps to, for the pipeline UI.
_STAGE = {
    "pending": 0, "approved": 1, "provisioning": 2,
    "running": 3, "expiring": 3, "destroyed": 4,
}


def _decorate(rows) -> list:
    out = []
    for r in rows:
        d = dict(r)
        preset = config.PRESET_BY_ID.get(r["preset_id"], {})
        d["preset"] = preset
        d["stage"] = _STAGE.get(r["status"], -1)
        try:
            d["worker_ips_list"] = json.loads(r["worker_ips"]) if r["worker_ips"] else []
        except Exception:
            d["worker_ips_list"] = []
        out.append(d)
    return out
