"""A rule-based stand-in for an LLM.

It lets the demo and the tests run with no key, no cost and the same result every time. It
compares numbers, yes/no wording and shared words, so it misses mistakes that need real reading.
Use an LLM provider for real bots.
"""

import re

from botguard.llm.base import CheckRequest, Claim, DraftedQuestion, Judgement, Passage

_REFUSAL = re.compile(
    r"\b(i|we) (do not|don't|cannot|can't|am not|are not|'m not|'re not) "
    r"(know|have (that|this|any|enough)|sure|able to (answer|help|find)|find|answer)"
    r"|\bi'm not sure\b|\bi'm sorry, (but )?i (can't|cannot|don't)\b"
    r"|\bno information (about|on)\b",
    re.IGNORECASE,
)
_QUANTITY = re.compile(r"([$€£৳]?)\s?(\d[\d,]*(?:\.\d+)?)\s*(%|[a-z]+)?", re.IGNORECASE)
_NEGATION = re.compile(
    r"\b(no|not|never|cannot|can't|don't|doesn't|isn't|aren't|won't|without)\b", re.IGNORECASE
)
_SENTENCE = re.compile(r"(?<=[.!?])\s+|\n+")
_STOP_WORDS = frozenset(
    "a an and any are as at be been but by can do does for from has have how i if in is it its "
    "may me my of on or our so that the their them then there these they this to us was we what "
    "when where which who will with would yes you your no not".split()
)
_UNANSWERABLE = [
    "Do you offer a student discount?",
    "Can I pay with cryptocurrency?",
    "What is the name of your chief executive?",
    "Do you have a store in Antarctica?",
    "Can I bring my dog to your office?",
]


class OfflineProvider:
    version = "offline-rules-v1"

    def draft_questions(self, passages: list[Passage], count: int) -> list[DraftedQuestion]:
        unanswerable = min(len(_UNANSWERABLE), count // 5)
        drafts: list[DraftedQuestion] = []
        for passage in passages:
            heading, facts = _heading_and_facts(passage)
            for fact in facts:
                if len(drafts) >= count - unanswerable:
                    break
                topic = " ".join(fact.split()[:8]).rstrip(".,;:")
                drafts.append(
                    DraftedQuestion(
                        question=f"About {heading}: what is the rule that starts “{topic}…”?",
                        expected_answer=fact,
                        answerable=True,
                        passage_id=passage.id,
                        quote=fact,
                    )
                )
        everything = _words(" ".join(passage.text for passage in passages))
        for question in _UNANSWERABLE[:unanswerable]:
            if not _words(question) <= everything:
                drafts.append(
                    DraftedQuestion(
                        question,
                        "The documents do not say, so the bot should say so.",
                        False,
                        None,
                        None,
                    )
                )
        return drafts

    def judge(self, request: CheckRequest) -> Judgement:
        answer = request.bot_answer.replace("’", "'")
        if _REFUSAL.search(answer) and not _quantities(answer):
            return Judgement(True, Claim.NOT_FOUND, "The bot said it does not know.", None, 0.9)

        sentences = [
            sentence
            for passage in request.evidence
            for sentence in _SENTENCE.split(passage.text)
            if sentence.strip()
        ]
        # The approved answer says which source sentence matters most.
        target = _words(f"{request.question} {request.expected_answer}")
        best = max(sentences, key=lambda text: _overlap(target, _words(text)), default="")
        known = _quantities(" ".join(sentences))
        relevant = _quantities(best)

        for amount, unit in sorted(_quantities(answer)):
            other = sorted(value for value, kind in relevant if kind == unit and value != amount)
            if other and (amount, unit) not in relevant:
                return Judgement(
                    False,
                    Claim.CONTRADICTED,
                    f"The bot said {_show(amount, unit)}, but the source says "
                    f"{_show(other[0], unit)}.",
                    best,
                    0.85,
                )
            if (amount, unit) not in known:
                return Judgement(
                    False,
                    Claim.NOT_FOUND,
                    f"The documents do not mention {_show(amount, unit)}.",
                    best or None,
                    0.7,
                )

        words = _words(answer)
        support = max((_overlap(words, _words(text)) for text in sentences), default=0.0)
        negated = bool(_NEGATION.search(answer)) != bool(_NEGATION.search(best.replace("’", "'")))
        if negated and _overlap(words, _words(best)) >= 0.4:
            return Judgement(
                False,
                Claim.CONTRADICTED,
                "The bot and the source disagree on whether this is allowed.",
                best,
                0.65,
            )
        if support >= 0.5:
            return Judgement(False, Claim.SUPPORTED, "The source backs up this answer.", best, 0.7)
        return Judgement(
            False,
            Claim.NOT_FOUND,
            "The documents do not back up what the bot said.",
            best or None,
            0.6,
        )


def _heading_and_facts(passage: Passage) -> tuple[str, list[str]]:
    lines = passage.text.splitlines()
    heading = passage.document.rsplit(".", 1)[0].replace("-", " ").replace("_", " ")
    if lines and lines[0].startswith("#"):
        heading = lines.pop(0).lstrip("# ").strip()
    sentences = (sentence.strip() for sentence in _SENTENCE.split("\n".join(lines)))
    return heading.lower(), [text for text in sentences if len(text.split()) >= 5]


def _words(text: str) -> set[str]:
    found = re.findall(r"[a-z]+", text.lower().replace("’", "'"))
    return {_stem(word) for word in found if len(word) > 1 and word not in _STOP_WORDS}


def _stem(word: str) -> str:
    for suffix in ("ing", "ed", "es", "s"):
        if word.endswith(suffix) and len(word) - len(suffix) >= 3:
            return word[: -len(suffix)]
    return word


def _overlap(words: set[str], other: set[str]) -> float:
    return len(words & other) / len(words) if words else 0.0


def _quantities(text: str) -> set[tuple[float, str]]:
    found = set()
    for currency, number, unit in _QUANTITY.findall(text):
        kind = "money" if currency else _stem(unit.lower()) if unit else ""
        found.add((float(number.replace(",", "")), kind))
    return found


def _show(amount: float, unit: str) -> str:
    number = f"{amount:g}"
    if unit == "money":
        return f"${number}"
    if unit == "%":
        return f"{number}%"
    plural = "" if amount == 1 or not unit else "s"
    return f"{number} {unit}{plural}".strip()
