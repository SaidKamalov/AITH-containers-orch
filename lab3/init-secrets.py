"""Create fresh local credentials once. Never write them to the repository."""
import os
from pathlib import Path
import secrets
from string import Template
import subprocess

kubectl = ["kubectl", "--context", "lab3", "-n", "default"]
existing = subprocess.check_output(kubectl + [
    "get", "secret", "postgres-secret", "nextcloud-secret",
    "--ignore-not-found", "-o", "name",
], text=True).splitlines()
if len(existing) == 1:
    raise SystemExit("Incomplete Secret pair. Check existing credentials before continuing.")
if not existing:
    os.environ["POSTGRES_USER"] = "nc_" + secrets.token_hex(5)
    for key in ("POSTGRES_PASSWORD", "NEXTCLOUD_ADMIN_PASSWORD"):
        os.environ[key] = secrets.token_hex(24)
    template = Template(Path(__file__).with_name("secrets.yaml.in").read_text())
    subprocess.run(kubectl + ["create", "-f", "-"], check=True,
                   text=True, input=template.substitute(os.environ))
