import base64

import pytest
from starlette.websockets import WebSocketDisconnect

from .conftest import register_citizen, seed_admin


def auth(token):
    return {"Authorization": f"Bearer {token}"}


def report_payload(**overrides):
    return {
        "title": "Damaged road near park",
        "description": "A large pothole is blocking the road near the public park.",
        "category": "ROAD_DAMAGE",
        "address": "Central park road",
        "latitude": None,
        "longitude": None,
        **overrides,
    }


def test_registration_and_login_with_phone(client):
    registered = register_citizen(client)
    assert registered["user"]["phone"] == "+15551234567"
    logged_in = client.post(
        "/auth/login",
        json={"email": "CITIZEN@example.com", "password": "SecurePass123"},
    )
    assert logged_in.status_code == 200
    assert logged_in.json()["user"]["id"] == registered["user"]["id"]


def test_registration_without_optional_phone(client):
    registered = client.post(
        "/auth/register",
        json={
            "name": "No Phone",
            "email": "no-phone@example.com",
            "password": "SecurePass123",
            "phone": None,
        },
    )
    assert registered.status_code == 200
    assert registered.json()["user"]["phone"] is None


def test_report_without_coordinates_audits_and_flags_duplicates(client):
    registered = register_citizen(client)
    headers = auth(registered["access_token"])
    created = client.post("/complaints", json=report_payload(), headers=headers)
    assert created.status_code == 200
    assert created.json()["latitude"] is None
    assert created.json()["longitude"] is None

    matches = client.post(
        "/complaints/duplicates",
        json=report_payload(),
        headers=headers,
    )
    assert matches.status_code == 200
    assert matches.json()[0]["complaint_number"] == created.json()["complaint_number"]


def test_private_image_upload_and_access_control(client):
    registered = register_citizen(client)
    headers = auth(registered["access_token"])
    complaint = client.post("/complaints", json=report_payload(), headers=headers).json()
    png = base64.b64decode(
        "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jRZkAAAAASUVORK5CYII="
    )
    uploaded = client.post(
        f"/complaints/{complaint['id']}/images",
        headers=headers,
        files={"file": ("issue.png", png, "image/png")},
    )
    assert uploaded.status_code == 200
    image_url = uploaded.json()["url"]
    image = client.get(image_url, headers=headers)
    assert image.status_code == 200
    assert image.headers["content-type"] == "image/png"

    other_user = register_citizen(client, "other@example.com")
    forbidden = client.get(image_url, headers=auth(other_user["access_token"]))
    assert forbidden.status_code == 403


def test_admin_audit_endpoint_and_status_updates(client):
    citizen = register_citizen(client)
    complaint = client.post(
        "/complaints",
        json=report_payload(),
        headers=auth(citizen["access_token"]),
    ).json()
    admin = seed_admin(client)
    admin_login = client.post(
        "/auth/login",
        json={"email": admin.email, "password": "SecurePass123"},
    ).json()
    updated = client.patch(
        f"/complaints/{complaint['id']}/status",
        json={"status": "UNDER_REVIEW", "note": "Accepted for review"},
        headers=auth(admin_login["access_token"]),
    )
    assert updated.status_code == 200
    events = client.get("/admin/audit", headers=auth(admin_login["access_token"]))
    assert events.status_code == 200
    assert any(event["action"] == "complaint.status_updated" for event in events.json())


def test_authenticated_websocket_connects_and_invalid_token_is_rejected(client):
    registered = register_citizen(client)
    with client.websocket_connect(
        "/ws/complaints",
        subprotocols=["civicfix", registered["access_token"]],
    ) as socket:
        assert socket.accepted_subprotocol == "civicfix"

    with pytest.raises(WebSocketDisconnect) as error:
        with client.websocket_connect(
            "/ws/complaints",
            subprotocols=["civicfix", "invalid"],
        ):
            pass
    assert error.value.code == 4401
