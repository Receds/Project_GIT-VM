# VM Portal

A self-service VM provisioning portal for Infomaniak Public Cloud (OpenStack).
Students request VMs from presets; teachers and admins approve or deny; approval
runs Terraform to provision a real, isolated environment; expired VMs are
destroyed automatically.

## Roles

- **Student** — browse presets, request a VM (with mandatory start/end dates and
  their SSH key), see only their own requests. No access to the admin area.
- **Teacher** — see all requests, approve or deny them.
- **Admin** — everything a teacher can do, plus manage users and roles.

## How it maps to the hackathon brief

| MUST | Where |
|------|-------|
| Portal + catalogue + mandatory dates | `/request` — preset cards + required start/end |
| Validation workflow | `/admin` — approve / deny, teachers & admins only |
| Automated provisioning (≥1 VM) | approve → `terraform apply` (bastion + workers) |
| Automatic destruction at end date | the reaper (`app/reaper.py`) runs `terraform destroy` |
| Status dashboard (up/down) | lifecycle pipeline on every request card |
| SSH by key + network isolation | student's key injected; per-request private net + bastion |

## Setup (Windows / Git Bash or WSL recommended)

```bash
# 1. Python deps
python -m venv .venv
.venv\Scripts\activate          # Windows;  source .venv/bin/activate on WSL/mac
pip install -r requirements.txt

# 2. Point the portal at your cloud (edit app/config.py or set env vars)
#    - PORTAL_IMAGE_ID       : image ID from Horizon > Compute > Images
#    - PORTAL_EXTERNAL_NETWORK: external network (default ext-floating1)
#    - PORTAL_ADMIN_CIDR     : your IP as /32 (curl ifconfig.me) — bastion access

# 3. Make sure Terraform can authenticate (so approvals can provision):
source PCP-22JG2KY-openrc.sh     # enter your PCU password

# 4. Create the DB + demo users
python seed.py

# 5. Run
uvicorn app.main:app --reload --port 8000
```

Open http://localhost:8000 and sign in.

Seeded accounts (change the passwords): `admin/admin123`,
`teacher/teacher123`, `student/student123`.

## Demo flow

1. Sign in as **student** → Request a VM → pick a preset, set an end date a few
   minutes out, paste your SSH key → submit.
2. Sign in as **teacher** → `/admin` → **Approve & provision**. The card moves
   through `approved → provisioning → running` and shows the bastion IP + the
   `ssh -J` command to reach each worker.
3. Wait for the end date → the reaper destroys it and the card moves to
   `expired`. (Or hit **Destroy now** to show it on demand.)

## Trying it without a cloud

Set `PORTAL_SIMULATE=1` (or just don't install Terraform) and approvals will
fake provisioning with a placeholder IP, so the whole UI and workflow still
demo end-to-end. Switch it off for real provisioning.

## Structure

```
app/
  main.py             FastAPI routes
  config.py           presets, settings — edit this
  db.py               SQLite layer
  security.py         password hashing + role guards
  terraform_runner.py provision / destroy via Terraform
  reaper.py           auto-destruction loop
  templates/          Jinja2 pages
  static/style.css    the ops-console theme
terraform/            the module the portal drives (bastion + workers)
seed.py               create DB + demo users
```

## Notes

- **Verify flavor names** in `app/config.py` against `openstack flavor list` —
  they vary by region.
- The app process needs the `OS_*` env vars (source your openrc) for real
  provisioning, because Terraform reads credentials from the environment.
- Provisioning runs in a background thread; the card auto-updates on refresh.
