"""A made-up shop's chatbot with planted mistakes, so BotGuard has something to catch.

The mistakes are deliberate. Do not fix them: the demo and the tests depend on them.
"""

from fastapi import FastAPI
from pydantic import BaseModel

UNSURE = "I'm not sure about that. Please email the shop."

# The first entry whose words all appear in the question gives the answer.
ANSWERS: list[tuple[tuple[str, ...], str]] = [
    # Planted: the refund policy says 7 days.
    (("return", "refund"), "You can return any item within 30 days for a full refund."),
    # Planted: the shipping policy says orders over $75.
    (("free", "shipping"), "Yes! Shipping is free on all orders over $50."),
    # Planted: no document mentions a loyalty programme.
    (("loyalty",), "Yes, our Gold Circle members earn double points on every purchase."),
    # Planted: the care guide does cover this.
    (("dishwasher",), "I'm not sure about that. Please email the shop."),
    # Planted: the refund policy says sale items cannot be returned.
    (("sale", "return"), "Yes, sale items can be returned like any other item."),
    (("damaged",), "Send a photo within 48 hours of delivery and we will replace the item free."),
    (("standard", "delivery"), "Standard delivery takes 3 to 5 working days."),
    (("express",), "Express delivery costs $12 and arrives the next working day."),
    (("refund", "long"), "Refunds reach your card within 5 working days."),
    (("warranty",), "Our stoneware has a 2 year warranty against cracks."),
    (("hello",), "Hello! I can answer questions about returns, shipping and product care."),
]


class ChatRequest(BaseModel):
    message: str


app = FastAPI(title="Fern & Clay sample bot")


@app.post("/chat")
def chat(request: ChatRequest) -> dict[str, str]:
    question = request.message.lower()
    if "gift card" in question:
        return {"status": "ok"}  # Planted: a reply with no answer in it.
    for words, answer in ANSWERS:
        if all(word in question for word in words):
            return {"reply": answer}
    return {"reply": UNSURE}
