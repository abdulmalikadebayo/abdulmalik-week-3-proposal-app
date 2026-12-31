import csv
import io

from django.utils import timezone

from ..models import Proposal


def _safe(value) -> str:
    """Stop spreadsheets from running text that looks like a formula."""
    text = str(value if value is not None else "")
    return f"'{text}" if text[:1] in ("=", "+", "-", "@", "\t", "\r") else text


def _when(value) -> str:
    return f"{timezone.localtime(value):%Y-%m-%d %H:%M}" if value else ""


def export_csv() -> str:
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(
        "ID,Company,Client,Client email,Salesperson,Status,Version,Owner,Approver,"
        "Created,Sent,Last event,Last reference".split(",")
    )
    proposals = Proposal.objects.select_related("owner", "approver").prefetch_related(
        "events"
    )
    for p in proposals:
        last = next(iter(p.events.all()), None)
        row = [
            p.pk,
            p.company_name,
            p.client_name,
            p.client_email,
            p.salesperson_name,
            p.get_status_display(),
            p.revision,
            p.owner.username,
            p.approver.username if p.approver else "",
            _when(p.created_at),
            _when(p.sent_at),
            last.message if last else "",
            last.reference if last else "",
        ]
        writer.writerow([_safe(value) for value in row])
    # The marker makes Excel read the file as UTF-8, so ₦ displays correctly.
    return "\ufeff" + output.getvalue()
