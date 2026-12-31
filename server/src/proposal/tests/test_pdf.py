import io

from django.test import SimpleTestCase

from pypdf import PdfReader

from proposal.services.pdf import build_pdf


def snapshot(**bodies) -> dict:
    sections = {"scope": "An app.", "pricing": "₦2.5m", **bodies}
    return {
        "client_name": "Ada Obi",
        "client_email": "ada@brightfoods.example",
        "company_name": "Bright Foods",
        "salesperson_name": "Sam Cole",
        "date_of_call": "2026-12-28",
        "sections": [
            {"key": k, "title": k.title(), "body": b, "note": ""}
            for k, b in sections.items()
        ],
    }


def read(content: bytes) -> str:
    return "\n".join(p.extract_text() for p in PdfReader(io.BytesIO(content)).pages)


class BuildPdfTests(SimpleTestCase):
    def test_holds_the_content_but_not_the_email_address(self):
        text = read(build_pdf(snapshot()))
        for expected in ("Bright Foods", "Ada Obi", "28 December 2026", "₦2.5m"):
            self.assertIn(expected, text)
        self.assertNotIn("ada@brightfoods.example", text)

    def test_survives_awkward_text(self):
        awkward = {
            "long word": "x" * 300,
            "many lines": "Phase A: ₦1m\nPhase B: ₦1.5m\n\n- One\n- Two",
            "very long": "Plain words here. " * 1500,
            "emoji and other scripts": "Hello 🎉 你好",
            "looks like html": "<b>not bold</b> & <script>alert(1)</script>",
        }
        for name, body in awkward.items():
            with self.subTest(name):
                self.assertTrue(read(build_pdf(snapshot(scope=body))))
        self.assertIn(
            "<b>not bold</b>",
            read(build_pdf(snapshot(scope=awkward["looks like html"]))),
        )
