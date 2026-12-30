import json


def create_invoice_chunks(invoice_data: dict, max_chars: int = 2000):
    """Split a processed invoice into chunks that are each valid JSON.

    The first chunk holds everything except the line items. The line items
    follow in groups, each labelled with its invoice number.
    """
    invoice = dict(invoice_data["invoice"])
    line_items = invoice.pop("line_items", None) or []
    invoice["line_item_count"] = len(line_items)

    chunks = [to_json({**invoice_data, "invoice": invoice})]
    group = []

    def add_group(last_item_number):
        chunks.append(to_json({
            "invoice_number": invoice.get("invoice_number"),
            "line_item_numbers": (
                f"{last_item_number - len(group) + 1}-{last_item_number} "
                f"of {len(line_items)}"
            ),
            "line_items": group
        }))

    for index, item in enumerate(line_items):
        if group and len(to_json(group + [item])) > max_chars:
            add_group(index)
            group = []

        group.append(item)

    if group:
        add_group(len(line_items))

    return chunks


def to_json(value):
    return json.dumps(value, indent=1, default=str, ensure_ascii=False)
