import logging

from django.core import mail
from django.test import SimpleTestCase, override_settings

from koya_proposals.alerts import DAILY_LIMIT, AlertHandler


@override_settings(ALERT_EMAIL="owner@koya.example", EMAIL_CONFIGURED=True)
class AlertTests(SimpleTestCase):
    def setUp(self):
        self.handler = AlertHandler()
        self.logger = logging.Logger("proposal.test")
        self.logger.addHandler(self.handler)

    def fail(self, message="draft failed for proposal 3 [AB12CD34]: No answer"):
        try:
            raise ValueError("ada@client.example")
        except ValueError:
            self.logger.exception(message)
        self.handler.wait()

    def test_a_failure_emails_the_owner_without_client_details(self):
        self.fail()
        [message] = mail.outbox
        self.assertEqual(message.to, ["owner@koya.example"])
        self.assertIn("AB12CD34", message.body)
        self.assertIn("ValueError", message.body)
        self.assertNotIn("ada@client.example", message.body)

    def test_a_flood_of_failures_cannot_use_up_the_email_allowance(self):
        for _ in range(DAILY_LIMIT + 5):
            self.fail()
        self.assertEqual(len(mail.outbox), DAILY_LIMIT)
        self.assertIn("No more alerts today", mail.outbox[-1].body)

    def test_nothing_is_sent_without_an_address(self):
        with override_settings(ALERT_EMAIL=""):
            self.fail()
        self.assertEqual(mail.outbox, [])

    def test_a_broken_mail_server_does_not_break_the_app(self):
        with override_settings(MAILERS={"default": {"BACKEND": "no.such.Backend"}}):
            self.fail()

    def test_the_app_uses_it(self):
        for name in ("proposal", "koya_proposals", "user"):
            handlers = logging.getLogger(name).handlers
            self.assertTrue(any(isinstance(h, AlertHandler) for h in handlers), name)
