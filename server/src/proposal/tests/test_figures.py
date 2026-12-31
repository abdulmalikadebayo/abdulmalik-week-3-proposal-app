from django.test import SimpleTestCase

from proposal.services.figures import unsupported_figures

SUPPORTED = [
    ("$5,000", "$5k"),
    ("₦2,500,000", "₦2.5m"),
    ("NGN 2,500,000", "₦2.5m"),
    ("2.5 million naira", "₦2.5m"),
    ("5,000 USD", "$5,000.00"),
    ("$8,000", "$5-8k"),
    ("$8,000", "$5,000 - 8,000"),
    ("6 weeks", "six weeks"),
    ("a six-week project", "6 weeks"),
    ("6 to 8 weeks", "6-8 weeks"),
    ("10 days", "10 working days"),
    ("30 percent", "30%"),
    ("$5,000 and 6 weeks", "$5,000 over 6 weeks"),
    ("between 5 and 8 weeks", "5-8 weeks"),
    ("5 January 2027", "2027-01-05"),
    ("January 5, 2027", "5th Jan 2027"),
    ("our call on 5 January", "2027-01-05"),
    ("goals for 2027", "2027-01-05"),
    ("1. Discovery\n2. Build", ""),
    ("Phase 2 follows Phase 1", ""),
    ("one clear process", ""),
    ("B2B teams using n8n and S3, 24/7", ""),
]
UNSUPPORTED = [
    ("50%", "50 hours", ["50%"]),
    ("$5,000", "5000 users", ["$5,000"]),
    ("$5,000", "£5,000", ["$5,000"]),
    ("$8,000", "$5,000", ["$8,000"]),
    ("12 clients", "", ["12"]),
    ("$5,000 and 6 weeks", "$5,000", ["6 weeks"]),
    ("8 weeks", "8 months", ["8 weeks"]),
    ("done in three weeks", "6 weeks", ["three weeks"]),
    ("6 January 2027", "2027-01-05", ["6 January 2027"]),
    ("cut costs by 40% and save 40%", "", ["40%"]),
]


class UnsupportedFiguresTests(SimpleTestCase):
    def test_figures_found_in_the_sources_pass(self):
        for draft, source in SUPPORTED:
            with self.subTest(draft=draft, source=source):
                self.assertEqual(unsupported_figures(draft, [source], []), [])

    def test_figures_missing_from_the_sources_are_returned(self):
        for draft, source, expected in UNSUPPORTED:
            with self.subTest(draft=draft, source=source):
                self.assertEqual(unsupported_figures(draft, [source], []), expected)

    def test_confirming_a_figure_clears_only_that_figure(self):
        found = unsupported_figures("$8,000 for 9 weeks", [], ["$8,000"])
        self.assertEqual(found, ["9 weeks"])

    def test_any_source_can_support_a_figure(self):
        self.assertEqual(unsupported_figures("$5,000", ["", "Fee: $5k"], []), [])
