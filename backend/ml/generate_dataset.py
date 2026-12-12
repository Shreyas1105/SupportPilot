"""Generate the expanded labelled ticket set from ml/scenarios.py.

    python -m ml.generate_dataset

Output: ml/data/tickets_expanded.csv  (subject, description, category, scenario_id, split)

Every row is SYNTHETIC: composed from hand-written scenarios plus random openers, context, impact statements, closers
and typos. It is useful for training and for relative comparisons, but it is not real user data. The split is made
BY SCENARIO: the 'test' rows come from problems the model never sees in training.
"""
from __future__ import annotations

import random
import re
from pathlib import Path

import pandas as pd

from ml.scenarios import SCENARIOS

OUT = Path(__file__).resolve().parent / "data" / "tickets_expanded.csv"
TRAIN_PER_SCENARIO, TEST_PER_SCENARIO, TEST_SCENARIOS_PER_CATEGORY = 70, 30, 3

OPENERS = ["", "", "", "Hi team,", "Hello,", "Hi IT,", "Good morning,", "Hi support,", "Hey,", "Dear IT support,", "Please help:", "Urgent:", "Quick question:", "Hope you can help.", "Hi, "]
CONTEXT = ["It started this morning.", "This began yesterday afternoon.", "It has been like this for two days.", "I am working from home today.", "I'm in the Pune office.", "I am at my desk on the third floor.",
           "I already restarted my computer.", "I tried restarting but it did not help.", "Nothing changed on my side as far as I know.", "It worked fine last week.", "A colleague has the same problem.", "Only I seem to be affected.",
           "I am using a company laptop.", "I'm on a Windows 11 machine.", "I use a MacBook.", "This happens only sometimes.", "It happens every time.", "I have a deadline today.", "I'm in a client meeting in an hour.",
           "This happened right after the weekend.", "I noticed it after the latest update.", "Error code 0x80070005 appeared once.", "There is no error message.", "", "", ""]
IMPACT = ["This is blocking my work.", "I cannot do my job until this is fixed.", "It is annoying but not urgent.", "Please advise.", "Our whole team is affected.", "It is quite urgent.", "No rush, but it needs fixing.",
          "I can work around it for now.", "My manager is waiting on this.", "", "", "", ""]
CLOSERS = ["Thanks.", "Thank you in advance.", "Thanks for your help.", "Regards, Alex", "Please let me know.", "Many thanks.", "BR, Sam", "Cheers", "", "", "", "", ""]
SUBJECT_PREFIX = ["", "", "", "", "", "Urgent: ", "Issue: ", "Help: ", "RE: ", "Ticket - ", "Problem with: "]


def typo(text: str, rng: random.Random) -> str:
    words = text.split(" ")
    for _ in range(rng.choice([1, 1, 2])):
        idx = [i for i, w in enumerate(words) if len(w) > 4 and w.isalpha()]
        if not idx:
            break
        i = rng.choice(idx)
        w, j = words[i], rng.randrange(1, len(words[i]) - 2)
        words[i] = w[:j] + w[j + 1] + w[j] + w[j + 2:]  # swap two neighbouring letters
    return " ".join(words)


def make_row(subjects: list[str], descs: list[str], rng: random.Random) -> tuple[str, str]:
    subject = rng.choice(SUBJECT_PREFIX) + rng.choice(subjects)
    parts = [rng.choice(OPENERS)]
    core = rng.sample(descs, k=rng.choice([1, 1, 2]))
    parts += core
    parts += [rng.choice(CONTEXT) for _ in range(rng.choice([0, 1, 1, 2]))]
    parts += [rng.choice(IMPACT), rng.choice(CLOSERS)]
    desc = re.sub(r"\s+", " ", " ".join(p for p in parts if p)).strip()
    if rng.random() < 0.15:
        desc = desc.lower()
    if rng.random() < 0.10:
        desc = typo(desc, rng)
    if rng.random() < 0.05:
        subject = subject.upper()
    if rng.random() < 0.08:
        subject = typo(subject, rng)
    if len(desc) < 12:  # keep within the API's minimum description length
        desc = (desc + " " + subject)[:200]
    return subject.strip(), desc


def main() -> pd.DataFrame:
    rng = random.Random(2026)
    rows = []
    for cat, scenarios in SCENARIOS.items():
        order = list(range(len(scenarios)))
        rng.shuffle(order)
        test_ids = set(order[:TEST_SCENARIOS_PER_CATEGORY])
        for sid, (subjects, descs) in enumerate(scenarios):
            split = "test" if sid in test_ids else "train"
            for _ in range(TEST_PER_SCENARIO if split == "test" else TRAIN_PER_SCENARIO):
                s, d = make_row(subjects, descs, rng)
                rows.append((s, d, cat, f"{cat}-{sid}", split))
    df = pd.DataFrame(rows, columns=["subject", "description", "category", "scenario_id", "split"]).drop_duplicates(["subject", "description"])
    OUT.parent.mkdir(exist_ok=True)
    df.to_csv(OUT, index=False)
    print(f"{len(df)} synthetic tickets -> {OUT}\n{df.groupby(['split', 'category']).size().unstack(0).to_string()}")
    return df


if __name__ == "__main__":
    main()
