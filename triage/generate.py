"""Make synthetic labelled requests for training, from templates.

The hand-written dev and test sentences in ``data/`` are not produced here and
are never trained on.
"""
from __future__ import annotations

import csv
import random
from pathlib import Path

HERE = Path(__file__).resolve().parent

SLOTS = {
    "metric": ["sales", "revenue", "gross margin", "stock value", "lead time", "spend", "scrap", "returns",
               "order volume", "fill rate", "inventory turns", "price changes", "backorders", "freight cost"],
    "thing": ["orders", "materials", "vendors", "customers", "stores", "items", "invoices", "shipments",
              "work orders", "purchase orders", "stock counts", "BOMs"],
    "dim": ["region", "store", "category", "vendor", "month", "warehouse", "buyer", "product line", "customer type"],
    "period": ["last month", "last quarter", "this year", "since April", "over the past two years",
               "during the summer", "week by week", "year on year"],
    "role": ["buyer", "warehouse manager", "planner", "finance team", "sales rep", "director", "vendor",
             "stock controller", "data steward", "plant supervisor"],
    "doc": ["invoice", "purchase order", "ship notice", "price list", "stock report", "credit note",
            "delivery note", "requisition", "scorecard", "exception report"],
    "system": ["the ERP", "the warehouse system", "the CRM", "the finance system", "the planning tool",
               "the shared drive", "the old system", "the ticketing tool"],
    "when": ["every morning", "every Monday", "at month end", "each night", "every hour", "on the first of the month",
             "every Friday afternoon", "daily at six"],
    "event": ["an order is approved", "stock runs low", "a delivery is received", "a new item is created",
              "an invoice arrives", "a vendor is blocked", "a price changes", "a count is posted",
              "a ticket is raised", "a shipment leaves"],
    "action": ["send an email to the {role}", "create a {doc}", "update {system}", "open a ticket",
               "notify the {role}", "copy the record to {system}", "archive the {doc}", "lock the record"],
    "text_source": ["supplier emails", "scanned invoices", "customer complaints", "handwritten notes",
                    "photos of goods", "contract PDFs", "free text notes", "support chat logs",
                    "inspection comments", "voice messages"],
    "future": ["next week", "next month", "next quarter", "over the coming season", "for the next 28 days"],
    "risk": ["arrive late", "run out", "fail inspection", "be returned", "go unsold", "overrun their budget",
             "stop ordering", "be short shipped"],
}

TEMPLATES = {
    "analytics": [
        "Show {metric} by {dim} {period}", "What was our {metric} {period}?", "Why did {metric} drop {period}?",
        "Why is {metric} higher in one {dim} than another?", "I need a dashboard of {metric} by {dim}",
        "Can you report {metric} for each {dim} {period}", "How many {thing} did we have {period}?",
        "Which {thing} had the highest {metric} {period}?", "Compare {metric} across {dim} {period}",
        "We want to understand what drives {metric}", "Give the {role} a summary of {metric}",
        "Is there a link between {metric} and {dim}?", "List the {thing} with no activity {period}",
        "Chart the trend in {metric} {period}", "Break down {metric} by {dim}",
        "Pull a list of {thing} by {dim} for the {role}", "What percentage of {thing} were late {period}?",
        "Analyse how accurate our AI forecast was {period}", "A report on how often the automated {doc} job failed {period}",
        "Do higher prices reduce {metric}?", "I would like to filter {metric} by {dim} myself",
        "Where are we losing money on {thing}?", "The {role} is asking for figures on {metric} {period}",
        "Investigate the difference in {metric} between two {dim}s", "Top ten {thing} ranked by {metric}",
        "Let us see the history of {metric} on one screen",
    ],
    "automation": [
        "Send the {doc} to the {role} {when}", "When {event}, {action}", "Automatically {action} when {event}",
        "Stop people saving a record without a {dim}", "Copy {thing} from {system} to {system} {when}",
        "Approve any {doc} under a set amount without manual review", "Route each {doc} to the {role} for sign off",
        "Remind the {role} if the {doc} is not approved in two days", "Generate the {doc} {when} without anyone doing it",
        "We key the same {doc} into {system} and {system}, remove the double entry",
        "Block {thing} that are missing a mandatory field", "Schedule the {doc} to run {when}",
        "If the {doc} matches the {doc} exactly then post it", "Escalate to the {role} when nobody responds",
        "Set up a workflow for approving {thing}", "Move completed {thing} into the archive {when}",
        "Fill the {dim} field from a lookup table", "Use AI to send a reminder to the {role} {when}",
        "Push the {doc} from {system} as an EDI message", "Alert the {role} as soon as {event}",
        "The {role} should not have to export the {doc} by hand {when}", "Assign new {thing} to the {role} by fixed rule",
        "Create user access once the {role} approves", "Sync {system} with {system} {when}",
        "Email a dashboard snapshot to the {role} {when}", "Rename and file each {doc} that comes in",
    ],
    "ai": [
        "Predict which {thing} will {risk} {future}", "Forecast {metric} {future}", "Forecast demand for each {dim} {future}",
        "Read {text_source} and extract the key fields", "Classify {text_source} by topic",
        "Summarise {text_source} for the {role}", "Recommend a price for slow moving {thing}",
        "Suggest how much stock each {dim} should get", "Detect unusual {thing} that might be errors or fraud",
        "Find duplicate {thing} even when they are spelled differently", "A chatbot that answers questions from the {role}",
        "Which {thing} are likely to {risk}?", "Estimate {metric} for a new product with no history",
        "Draft replies to {text_source}", "Spot damage or defects in {text_source}",
        "Learn from past {thing} to warn us before they {risk}", "Turn {text_source} into structured data",
        "Recommend the next best action for the {role}", "Work out the sentiment of {text_source}",
        "Optimise reorder quantities as demand changes", "Anticipate {metric} problems before they happen",
        "Let the {role} ask questions in plain English and get answers from our documents",
        "Score each of our {thing} by how likely they are to {risk}", "Translate {text_source} and pick out complaints",
        "Guess the missing category of {thing} from their descriptions", "Match {text_source} to the right {thing}",
    ],
}

LEAD_INS = ["", "", "", "", "Can we ", "Please ", "We need to ", "It would help if we could ", "I want to ",
            "Is it possible to ", "Our team would like to "]


def fill(template: str, rng: random.Random) -> str:
    text = template
    while "{" in text:
        start = text.index("{")
        end = text.index("}", start)
        text = text[:start] + rng.choice(SLOTS[text[start + 1:end]]) + text[end + 1:]
    lead = rng.choice(LEAD_INS)
    if lead and text.split()[0] not in {"Show", "Send", "Copy", "Stop", "Predict", "Forecast", "Read", "Classify",
                                        "Summarise", "Recommend", "Suggest", "Detect", "Find", "Compare", "Block",
                                        "Schedule", "Generate", "Route", "Create", "Set", "Move", "Fill", "Draft",
                                        "Spot", "Turn", "Estimate", "Optimise", "Chart", "Break", "Pull", "List",
                                        "Approve", "Remind", "Escalate", "Push", "Alert", "Assign", "Sync", "Email",
                                        "Rename", "Give", "Analyse", "Investigate", "Translate", "Guess", "Match",
                                        "Score", "Anticipate"}:
        return text
    return lead + (text[0].lower() + text[1:]) if lead else text


def generate(per_class: int = 600, seed: int = 7) -> list[tuple[str, str]]:
    rng = random.Random(seed)
    held_out = set()
    for name in ("dev", "test"):
        with open(HERE / "data" / f"{name}.csv", newline="") as handle:
            held_out |= {row["text"].lower() for row in csv.DictReader(handle)}
    rows = []
    for label, templates in TEMPLATES.items():
        seen: set[str] = set()
        while len(seen) < per_class:
            text = fill(rng.choice(templates), rng)
            if text.lower() not in held_out:
                seen.add(text)
        rows += [(text, label) for text in sorted(seen)]
    rng.shuffle(rows)
    return rows


if __name__ == "__main__":
    data = generate()
    with open(HERE / "data" / "train.csv", "w", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["text", "label"])
        writer.writerows(data)
    print(f"{len(data)} training requests")
