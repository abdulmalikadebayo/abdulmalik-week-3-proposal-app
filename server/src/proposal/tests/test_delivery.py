import csv
import io
import smtplib
from datetime import timedelta
from unittest.mock import patch

from django.core import mail
from django.test import TransactionTestCase, override_settings
from django.utils import timezone

from proposal.models import Event, Proposal
from proposal.services import delivery
from user.models import Profile

from .helpers import make_approved, make_drafted, make_user
from .races import run_together
from .test_workflow import WorkflowTestCase


class FakeMailer:
    def __init__(self, open_error=None, send_error=None):
        self.open_error, self.send_error = open_error, send_error

    def open(self):
        if self.open_error:
            raise self.open_error

    def send_messages(self, messages):
        if self.send_error:
            raise self.send_error
        return len(messages)

    def close(self):
        raise smtplib.SMTPServerDisconnected("closing twice must not matter")


@override_settings(
    EMAIL_CONFIGURED=True, ALERT_EMAIL="", PUBLIC_URL="https://app.example"
)
class DeliveryTestCase(WorkflowTestCase):
    def setUp(self):
        super().setUp()
        self.proposal = make_approved(
            self.sales, self.manager, client_email="ada@client.example"
        )

    def send(self):
        return self.post(self.sales, "send")

    def set_status(self, status):
        Proposal.objects.filter(pk=self.proposal.pk).update(status=status)

    def send_with(self, mailer):
        with (
            patch.object(delivery, "get_mailer", return_value=mailer),
            self.assertLogs("proposal", "ERROR"),
        ):
            return self.send()

    def public(self, suffix=""):
        self.client.force_authenticate(None)
        token = Proposal.objects.get(pk=self.proposal.pk).client_token
        return self.client.get(f"/api/public/proposals/{token}/{suffix}")


class SendTests(DeliveryTestCase):
    def test_the_client_gets_the_link_and_the_pdf(self):
        response = self.send()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["status"], "sent")
        [message] = mail.outbox
        self.assertEqual(message.to, ["ada@client.example"])
        self.assertEqual(message.subject, "Proposal for Bright Foods")
        token = Proposal.objects.get(pk=self.proposal.pk).client_token
        self.assertIn(f"https://app.example/p/{token}", message.body)
        self.assertIn("Hi Ada Obi,", message.body)
        self.assertIn("Sam Cole", message.body)
        [attachment] = message.attachments
        self.assertEqual(attachment.mimetype, "application/pdf")
        self.assertTrue(attachment.content.startswith(b"%PDF"))

    def test_a_client_reply_goes_to_the_salesperson(self):
        self.send()
        self.assertEqual(mail.outbox[0].reply_to, [self.sales.email])

    def test_nothing_unapproved_can_be_sent(self):
        for status in ("draft", "in_review", "sending", "sent", "send_unconfirmed"):
            with self.subTest(status):
                Proposal.objects.filter(pk=self.proposal.pk).update(
                    status=status, send_started_at=timezone.now()
                )
                self.assertEqual(self.send().status_code, 409)
        self.assertEqual(mail.outbox, [])

    def test_sending_twice_sends_once(self):
        self.send()
        self.assertEqual(self.send().status_code, 409)
        self.assertEqual(len(mail.outbox), 1)

    def test_a_switched_off_link_stops_the_send(self):
        self.post(self.manager, "link", {"enabled": False})
        self.assertEqual(self.send().status_code, 409)
        self.assertEqual((self.status(), mail.outbox), ("approved", []))

    def test_an_invalid_address_is_a_definite_failure(self):
        response = self.send_with(FakeMailer(send_error=ValueError("bad address")))
        self.assertEqual(response.status_code, 502)
        self.assertEqual(self.status(), "send_failed")

    def test_only_the_owner_can_send(self):
        self.assertEqual(self.post(self.manager, "send").status_code, 403)

    def test_definite_failures_can_be_retried(self):
        failures = [
            FakeMailer(open_error=ConnectionRefusedError("no server")),
            FakeMailer(open_error=smtplib.SMTPAuthenticationError(535, b"bad login")),
            FakeMailer(send_error=smtplib.SMTPRecipientsRefused({"a": (550, b"no")})),
            FakeMailer(send_error=smtplib.SMTPDataError(554, b"rejected")),
        ]
        for mailer in failures:
            response = self.send_with(mailer)
            self.assertEqual(response.status_code, 502)
            self.assertTrue(response.data["reference"])
            self.assertNotIn("bad login", response.data["error"])
            self.assertEqual(self.status(), "send_failed")
        self.assertEqual(self.send().data["status"], "sent")
        self.assertEqual(len(mail.outbox), 1)

    def test_a_lost_connection_mid_send_is_unconfirmed_and_not_retried(self):
        for error in (smtplib.SMTPServerDisconnected("gone"), TimeoutError()):
            self.set_status("approved")
            self.assertEqual(
                self.send_with(FakeMailer(send_error=error)).status_code, 502
            )
            self.assertEqual(self.status(), "send_unconfirmed")
            self.assertEqual(self.send().status_code, 409)

    def test_a_person_settles_an_unconfirmed_send(self):
        for was_sent, expected in ((True, "sent"), (False, "send_failed")):
            self.set_status("send_unconfirmed")
            response = self.post(self.sales, "resolve-send", {"was_sent": was_sent})
            self.assertEqual(response.data["status"], expected)
        self.assertEqual(
            self.post(self.sales, "resolve-send", {"was_sent": True}).status_code, 409
        )

    def test_a_crash_after_sending_ends_as_unconfirmed(self):
        real = delivery.log_event

        def fail_on_sent(proposal, actor, kind, *args, **kwargs):
            if kind == "sent":
                raise RuntimeError("database went away")
            return real(proposal, actor, kind, *args, **kwargs)

        with (
            patch.object(delivery, "log_event", fail_on_sent),
            self.assertLogs("koya_proposals", "ERROR"),
        ):
            self.assertEqual(self.send().status_code, 500)
        self.assertEqual(self.status(), "sending")
        self.assertEqual(self.send().status_code, 409)
        Proposal.objects.update(send_started_at=timezone.now() - timedelta(minutes=7))
        url = f"/api/proposals/{self.proposal.pk}/"
        self.assertEqual(self.client.get(url).data["status"], "send_unconfirmed")
        self.assertEqual(len(mail.outbox), 1)

    def test_a_pdf_failure_sends_nothing(self):
        with (
            patch.object(delivery, "build_pdf", side_effect=RuntimeError("font")),
            self.assertLogs("proposal", "ERROR"),
        ):
            response = self.send()
        self.assertEqual(response.status_code, 500)
        self.assertIn("PDF", response.data["error"])
        self.assertEqual((self.status(), mail.outbox), ("approved", []))

    @override_settings(EMAIL_CONFIGURED=False)
    def test_missing_email_settings_are_explained(self):
        with self.assertLogs("proposal", "ERROR"):
            response = self.send()
        self.assertIn("not set up", response.data["error"])
        self.assertEqual(self.status(), "send_failed")

    @override_settings(DAILY_EMAIL_LIMIT=0)
    def test_the_daily_limit_stops_sending(self):
        self.assertEqual(self.send().status_code, 429)
        self.assertEqual((self.status(), mail.outbox), ("approved", []))

    def test_line_breaks_in_a_name_cannot_break_the_email(self):
        snapshot = {**self.proposal.snapshot, "company_name": "A\nBcc: x@y.example"}
        Proposal.objects.update(snapshot=snapshot)
        self.assertEqual(self.send().status_code, 200)
        self.assertEqual(mail.outbox[0].subject, "Proposal for A Bcc: x@y.example")


@override_settings(EMAIL_CONFIGURED=True, PUBLIC_URL="https://app.example")
class SendRaceTests(TransactionTestCase):
    def test_two_sends_at_once_send_one_email(self):
        sales = make_user("sales", Profile.Role.SALES)
        manager = make_user("manager", Profile.Role.MANAGER)
        proposal = make_approved(sales, manager)
        run_together(*[lambda: delivery.send_to_client(proposal.pk, sales)] * 2)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(Event.objects.filter(kind="sent").count(), 1)


@override_settings(EMAIL_CONFIGURED=True, PUBLIC_URL="https://app.example")
class NotifyManagerTests(WorkflowTestCase):
    def test_submitting_emails_the_managers_a_review_link(self):
        self.post(self.sales, "submit")
        [message] = mail.outbox
        self.assertEqual(message.to, ["manager@demo.com"])
        self.assertIn(f"https://app.example/proposals/{self.proposal.pk}", message.body)

    def test_a_failed_email_keeps_the_submission_and_can_be_resent(self):
        mailer = FakeMailer(open_error=ConnectionRefusedError())
        with (
            patch.object(delivery, "get_mailer", return_value=mailer),
            self.assertLogs("proposal", "ERROR"),
        ):
            response = self.post(self.sales, "submit")
        self.assertEqual(response.data["status"], "in_review")
        self.assertEqual(response.data["events"][0]["kind"], "manager_email_failed")
        self.assertEqual(self.post(self.sales, "notify").status_code, 200)
        self.assertEqual(len(mail.outbox), 1)


@override_settings(EMAIL_CONFIGURED=True)
class NotifyManagerCrashTests(WorkflowTestCase):
    def test_an_unexpected_email_error_is_logged_and_keeps_the_submission(self):
        mailer = FakeMailer(send_error=ValueError("bad\x00address"))
        with (
            patch.object(delivery, "get_mailer", return_value=mailer),
            self.assertLogs("proposal", "ERROR"),
        ):
            response = self.post(self.sales, "submit")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["events"][0]["kind"], "manager_email_failed")


class ClientPageTests(DeliveryTestCase):
    def test_browsers_do_not_keep_copies(self):
        self.assertEqual(self.public()["Cache-Control"], "no-store")
        self.assertEqual(self.public("pdf/")["Cache-Control"], "no-store")

    def test_a_mangled_link_gets_the_same_polite_answer(self):
        response = self.client.get("/api/public/proposals/a%00/")
        self.assertEqual(response.status_code, 404)
        self.assertIn("not available", response.data["error"])

    def test_the_client_sees_the_proposal_and_nothing_internal(self):
        response = self.public()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            set(response.data),
            {
                "client_name",
                "company_name",
                "salesperson_name",
                "date_of_call",
                "sections",
            },
        )
        self.assertEqual(
            set(response.data["sections"][0]), {"key", "title", "body", "note"}
        )
        pdf = self.public("pdf/")
        self.assertEqual(pdf["Content-Type"], "application/pdf")
        self.assertTrue(pdf.content.startswith(b"%PDF"))

    def test_the_link_does_not_work_before_approval(self):
        self.proposal = make_drafted(self.sales)
        self.assertEqual(self.public().status_code, 404)
        self.assertEqual(self.public("pdf/").status_code, 404)

    def test_a_manager_can_switch_the_link_off_and_on(self):
        self.assertEqual(
            self.post(self.sales, "link", {"enabled": False}).status_code, 403
        )
        self.post(self.manager, "link", {"enabled": False})
        response = self.public()
        self.assertEqual(response.status_code, 404)
        self.assertIn("not available", response.data["error"])
        self.assertEqual(self.public("pdf/").status_code, 404)
        self.post(self.manager, "link", {"enabled": True})
        self.assertEqual(self.public().status_code, 200)

    def test_sending_a_revision_closes_the_old_link_and_says_so(self):
        self.send()
        copy = self.post(self.sales, "revise").data["id"]
        self.assertEqual(self.public().status_code, 200)
        Proposal.objects.filter(pk=copy).update(status="sent", approver=self.manager)
        for suffix in ("", "pdf/"):
            response = self.public(suffix)
            self.assertEqual(response.status_code, 410)
            self.assertIn("newer version", response.data["error"])

        self.client.force_authenticate(self.manager)
        old = self.client.get(f"/api/proposals/{self.proposal.pk}/").data
        self.assertEqual((old["revised_by"], old["is_replaced"]), (copy, True))
        self.assertEqual(old["client_link"], "")
        self.assertNotIn("link", old["actions"])

    def test_an_unknown_link_looks_the_same_as_a_disabled_one(self):
        response = self.client.get("/api/public/proposals/nope/")
        self.assertEqual(response.status_code, 404)
        self.assertIn("not available", response.data["error"])


class TestFailureTests(DeliveryTestCase):
    def test_a_manager_can_make_the_next_step_fail_once(self):
        for step, status in (("email", "send_failed"), ("pdf", "send_failed")):
            self.post(self.manager, "test-failure", {"step": step})
            with self.assertLogs("proposal", "ERROR"):
                response = self.send()
            self.assertGreaterEqual(response.status_code, 500)
            self.assertIn("test failure", response.data["error"].lower())
            self.assertEqual(self.status(), status)
        self.assertEqual(mail.outbox, [])
        self.assertEqual(self.send().status_code, 200)

    def test_sales_cannot_and_unknown_steps_are_refused(self):
        self.assertEqual(
            self.post(self.sales, "test-failure", {"step": "pdf"}).status_code, 403
        )
        self.assertEqual(
            self.post(self.manager, "test-failure", {"step": "x"}).status_code, 400
        )


class ExportTests(DeliveryTestCase):
    def test_the_log_exports_and_neutralises_formulas(self):
        Proposal.objects.filter(pk=self.proposal.pk).update(company_name="=1+1")
        self.client.force_authenticate(self.manager)
        response = self.client.get("/api/proposals/export/")
        self.assertIn("text/csv", response["Content-Type"])
        rows = list(csv.DictReader(io.StringIO(response.content.decode("utf-8-sig"))))
        self.assertEqual(len(rows), 2)
        row = next(r for r in rows if r["ID"] == str(self.proposal.pk))
        self.assertEqual(row["Company"], "'=1+1")
        self.assertEqual(row["Status"], "Approved")
        self.assertEqual(row["Approver"], "manager@demo.com")
