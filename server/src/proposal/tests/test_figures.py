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
    # Found in review: the same figure written another way
    ("₦2,500,000", "NGN2.5m"),
    ("NGN7,500,000", "₦7.5m"),
    ("₦2.5m", "₦2.5 m"),
    ("$500 to $2k", "between $500 and $2k"),
    ("12 branches", "twelve branches"),
    ("a 6\u2011week build", "6 weeks"),
    ("two and a half weeks", "2.5 weeks"),
    ("a fortnight", "2 weeks"),
    ("twenty-five percent", "25%"),
    ("five hundred thousand naira", "₦500k"),
    ("15 December to 20 December", "15-20 December"),
    ("the end of January", "2027-01-05"),
    ("double your orders", "a 2x increase"),
    # Not figures about the client's project
    ("Office 365", ""),
    ("delivered in 3 stages", ""),
    ("it may 5 people", "5 people"),
    ("remove double entry of orders", ""),
    ("two depots and one app", ""),
]
UNSUPPORTED = [
    ("50%", "50 hours", ["50%"]),
    ("$5,000", "5000 users", ["$5,000"]),
    ("$5,000", "£5,000", ["$5,000"]),
    ("$8,000", "$5,000", ["$8,000"]),
    ("12 clients", "", ["12"]),
    ("$5,000 and 6 weeks", "$5,000", ["6 weeks"]),
    # Found in review: invented figures that used to pass
    ("costs USD7500", "", ["USD7500"]),
    ("NGN350000 per month", "", ["NGN350000"]),
    ("NGN7,500,000", "500,000 orders", ["NGN7,500,000"]),
    ("about GBP7k", "", ["GBP7k"]),
    ("five hundred dollars", "", ["five hundred dollars"]),
    ("a million naira", "", ["a million naira"]),
    ("eighty percent of your time", "", ["eighty percent"]),
    ("seventy hours a month", "", ["seventy hours"]),
    ("a 3x return", "", ["3x"]),
    ("cut costs by half", "", ["by half"]),
    ("revenue will double", "", ["double"]),
    ("done within a month", "", ["1 month"]),
    ("by the end of March", "2027-01-05", ["of March"]),
    ("live by Q3", "", ["Q3"]),
    ("on the 15th", "", ["15th"]),
    ("ready by 3pm", "", ["3pm"]),
    ("We have helped twenty companies", "", ["twenty"]),
    ("Option 3 weeks", "", ["3 weeks"]),
    ("phase 7500", "", ["7500"]),
    ("40 minutes per call", "40 calls a day", ["40 minutes"]),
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
