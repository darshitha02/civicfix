import base64
import logging
import smtplib
import ssl
from email.message import EmailMessage
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from sqlalchemy.orm import Session

from .config import settings
from .database import SessionLocal
from .models import Complaint, User

logger = logging.getLogger(__name__)


def _send_email(recipient: str, subject: str, text: str) -> None:
    if not settings.smtp_host or not settings.smtp_from:
        logger.info("Email notification skipped: SMTP_HOST/SMTP_FROM are not configured")
        return
    message = EmailMessage()
    message["From"] = settings.smtp_from
    message["To"] = recipient
    message["Subject"] = subject
    message.set_content(text)
    transport = (
        smtplib.SMTP_SSL(
            settings.smtp_host,
            settings.smtp_port,
            timeout=15,
            context=ssl.create_default_context(),
        )
        if settings.smtp_use_ssl
        else smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=15)
    )
    with transport as client:
        if not settings.smtp_use_ssl:
            client.starttls(context=ssl.create_default_context())
        if settings.smtp_username:
            client.login(settings.smtp_username, settings.smtp_password or "")
        client.send_message(message)


def _send_sms(recipient: str, text: str) -> None:
    config = (
        settings.twilio_account_sid,
        settings.twilio_auth_token,
        settings.twilio_from_number,
    )
    if not all(config):
        logger.info("SMS notification skipped: Twilio settings are not configured")
        return
    sid, token, sender = config
    url = f"https://api.twilio.com/2010-04-01/Accounts/{sid}/Messages.json"
    payload = urlencode({"From": sender, "To": recipient, "Body": text}).encode()
    credentials = base64.b64encode(f"{sid}:{token}".encode()).decode()
    request = Request(
        url,
        data=payload,
        headers={"Authorization": f"Basic {credentials}"},
        method="POST",
    )
    with urlopen(request, timeout=15) as response:
        if response.status >= 300:
            raise RuntimeError(f"Twilio returned HTTP {response.status}")


def notify_complaint(complaint_id: int, message: str) -> None:
    db: Session = SessionLocal()
    try:
        complaint = db.get(Complaint, complaint_id)
        if not complaint:
            logger.error("Cannot notify about missing complaint %s", complaint_id)
            return
        recipient_ids = {complaint.citizen_id}
        if complaint.assigned_staff_id:
            recipient_ids.add(complaint.assigned_staff_id)
        recipients = db.query(User).filter(User.id.in_(recipient_ids)).all()
        subject = f"CivicFix update: {complaint.complaint_number}"
        text = f"{message}\n\nReport: {complaint.title} ({complaint.complaint_number})"
        for user in recipients:
            if user.email:
                try:
                    _send_email(user.email, subject, text)
                except Exception:
                    logger.exception("Email delivery failed for user %s", user.id)
            if user.phone:
                try:
                    _send_sms(user.phone, text)
                except Exception:
                    logger.exception("SMS delivery failed for user %s", user.id)
    finally:
        db.close()
