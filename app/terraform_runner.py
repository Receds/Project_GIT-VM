"""Drives Terraform for each request.
 
On approval, we copy the Terraform module into runs/<id>/, write a
terraform.tfvars from the request, and run init + apply. The floating IP is
read back from the outputs. Destroy runs the inverse.
 
The process running this app must have the OpenStack OS_* env vars set
(i.e. you `source PCP-xxxx-openrc.sh` before launching uvicorn), because
Terraform reads credentials from the environment.
"""
import json
import shutil
import subprocess
import threading
from pathlib import Path
 
from . import config, db
 
 
def _run_dir(req_id: int) -> Path:
    return config.RUNS_DIR / f"req-{req_id}"
 
 
def _subnet_cidr(req_id: int) -> str:
    # Distinct private range per request. Overlap across separate neutron
    # networks is harmless (they don't route to each other), but we vary it
    # anyway to keep things readable.
    octet = (req_id % 250) + 1
    return f"10.{octet}.0.0/24"
 
 
def _write_tfvars(run_dir: Path, req) -> None:
    preset = config.PRESET_BY_ID[req["preset_id"]]
    # naive but safe quoting for the few string fields we control
    def q(s: str) -> str:
        return '"' + str(s).replace('\\', '\\\\').replace('"', '\\"') + '"'
 
    lines = [
        f'group_name            = {q("req-" + str(req["id"]))}',
        f'request_id            = {q(str(req["id"]))}',
        f'end_date              = {q(req["end_date"])}',
        f'ssh_public_key        = {q(req["ssh_key"].strip())}',
        f'image_id              = {q(config.IMAGE_ID)}',
        f'flavor_name           = {q(preset["flavor"])}',
        f'worker_count          = {req["worker_count"]}',
        f'external_network_name = {q(config.EXTERNAL_NETWORK_NAME)}',
        f'subnet_cidr           = {q(_subnet_cidr(req["id"]))}',
        f'admin_cidr            = {q(config.ADMIN_CIDR)}',
    ]
    (run_dir / "terraform.tfvars").write_text("\n".join(lines) + "\n")
 
 
def _terraform(run_dir: Path, *args) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["terraform", *args],
        cwd=run_dir,
        capture_output=True,
        text=True,
        timeout=900,
    )
 
 
def _terraform_available() -> bool:
    return shutil.which("terraform") is not None
 
 
def _find_clouds_yaml():
    """Locate clouds.yaml in the usual places."""
    import os
    from pathlib import Path
    candidates = []
    env = os.environ.get("OS_CLIENT_CONFIG_FILE")
    if env:
        candidates.append(Path(env))
    candidates.append(config.BASE_DIR / "clouds.yaml")
    candidates.append(Path.home() / ".config" / "openstack" / "clouds.yaml")
    for c in candidates:
        try:
            if c.is_file():
                return c
        except Exception:
            continue
    return None
 
 
# --- Public API ----------------------------------------------------------
 
def provision_async(req_id: int) -> None:
    """Kick off provisioning in a background thread."""
    threading.Thread(target=_provision, args=(req_id,), daemon=True).start()
 
 
def destroy_async(req_id: int) -> None:
    threading.Thread(target=_destroy, args=(req_id,), daemon=True).start()
 
 
def _provision(req_id: int) -> None:
    req = db.get_request(req_id)
    if req is None:
        return
    db.update_request(req_id, status="provisioning")
 
    # Demo fallback: no terraform / simulate flag -> fake a result.
    if config.SIMULATE_PROVISION or not _terraform_available():
        import random
        fake_ip = f"203.0.113.{random.randint(2, 254)}"
        db.update_request(
            req_id, status="running", bastion_ip=fake_ip,
            worker_ips=json.dumps([f"10.0.0.{i+10}" for i in range(req["worker_count"])]),
            tf_log="[SIMULATED] Terraform not run. Set PORTAL_SIMULATE=0 and install "
                   "terraform to provision for real.",
        )
        return
 
    run_dir = _run_dir(req_id)
    run_dir.mkdir(parents=True, exist_ok=True)
    # copy the module's .tf files in
    tf_files = list(config.TERRAFORM_MODULE_DIR.glob("*.tf"))
    if not tf_files:
        db.update_request(
            req_id, status="error",
            tf_log=(
                f"No Terraform files found in {config.TERRAFORM_MODULE_DIR}.\n"
                "Put the 'terraform/' folder (main.tf, variables.tf, versions.tf, "
                "outputs.tf) in your project root next to app/, or set the "
                "TERRAFORM_MODULE_DIR env var to wherever it lives."
            ),
        )
        return
    for tf in tf_files:
        shutil.copy(tf, run_dir / tf.name)
    _write_tfvars(run_dir, req)
 
    # Copy clouds.yaml into the run dir so `provider { cloud = "infomaniak" }`
    # always finds it (the provider's ~/.config search can be flaky on Windows).
    clouds = _find_clouds_yaml()
    if clouds:
        shutil.copy(clouds, run_dir / "clouds.yaml")
    else:
        db.update_request(
            req_id, status="error",
            tf_log=(
                "No clouds.yaml found. Create it (with your application "
                "credential) at one of:\n"
                "  - <project>/clouds.yaml\n"
                "  - C:\\Users\\<you>\\.config\\openstack\\clouds.yaml\n"
                "or set OS_CLIENT_CONFIG_FILE to its path."
            ),
        )
        return
 
    log = []
    try:
        init = _terraform(run_dir, "init", "-no-color", "-input=false")
        log.append(init.stdout + init.stderr)
        if init.returncode != 0:
            db.update_request(req_id, status="error", tf_log=_tail(log))
            return
 
        apply = _terraform(run_dir, "apply", "-no-color", "-input=false",
                           "-auto-approve")
        log.append(apply.stdout + apply.stderr)
        if apply.returncode != 0:
            db.update_request(req_id, status="error", tf_log=_tail(log))
            return
 
        out = _terraform(run_dir, "output", "-no-color", "-json")
        bastion_ip, worker_ips = "", []
        try:
            data = json.loads(out.stdout)
            bastion_ip = data.get("bastion_ip", {}).get("value", "")
            worker_ips = data.get("worker_private_ips", {}).get("value", []) or []
        except Exception:
            pass
 
        db.update_request(
            req_id, status="running", bastion_ip=bastion_ip,
            worker_ips=json.dumps(worker_ips), tf_log=_tail(log),
        )
    except subprocess.TimeoutExpired:
        log.append("Terraform timed out.")
        db.update_request(req_id, status="error", tf_log=_tail(log))
    except Exception as exc:  # pragma: no cover
        log.append(f"Runner error: {exc}")
        db.update_request(req_id, status="error", tf_log=_tail(log))
 
 
def _destroy(req_id: int) -> None:
    req = db.get_request(req_id)
    if req is None:
        return
    db.update_request(req_id, status="expiring")
 
    if config.SIMULATE_PROVISION or not _terraform_available():
        db.update_request(req_id, status="destroyed")
        return
 
    run_dir = _run_dir(req_id)
    if not run_dir.exists():
        db.update_request(req_id, status="destroyed")
        return
    try:
        res = _terraform(run_dir, "destroy", "-no-color", "-input=false",
                        "-auto-approve")
        if res.returncode == 0:
            db.update_request(req_id, status="destroyed")
        else:
            db.update_request(req_id, status="error",
                             tf_log=_tail([res.stdout + res.stderr]))
    except Exception as exc:  # pragma: no cover
        db.update_request(req_id, status="error", tf_log=str(exc))
 
 
def _tail(chunks, limit=6000) -> str:
    text = "\n".join(chunks)
    return text[-limit:]