from __future__ import annotations

import logging
import smtplib
import time
from email.message import EmailMessage
from html import escape

from app.core.config import settings

logger = logging.getLogger(__name__)


class EmailConfigurationError(Exception):
    """SMTP host, credentials, or EMAIL_FROM missing."""


class EmailSendError(Exception):
    """SMTP rejected the message or the send failed after retries."""

    def __init__(self, detail: str) -> None:
        super().__init__(detail)
        self.detail = detail


def _build_message(to_email: str, subject: str, html_body: str, text_body: str) -> EmailMessage:
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = settings.email_from.strip()
    msg["To"] = to_email
    msg.set_content(text_body)
    msg.add_alternative(html_body, subtype="html")
    return msg


def _send_smtp_once(msg: EmailMessage) -> None:
    timeout = settings.smtp_timeout_seconds
    if settings.smtp_use_ssl:
        with smtplib.SMTP_SSL(
            settings.smtp_host,
            settings.smtp_port,
            timeout=timeout,
        ) as smtp:
            smtp.login(settings.smtp_user, settings.smtp_password)
            smtp.send_message(msg)
    else:
        with smtplib.SMTP(
            settings.smtp_host,
            settings.smtp_port,
            timeout=timeout,
        ) as smtp:
            smtp.ehlo()
            if settings.smtp_use_tls:
                smtp.starttls()
                smtp.ehlo()
            smtp.login(settings.smtp_user, settings.smtp_password)
            smtp.send_message(msg)


def send_login_otp_email(to_email: str, otp_code: str) -> None:
    """
    Send login OTP via SMTP (STARTTLS on 587 or SSL on 465).
    Retries transient connection/server errors. Never logs the OTP or password.
    """
    host = (settings.smtp_host or "").strip()
    user = (settings.smtp_user or "").strip()
    password = settings.smtp_password or ""
    sender = (settings.email_from or "").strip()
    if not host or not user or not password or not sender:
        raise EmailConfigurationError()

    safe_otp = escape(otp_code, quote=False)
    safe_app = (settings.app_name or "LeadForge").splitlines()[0].strip()[:200] or "LeadForge"
    subject = f"{safe_app} — login code"
    html_body = (
        f"<p>Your login code is <strong>{safe_otp}</strong>.</p>"
        f"<p>It expires in {settings.otp_expire_minutes} minutes.</p>"
        "<p>If you did not request this code, you can ignore this email.</p>"
    )
    text_body = (
        f"Your login code is {otp_code}.\n\n"
        f"It expires in {settings.otp_expire_minutes} minutes.\n\n"
        "If you did not request this code, you can ignore this email."
    )

    msg = _build_message(to_email, subject, html_body, text_body)

    max_attempts = max(1, settings.email_otp_max_retries)
    base_delay = max(0.1, settings.email_otp_retry_base_seconds)

    for attempt in range(max_attempts):
        try:
            _send_smtp_once(msg)
            return
        except smtplib.SMTPAuthenticationError as exc:
            raise EmailSendError(f"SMTP authentication failed: {exc}") from exc
        except smtplib.SMTPRecipientsRefused as exc:
            raise EmailSendError(f"SMTP refused recipient: {exc}") from exc
        except (OSError, TimeoutError, smtplib.SMTPException) as exc:
            last_detail = f"Email send failed: {exc}"
            logger.warning(
                "SMTP send failed (attempt %s/%s): %s",
                attempt + 1,
                max_attempts,
                exc,
            )
            if attempt < max_attempts - 1:
                time.sleep(base_delay * (2**attempt))
                continue
            raise EmailSendError(last_detail) from exc

    raise RuntimeError("SMTP OTP send loop exited unexpectedly")


def public_email_error_message(exc: EmailSendError) -> str:
    """Safe message for API clients (hide verbose errors in production)."""
    if settings.app_env == "production":
        return "Could not send login email. Please try again in a few minutes."
    return exc.detail[:800]


def send_client_welcome_email(
    to_email: str,
    client_name: str,
    owner_full_name: str | None = None,
) -> None:
    """
    Send a welcome email after a client account is created by an admin.
    Retries transient SMTP errors. Does not raise on success.
    """
    host = (settings.smtp_host or "").strip()
    user = (settings.smtp_user or "").strip()
    password = settings.smtp_password or ""
    sender = (settings.email_from or "").strip()
    if not host or not user or not password or not sender:
        raise EmailConfigurationError()

    login_url = f"{settings.frontend_public_url.rstrip('/')}/login"
    safe_name = escape(client_name, quote=False)
    safe_email = escape(to_email, quote=False)
    safe_login_url = escape(login_url, quote=True)
    greeting = (
        f"Hello {escape(owner_full_name.strip(), quote=False)},"
        if owner_full_name and owner_full_name.strip()
        else "Hello,"
    )

    subject = "LeadForge — your account is ready"
    html_body = (
        f"<p>{greeting}</p>"
        "<p>Your LeadForge account has been created by your administrator.</p>"
        f"<p><strong>Name:</strong> {safe_name}<br>"
        f"<strong>Login email:</strong> {safe_email}</p>"
        f'<p><a href="{safe_login_url}">Sign in to LeadForge</a></p>'
        "<p>How to sign in:</p>"
        "<ol>"
        "<li>Open the link above.</li>"
        "<li>Enter your email address.</li>"
        "<li>Request a one-time login code.</li>"
        "<li>Enter the 6-digit code from your email to access your dashboard.</li>"
        "</ol>"
        "<p>If you did not expect this email, you can ignore it or contact your administrator.</p>"
        "<p>— LeadForge</p>"
    )
    text_greeting = (
        f"Hello {owner_full_name.strip()},"
        if owner_full_name and owner_full_name.strip()
        else "Hello,"
    )
    text_body = (
        f"{text_greeting}\n\n"
        "Your LeadForge account has been created by your administrator.\n\n"
        f"Organization: {client_name}\n"
        f"Login email: {to_email}\n\n"
        f"Sign in here:\n{login_url}\n\n"
        "How to sign in:\n"
        "1. Open the link above.\n"
        "2. Enter your email address.\n"
        "3. Request a one-time login code.\n"
        "4. Enter the 6-digit code from your email to access your dashboard.\n\n"
        "If you did not expect this email, you can ignore it or contact your administrator.\n\n"
        "— LeadForge"
    )

    msg = _build_message(to_email, subject, html_body, text_body)

    max_attempts = max(1, settings.email_otp_max_retries)
    base_delay = max(0.1, settings.email_otp_retry_base_seconds)

    for attempt in range(max_attempts):
        try:
            _send_smtp_once(msg)
            return
        except smtplib.SMTPAuthenticationError as exc:
            raise EmailSendError(f"SMTP authentication failed: {exc}") from exc
        except smtplib.SMTPRecipientsRefused as exc:
            raise EmailSendError(f"SMTP refused recipient: {exc}") from exc
        except (OSError, TimeoutError, smtplib.SMTPException) as exc:
            last_detail = f"Email send failed: {exc}"
            logger.warning(
                "Welcome email SMTP send failed (attempt %s/%s): %s",
                attempt + 1,
                max_attempts,
                exc,
            )
            if attempt < max_attempts - 1:
                time.sleep(base_delay * (2**attempt))
                continue
            raise EmailSendError(last_detail) from exc

    raise RuntimeError("SMTP welcome email send loop exited unexpectedly")
