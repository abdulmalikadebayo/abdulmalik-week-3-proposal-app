import logging
import sys
import threading

from django.conf import settings
from django.core.mail import EmailMessage
from django.utils import timezone

# For each server process, so a flood of failures cannot use up the email allowance.
DAILY_LIMIT = 10


class AlertHandler(logging.Handler):
    """Emails ALERT_EMAIL when something fails, because nobody may be on the page.

    It sends the error's type but not its text, which can hold client details.
    """

    def __init__(self, level=logging.ERROR):
        super().__init__(level)
        self.day, self.sent = None, 0
        self.thread = None

    def emit(self, record):
        if not (settings.ALERT_EMAIL and settings.EMAIL_CONFIGURED):
            return
        today = timezone.localdate()
        if today != self.day:
            self.day, self.sent = today, 0
        if self.sent >= DAILY_LIMIT:
            return
        self.sent += 1

        text = record.getMessage()
        lines = [text]
        if record.exc_info and record.exc_info[0]:
            lines.append(f"Error type: {record.exc_info[0].__name__}")
        lines.append(f"Open the app: {settings.PUBLIC_URL}")
        if self.sent == DAILY_LIMIT:
            lines.append("No more alerts today. Check the server logs.")
        message = EmailMessage(
            subject=f"Koya Proposals failure: {' '.join(text.split())[:100]}",
            body="\n\n".join(lines),
            from_email=settings.DEFAULT_FROM_EMAIL,
            to=[settings.ALERT_EMAIL],
        )
        # The failing request may hold a database lock, so it must not wait for email.
        self.thread = threading.Thread(target=self._send, args=(message,), daemon=True)
        self.thread.start()

    @staticmethod
    def _send(message: EmailMessage) -> None:
        try:
            message.send()
        except Exception as error:
            # Logging this as an error would ask for another alert.
            print(f"Alert email failed: {type(error).__name__}", file=sys.stderr)

    def wait(self) -> None:
        if self.thread:
            self.thread.join()
