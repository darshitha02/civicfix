import asyncio

from .conftest import register_citizen
from .test_api import auth, report_payload
from app.notifications import notify_complaint
from app.realtime import ComplaintSocketManager


def test_notification_dispatch_uses_email_and_phone(client, monkeypatch):
    registered = register_citizen(client)
    complaint = client.post(
        "/complaints",
        json=report_payload(),
        headers=auth(registered["access_token"]),
    ).json()
    email_calls = []
    sms_calls = []
    monkeypatch.setattr(
        "app.notifications._send_email",
        lambda recipient, subject, text: email_calls.append((recipient, subject, text)),
    )
    monkeypatch.setattr(
        "app.notifications._send_sms",
        lambda recipient, text: sms_calls.append((recipient, text)),
    )

    notify_complaint(complaint["id"], "Status updated")

    assert email_calls[0][0] == "citizen@example.com"
    assert sms_calls[0][0] == "+15551234567"
    assert complaint["complaint_number"] in email_calls[0][1]


def test_realtime_events_are_sent_only_to_report_participants():
    class Socket:
        def __init__(self):
            self.events = []

        async def send_json(self, event):
            self.events.append(event)

    manager = ComplaintSocketManager()
    citizen = Socket()
    assigned_staff = Socket()
    another_citizen = Socket()
    admin = Socket()
    manager.connections = {
        citizen: (1, "CITIZEN"),
        assigned_staff: (2, "STAFF"),
        another_citizen: (3, "CITIZEN"),
        admin: (4, "ADMIN"),
    }

    asyncio.run(manager.publish(101, citizen_id=1, assigned_staff_id=2))

    assert len(citizen.events) == 1
    assert len(assigned_staff.events) == 1
    assert another_citizen.events == []
    assert len(admin.events) == 1
