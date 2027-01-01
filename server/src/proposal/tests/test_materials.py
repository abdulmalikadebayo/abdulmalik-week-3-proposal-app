from django.test import SimpleTestCase

from proposal.services.errors import MaterialError
from proposal.services.materials import MAX_BYTES, MAX_CHARACTERS, extract_text

from .helpers import make_pdf

WORDS = "The client wants faster order tracking across every branch. " * 8


class ExtractTextTests(SimpleTestCase):
    def assertRejected(self, name, content, fragment):
        with self.assertRaises(MaterialError) as caught:
            extract_text(name, content)
        self.assertIn(fragment, caught.exception.message)

    def test_reads_text_markdown_and_pdf(self):
        self.assertEqual(extract_text("a.txt", "Budget ₦5m".encode()), "Budget ₦5m")
        self.assertEqual(extract_text("A.MD", b"# Notes"), "# Notes")
        self.assertIn("faster order tracking", extract_text("a.pdf", make_pdf(WORDS)))

    def test_a_pdf_with_unreadable_pages_is_refused_and_names_them(self):
        self.assertRejected("a.pdf", make_pdf(WORDS, "", WORDS, ""), "Pages 2, 4 of")
        self.assertRejected("a.pdf", make_pdf(WORDS, ""), "Page 2 of")

    def test_null_characters_are_removed_because_postgres_refuses_them(self):
        self.assertEqual(extract_text("a.txt", b"a\x00b"), "ab")

    def test_each_unusable_file_gets_its_own_reason(self):
        self.assertRejected("a.txt", b"  \n ", "empty")
        self.assertRejected("a.pdf", b"", "empty")
        self.assertRejected("a.pdf", make_pdf("Page 1"), "scan")
        self.assertRejected("a.pdf", make_pdf(WORDS, password="x"), "password")
        self.assertRejected("a.pdf", b"not a pdf at all", "damaged")
        self.assertRejected("a.docx", b"abc", "PDF, TXT or MD")
        self.assertRejected("a.txt", b"\xff\xfe\xff\x80", "UTF-8")
        self.assertRejected("a.txt", b"a" * (MAX_BYTES + 1), "4 MB")
        self.assertRejected("a.txt", b"a" * (MAX_CHARACTERS + 1), "100,000")
