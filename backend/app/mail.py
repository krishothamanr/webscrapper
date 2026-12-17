import logging
import smtplib
import threading
from email.message import EmailMessage
from functools import lru_cache

from app.config import get_settings

log = logging.getLogger(__name__)


class Mailer:
    def __init__(self, user: str, password: str, local: bool):
        self.user = user
        self.password = password
        self.local = local

    def send(self, to: str, subject: str, body: str) -> None:
        if not self.user:
            if self.local:
                log.warning("SMTP_USER not set, so this email was not sent. To %s:\n%s", to, body)
            else:
                log.error("SMTP_USER not set, so an email was not sent")
            return
        threading.Thread(target=self._send, args=(to, subject, body), daemon=True).start()

    def _send(self, to: str, subject: str, body: str) -> None:
        msg = EmailMessage()
        msg["From"] = f"Profile Scout <{self.user}>"
        msg["To"] = to
        msg["Subject"] = subject
        msg.set_content(body)
        try:
            with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=20) as smtp:
                smtp.login(self.user, self.password)
                smtp.send_message(msg)
        except Exception as e:
            log.warning("email send failed: %s", type(e).__name__)


@lru_cache
def get_mailer() -> Mailer:
    s = get_settings()
    return Mailer(s.smtp_user, s.smtp_password, s.app_url.startswith(("http://localhost", "http://127.0.0.1")))
