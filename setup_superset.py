"""
Import all Superset dashboard ZIPs from ops/superset/dashboards/.
Run after Superset is up: python setup_superset.py
"""
import os
import glob
import requests

SUPERSET_URL = os.environ.get("SUPERSET_URL", "http://localhost:8088")
USERNAME = os.environ.get("SUPERSET_ADMIN_USER", "admin")
PASSWORD = os.environ.get("SUPERSET_ADMIN_PASSWORD", "admin")
DASHBOARDS_DIR = os.path.join(os.path.dirname(__file__), "ops/superset/dashboards")


def get_session() -> tuple[requests.Session, str, str]:
    """Returns (session, access_token, csrf_token)."""
    session = requests.Session()
    resp = session.post(f"{SUPERSET_URL}/api/v1/security/login", json={
        "username": USERNAME, "password": PASSWORD,
        "provider": "db", "refresh": True,
    })
    resp.raise_for_status()
    access_token = resp.json()["access_token"]

    csrf_resp = session.get(
        f"{SUPERSET_URL}/api/v1/security/csrf_token/",
        headers={"Authorization": f"Bearer {access_token}"},
    )
    csrf_resp.raise_for_status()
    csrf_token = csrf_resp.json()["result"]
    return session, access_token, csrf_token


def import_dashboard(session: requests.Session, access_token: str, csrf_token: str, zip_path: str):
    with open(zip_path, "rb") as f:
        resp = session.post(
            f"{SUPERSET_URL}/api/v1/dashboard/import/",
            headers={
                "Authorization": f"Bearer {access_token}",
                "X-CSRFToken": csrf_token,
                "Referer": SUPERSET_URL,
            },
            files={"formData": (os.path.basename(zip_path), f, "application/zip")},
            data={"overwrite": "true"},
        )
    resp.raise_for_status()
    print(f"Imported: {os.path.basename(zip_path)}")


if __name__ == "__main__":
    zips = glob.glob(os.path.join(DASHBOARDS_DIR, "*.zip"))
    if not zips:
        print(f"No ZIPs found in {DASHBOARDS_DIR}")
        raise SystemExit(1)

    session, token, csrf = get_session()
    for zip_path in sorted(zips):
        import_dashboard(session, token, csrf, zip_path)
    print(f"Done. {len(zips)} dashboard(s) imported.")
