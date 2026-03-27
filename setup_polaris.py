#!/usr/bin/env python3
"""
Setup Polaris catalog for the eval lakehouse.
Run once after `ops/start.sh`:  python setup_polaris.py
Credentials are written back to ops/.env automatically.
"""
from __future__ import annotations
import time
import boto3
import requests
from pathlib import Path
from evallakehouse.config.settings import get_settings

SETTINGS = get_settings()
BASE_URL = SETTINGS.polaris.uri
S3 = SETTINGS.s3
CATALOG_NAME = SETTINGS.polaris.warehouse
PRINCIPAL_NAME = "eval_user"
PRINCIPAL_ROLE = "eval_role"
CATALOG_ROLE = "catalog_admin"
ENV_FILE = Path(__file__).parent / "ops" / ".env"

PRIVILEGES = [
    "CATALOG_MANAGE_CONTENT",
    "NAMESPACE_CREATE", "NAMESPACE_LIST", "NAMESPACE_FULL_METADATA",
    "TABLE_CREATE", "TABLE_LIST", "TABLE_WRITE_DATA", "TABLE_READ_DATA",
]


def _token(client_id: str, client_secret: str) -> str:
    r = requests.post(
        f"{BASE_URL}/api/catalog/v1/oauth/tokens",
        data={"grant_type": "client_credentials", "client_id": client_id,
              "client_secret": client_secret, "scope": "PRINCIPAL_ROLE:ALL"},
    )
    r.raise_for_status()
    return r.json()["access_token"]


def _headers(token: str) -> dict:
    return {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}


def _root_credentials() -> tuple[str, str]:
    from dotenv import dotenv_values
    env = dotenv_values(ENV_FILE)
    cid = env.get("POLARIS_ROOT_CLIENT_ID", "")
    csec = env.get("POLARIS_ROOT_CLIENT_SECRET", "")
    if not cid or not csec:
        raise RuntimeError("POLARIS_ROOT_CLIENT_ID / POLARIS_ROOT_CLIENT_SECRET not set in ops/.env")
    return cid, csec


def _ensure_s3_warehouse():
    profile = SETTINGS.aws.profile or None
    session = boto3.Session(profile_name=profile) if profile else boto3.Session(
        aws_access_key_id=SETTINGS.aws.access_key_id,
        aws_secret_access_key=SETTINGS.aws.secret_access_key,
        region_name=SETTINGS.aws.region,
    )
    s3 = session.client("s3")
    s3.head_bucket(Bucket=S3.bucket)
    s3.put_object(Bucket=S3.bucket, Key=f"{S3.warehouse_path}/")
    print(f"✓ S3 warehouse: {S3.warehouse_uri}")


def _update_env(client_id: str, client_secret: str):
    lines = ENV_FILE.read_text().splitlines()
    updated = []
    for line in lines:
        if line.startswith("POLARIS_CLIENT_ID="):
            updated.append(f"POLARIS_CLIENT_ID={client_id}")
        elif line.startswith("POLARIS_CLIENT_SECRET="):
            updated.append(f"POLARIS_CLIENT_SECRET={client_secret}")
        else:
            updated.append(line)
    ENV_FILE.write_text("\n".join(updated) + "\n")
    print(f"✓ Credentials written to {ENV_FILE}")


def setup():
    _ensure_s3_warehouse()
    time.sleep(2)

    root_id, root_secret = _root_credentials()
    token = _token(root_id, root_secret)
    h = _headers(token)

    # Create catalog
    r = requests.post(f"{BASE_URL}/api/management/v1/catalogs", headers=h, json={
        "catalog": {
            "type": "INTERNAL",
            "name": CATALOG_NAME,
            "properties": {"default-base-location": S3.warehouse_uri},
            "storageConfigInfo": {
                "storageType": "S3",
                "allowedLocations": [f"{S3.warehouse_uri}/*"],
                "roleArn": SETTINGS.polaris.role_arn,
            },
        }
    })
    print(f"✓ Catalog '{CATALOG_NAME}': {r.status_code}")

    # Create principal
    r = requests.post(f"{BASE_URL}/api/management/v1/principals", headers=h, json={
        "principal": {"name": PRINCIPAL_NAME},
        "credentialRotationRequired": False,
    })
    user_creds = None
    if r.status_code == 201:
        user_creds = r.json()["credentials"]
    elif r.status_code == 409:
        r2 = requests.post(f"{BASE_URL}/api/management/v1/principals/{PRINCIPAL_NAME}/rotate", headers=h)
        user_creds = r2.json()["credentials"]
    print(f"✓ Principal '{PRINCIPAL_NAME}'")

    # Roles
    requests.post(f"{BASE_URL}/api/management/v1/principal-roles", headers=h,
                  json={"principalRole": {"name": PRINCIPAL_ROLE}})
    requests.put(f"{BASE_URL}/api/management/v1/principals/{PRINCIPAL_NAME}/principal-roles",
                 headers=h, json={"principalRole": {"name": PRINCIPAL_ROLE}})
    requests.post(f"{BASE_URL}/api/management/v1/principal-roles", headers=h,
                  json={"principalRole": {"name": "service_admin"}})
    requests.put(f"{BASE_URL}/api/management/v1/principals/{PRINCIPAL_NAME}/principal-roles",
                 headers=h, json={"principalRole": {"name": "service_admin"}})
    requests.post(f"{BASE_URL}/api/management/v1/catalogs/{CATALOG_NAME}/catalog-roles",
                  headers=h, json={"catalogRole": {"name": CATALOG_ROLE}})
    requests.put(
        f"{BASE_URL}/api/management/v1/principal-roles/{PRINCIPAL_ROLE}/catalog-roles/{CATALOG_NAME}",
        headers=h, json={"catalogRole": {"name": CATALOG_ROLE}},
    )

    for priv in PRIVILEGES:
        requests.put(
            f"{BASE_URL}/api/management/v1/catalogs/{CATALOG_NAME}/catalog-roles/{CATALOG_ROLE}/grants",
            headers=h, json={"grant": {"type": "catalog", "privilege": priv}},
        )
    print("✓ Privileges granted")

    if user_creds:
        _update_env(user_creds["clientId"], user_creds["clientSecret"])

    print("\n✓ Polaris setup complete. Run: python -m evallakehouse.lakehouse.schema_init")
    print("⚠  Polaris credentials rotated — restart Trino to pick them up:")
    print("   cd ops && docker compose up -d --force-recreate trino")


if __name__ == "__main__":
    setup()
