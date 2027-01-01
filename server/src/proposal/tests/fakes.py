from types import SimpleNamespace

from proposal.services.drafting import DraftOutput, ReviewOutput, SectionOutput


def full_draft(**changes) -> DraftOutput:
    def section(body, *sources):
        return SectionOutput(body=body, sources=list(sources))

    return DraftOutput(
        **{
            "introduction": section("Bright Foods wants orders to arrive on time."),
            "scope": section("An order tracking app for 12 branches."),
            "approach": section("We start with discovery.", "notes.txt", "made-up.txt"),
            "deliverables": section("- Tracking app\n- Staff training"),
            "next_steps": section("Reply to agree a start date."),
            "questions": ["Who will own the app?"],
            "conflicts": [],
            "concerns": [],
            **changes,
        }
    )


def review(**changes) -> ReviewOutput:
    return ReviewOutput(**{"questions": [], "conflicts": [], "concerns": [], **changes})


class FakeClient:
    """Stands in for anthropic.Anthropic and records what it was asked."""

    def __init__(self, output=None, stop_reason="end_turn", error=None):
        self.output, self.stop_reason, self.error = output, stop_reason, error
        self.calls = []
        self.messages = SimpleNamespace(parse=self._parse)

    def _parse(self, **kwargs):
        self.calls.append(kwargs)
        if self.error:
            raise self.error
        return SimpleNamespace(
            parsed_output=self.output,
            stop_reason=self.stop_reason,
            model=kwargs["model"],
            usage=SimpleNamespace(input_tokens=1200, output_tokens=800),
        )
