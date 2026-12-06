import smtplib
import ssl
from email.message import EmailMessage
from email.utils import formataddr, make_msgid
from .config import settings


class MailerError(Exception):
    pass


def send_mail(to: str, subject: str, body: str) -> None:
    """Send a plain-text email through the SMTP account configured in .env."""
    user = (settings.smtp_user or "").strip()
    password = (settings.smtp_password or "").replace(" ", "").strip()
    if not user or not password:
        raise MailerError(
            "Email sending is not set up yet. Add SMTP_USER and SMTP_PASSWORD to backend/.env and restart the backend."
        )

    msg = EmailMessage()
    msg["From"] = formataddr((settings.smtp_from_name, user))
    msg["To"] = to
    msg["Subject"] = subject
    msg["Message-ID"] = make_msgid()
    msg.set_content(body)

    context = ssl.create_default_context()
    try:
        if settings.smtp_port == 465:
            with smtplib.SMTP_SSL(settings.smtp_host, settings.smtp_port, context=context, timeout=30) as server:
                server.login(user, password)
                server.send_message(msg)
        else:
            with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=30) as server:
                server.starttls(context=context)
                server.login(user, password)
                server.send_message(msg)
    except smtplib.SMTPAuthenticationError:
        raise MailerError(
            "Email login failed. For Gmail, SMTP_PASSWORD must be a 16-character App Password, not your normal password."
        )
    except smtplib.SMTPRecipientsRefused:
        raise MailerError(f"The mail server rejected the recipient address: {to}")
    except (smtplib.SMTPException, OSError) as e:
        raise MailerError(f"Could not send email: {e}")
