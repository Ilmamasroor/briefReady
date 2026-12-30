"""Build the deliverables checklist from verified items."""
from models import ChecklistLine, Item


def build_checklist(items: list[Item]) -> list[ChecklistLine]:
    lines = []
    for item in items:
        if item.category not in ("deliverable", "feature"):
            continue
        confirmed = item.status == "confirmed"
        lines.append(ChecklistLine(
            id=f"c{len(lines) + 1}",
            text=item.value if confirmed else f"{item.label}: To be confirmed",
            state="included" if confirmed else "to_be_confirmed",
            item_id=item.id,
        ))
    return lines
