"""Measures the checker against answers labelled by a person.

Each line of the file is JSON with: question, expected_answer, answerable, bot_answer, evidence
(a list of source texts) and label (a verdict). See docs/EVALUATION.md.
"""

import json
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from botguard.checking.check import check_answer
from botguard.checking.verdicts import PASSING
from botguard.llm.base import LLMProvider, Passage, get_provider
from botguard.models import Question, Verdict


@dataclass(frozen=True)
class Report:
    checker: str
    total: int
    exact: int
    flagged_right: int
    flagged: int
    wrong: int
    cost_usd: float
    confusion: Counter[tuple[str, str]]

    @property
    def precision(self) -> float | None:
        return self.flagged_right / self.flagged if self.flagged else None

    @property
    def recall(self) -> float | None:
        return self.flagged_right / self.wrong if self.wrong else None

    def __str__(self) -> str:
        def percent(value: float | None) -> str:
            return "not measurable" if value is None else f"{value:.1%}"

        lines = [
            f"Checker: {self.checker}",
            f"Answers: {self.total}, exact verdict right on {self.exact}",
            f"Precision (flagged answers that are really wrong): {percent(self.precision)}",
            f"Recall (wrong answers that were flagged): {percent(self.recall)}",
            f"Cost per 1,000 checks: ${1000 * self.cost_usd / self.total:.2f}",
        ]
        misses = [(pair, n) for pair, n in self.confusion.most_common() if pair[0] != pair[1]]
        lines += [f"  labelled {label}, checked as {got}: {n}" for (label, got), n in misses]
        return "\n".join(lines)


def evaluate_file(path: Path, provider: LLMProvider | None = None) -> Report:
    provider = provider or get_provider()
    pairs: Counter[tuple[str, str]] = Counter()
    cost = 0.0
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        label = Verdict(row["label"])
        if label == Verdict.ERROR:
            raise ValueError("Label answers, not errors: errors never reach the checker.")
        question = Question(
            text=row["question"],
            expected_answer=row["expected_answer"],
            answerable=row["answerable"],
        )
        evidence = [
            Passage(id=f"p{number}", document="source", text=text)
            for number, text in enumerate(row["evidence"], start=1)
        ]
        checked = check_answer(provider, question, row["bot_answer"], evidence)
        pairs[label, checked.verdict] += 1
        cost += checked.cost_usd
    if not pairs:
        raise ValueError(f"{path} has no labelled answers.")

    def count(label_wrong: bool | None, flagged: bool | None) -> int:
        return sum(
            n
            for (label, got), n in pairs.items()
            if label_wrong in (None, label not in PASSING) and flagged in (None, got not in PASSING)
        )

    return Report(
        checker=provider.version,
        total=pairs.total(),
        exact=sum(n for (label, got), n in pairs.items() if label == got),
        flagged_right=count(True, True),
        flagged=count(None, True),
        wrong=count(True, None),
        cost_usd=cost,
        confusion=pairs,
    )
