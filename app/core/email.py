"""Transactional email via the Brevo (Sendinblue) HTTP API.

Best-effort: when BREVO_API_KEY / BREVO_SENDER_EMAIL are not configured, sending
is a no-op returning False so local development and tests stay offline.
"""

import html
import json
import logging
import urllib.error
import urllib.request

from app.config import settings

logger = logging.getLogger(__name__)

_BREVO_ENDPOINT = "https://api.brevo.com/v3/smtp/email"


def email_enabled() -> bool:
    return bool(settings.brevo_api_key and settings.BREVO_SENDER_EMAIL)


def send_email(*, to_email: str, to_name: str, subject: str, html_content: str) -> bool:
    if not email_enabled():
        return False
    payload = {
        "sender": {
            "email": settings.BREVO_SENDER_EMAIL,
            "name": settings.BREVO_SENDER_NAME,
        },
        "to": [{"email": to_email, "name": to_name}],
        "subject": subject,
        "htmlContent": html_content,
    }
    request = urllib.request.Request(
        _BREVO_ENDPOINT,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "api-key": settings.brevo_api_key,
            "Content-Type": "application/json",
            "Accept": "application/json",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=10) as response:  # noqa: S310
            return 200 <= response.status < 300
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        logger.warning("Brevo email to %s failed: %s", to_email, exc)
        return False


def send_grade_published_email(
    *,
    to_email: str,
    student_name: str,
    exam_title: str,
    subject_name: str,
    total_score: float,
    max_score: float,
    percentage: float,
) -> bool:
    safe_name = html.escape(student_name or "Étudiant")
    safe_title = html.escape(exam_title)
    safe_subject = html.escape(subject_name)
    html_content = (
        f"<p>Bonjour {safe_name},</p>"
        f"<p>Votre note pour <strong>{safe_title}</strong> ({safe_subject}) est disponible :</p>"
        f'<p style="font-size:20px"><strong>{total_score:g} / {max_score:g}</strong> '
        f"({percentage:.1f}%)</p>"
        "<p>Connectez-vous à AgentKosora pour consulter le détail.</p>"
        "<p>— L'équipe AgentKosora</p>"
    )
    return send_email(
        to_email=to_email,
        to_name=student_name or to_email,
        subject=f"AgentKosora — Note publiée : {exam_title}",
        html_content=html_content,
    )
