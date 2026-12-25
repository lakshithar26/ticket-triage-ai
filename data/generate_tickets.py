"""Generate fully synthetic support tickets. No real customer data is used.

Priority follows an urgency x impact matrix, then a small share of labels is
changed at random to mimic disagreement between human agents.
"""
import argparse
import csv
import random

# (phrase, urgency 0-2)
ISSUES = [
    ("the application is completely down", 2), ("nobody can log in", 2),
    ("we are losing data when we save", 2), ("payments are failing at checkout", 2),
    ("the service returns error 500 on every request", 2),
    ("we suspect unauthorised access to our workspace", 2),
    ("reports are loading very slowly", 1), ("the export to CSV fails sometimes", 1),
    ("email notifications arrive late", 1), ("search returns incomplete results", 1),
    ("the calendar sync keeps disconnecting", 1), ("our invoice shows the wrong plan", 1),
    ("the button colour looks wrong in dark mode", 0), ("there is a typo on the settings page", 0),
    ("I would like to request a new chart type", 0), ("I need help changing my profile picture", 0),
    ("the documentation link is outdated", 0), ("I have a question about keyboard shortcuts", 0),
]
# (phrase, impact 0-2)
IMPACTS = [
    ("All of our staff are blocked", 2), ("This affects every customer we serve", 2),
    ("Production is stopped across all sites", 2), ("Our whole company cannot work", 2),
    ("One team is affected", 1), ("A few colleagues see the same thing", 1),
    ("Our finance department is delayed", 1), ("Several users have reported it", 1),
    ("Only I am affected", 0), ("We have a workaround", 0),
    ("It is not urgent", 0), ("It is a minor annoyance", 0),
]
PRODUCTS = ["Billing", "Reports", "Mobile App", "Admin Portal", "Integrations", "Dashboard"]
OPENERS = ["Hello,", "Hi team,", "Good morning,", "Dear support,", "Hi,"]
WHEN = ["since this morning", "since the last update", "since yesterday", "for about an hour", "this week"]
CLOSERS = ["Please advise.", "Thanks.", "Can you look into it?", "Let me know what you need.", "Kind regards."]
SUBJECTS = ["Problem with {p}", "{p} question", "Help needed with {p}", "{p} issue", "Regarding {p}"]
LABELS = ["low", "medium", "high"]


def priority(urgency, impact):
    score = urgency + impact
    return "high" if score >= 3 else "medium" if score == 2 else "low"


def generate(rows, noise, seed):
    rng = random.Random(seed)
    for i in range(rows):
        issue, urgency = rng.choice(ISSUES)
        impact_text, impact = rng.choice(IMPACTS)
        label = priority(urgency, impact)
        if rng.random() < noise:
            # Agents mostly disagree by one level, so low and high are not swapped directly.
            label = rng.choice(["low", "high"]) if label == "medium" else "medium"
        product = rng.choice(PRODUCTS)
        yield {
            "ticket_id": f"TCK-{i + 1:05d}",
            "subject": rng.choice(SUBJECTS).format(p=product),
            "body": f"{rng.choice(OPENERS)} in {product}, {issue} {rng.choice(WHEN)}. "
                    f"{impact_text}. {rng.choice(CLOSERS)}",
            "priority": label,
        }


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--rows", type=int, default=2400)
    p.add_argument("--noise", type=float, default=0.05)
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--out", default="data/tickets.csv")
    a = p.parse_args()
    with open(a.out, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, ["ticket_id", "subject", "body", "priority"])
        w.writeheader()
        w.writerows(generate(a.rows, a.noise, a.seed))
    print(f"Wrote {a.rows} synthetic tickets to {a.out}")
