import smtplib
from email.message import EmailMessage
from typing import Protocol


class Sender(Protocol):
    def send(self, *, message_id: str, recipient: str, subject: str, body: str) -> None: ...


class SmtpSender:
    def __init__(self, host: str, port: int, mail_from: str, timeout: float = 10.0) -> None:
        self._host = host
        self._port = port
        self._from = mail_from
        self._timeout = timeout

    def send(self, *, message_id: str, recipient: str, subject: str, body: str) -> None:
        msg = EmailMessage()
        msg["From"] = self._from
        msg["To"] = recipient
        msg["Subject"] = subject
        # A stable Message-ID lets duplicates from at-least-once delivery be counted (QAS-6).
        msg["Message-ID"] = message_id
        msg.set_content(body)
        with smtplib.SMTP(self._host, self._port, timeout=self._timeout) as smtp:
            smtp.send_message(msg)
