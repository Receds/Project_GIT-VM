"""Central configuration for the VM portal.

Everything an operator needs to tune lives here or in environment variables.
"""
import os
from pathlib import Path

# --- Paths ---------------------------------------------------------------
BASE_DIR = Path(__file__).resolve().parent.parent          # repo root
APP_DIR = Path(__file__).resolve().parent                  # app/
DB_PATH = BASE_DIR / "portal.db"
RUNS_DIR = BASE_DIR / "runs"                                # per-request TF state
# The Terraform module the portal drives (the bastion module you already have).
TERRAFORM_MODULE_DIR = Path(
    os.environ.get("TERRAFORM_MODULE_DIR", BASE_DIR / "terraform")
)

# --- Session -------------------------------------------------------------
# Change this in production. Any random string works.
SESSION_SECRET = os.environ.get("PORTAL_SECRET", "change-me-please-in-prod")

# --- OpenStack / Infomaniak defaults ------------------------------------
# These get written into each request's terraform.tfvars.
# IMAGE_ID: from Horizon > Compute > Images (use the ID).
IMAGE_ID = os.environ.get("PORTAL_IMAGE_ID", "e0b8b5f6-a199-4fe5-8240-9abde60fd4d9")
EXTERNAL_NETWORK_NAME = os.environ.get("PORTAL_EXTERNAL_NETWORK", "ext-floating1")
# The IP allowed to SSH the bastion of every provisioned environment.
# Set this to your own IP as a /32 (curl ifconfig.me).
ADMIN_CIDR = os.environ.get("PORTAL_ADMIN_CIDR", "192.168.30.121")

# Safety cap on how many VMs a single request can ask for.
MAX_WORKERS = int(os.environ.get("PORTAL_MAX_WORKERS", "5"))

# Allow self-service signup through the portal if enabled.
ALLOW_SIGNUP = os.environ.get("PORTAL_ALLOW_SIGNUP", "0") == "1"

# If Terraform isn't installed / wired yet, set PORTAL_SIMULATE=1 to fake
# provisioning so the UI still works for a demo. Default: real provisioning.
SIMULATE_PROVISION = os.environ.get("PORTAL_SIMULATE", "0") == "1"

# --- VM presets (weakest -> most powerful) -------------------------------
# flavor names follow Infomaniak's aN-ramM-diskD-perfP pattern.
# VERIFY exact names with: openstack flavor list  (they can differ per region)
PRESETS = [
    {
        "id": "small",
        "label": "Small",
        "flavor": "a1-ram2-disk20-perf1",
        "vcpu": 1, "ram_gb": 2, "disk_gb": 20,
        "blurb": "Light experiments, a single service, learning the ropes.",
    },
    {
        "id": "medium",
        "label": "Medium",
        "flavor": "a2-ram4-disk20-perf1",
        "vcpu": 2, "ram_gb": 4, "disk_gb": 20,
        "blurb": "A typical web app or small database workload.",
    },
    {
        "id": "large",
        "label": "Large",
        "flavor": "a4-ram8-disk50-perf1",
        "vcpu": 4, "ram_gb": 8, "disk_gb": 50,
        "blurb": "Heavier builds, containers, multi-service projects.",
    },
    {
        "id": "xl",
        "label": "Extra Large",
        "flavor": "a8-ram16-disk50-perf1",
        "vcpu": 8, "ram_gb": 16, "disk_gb": 50,
        "blurb": "Data crunching, compilation, the most demanding work.",
    },
]

PRESET_BY_ID = {p["id"]: p for p in PRESETS}

# --- Roles ---------------------------------------------------------------
ROLES = ("student", "teacher", "admin")
APPROVER_ROLES = ("teacher", "admin")   # who can approve/deny
