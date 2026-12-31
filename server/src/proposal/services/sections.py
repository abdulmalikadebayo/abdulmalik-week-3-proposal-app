from ..models import Section


def replace_body(section: Section, body: str, **changes) -> Section:
    """Swap a section's text and keep the old text so it can be restored."""
    if section.body and section.body != body:
        section.versions.create(version=section.version, body=section.body)
    section.body = body
    section.version += 1
    for field, value in changes.items():
        setattr(section, field, value)
    section.save()
    return section
