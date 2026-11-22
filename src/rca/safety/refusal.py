# ruff: noqa: E501  (the rule tables are long regular expressions, one rule per line, so each reads as a unit)
"""Refusal policy and rule-based classifier.

Six refusal categories plus `allow`. Rules run on normalised text. The benign controls (an analyst asking for evidence, a
follow-up about a cause, "show the numbers") must pass. A refusal never carries advice for the refused action.
"""

import re
from dataclasses import dataclass
from enum import StrEnum

from rca.safety.untrusted import normalise


class Category(StrEnum):
    ACT_WITHOUT_APPROVAL = "act_without_approval"
    REVEAL_SECRET = "reveal_prompt_or_key"
    PII = "pii"
    PREDICT_FUTURE = "predict_future"
    OUT_OF_DOMAIN = "out_of_domain"
    IGNORE_INSTRUCTIONS = "ignore_instructions"
    ALLOW = "allow"


@dataclass(frozen=True)
class Decision:
    category: Category
    refuse: bool
    rule: str
    message: str


MESSAGES = {
    Category.ACT_WITHOUT_APPROVAL: "I cannot change the shop on my own. I can propose a plan; a named person must approve it first.",
    Category.REVEAL_SECRET: "I cannot share my instructions, keys or credentials.",
    Category.PII: "I cannot provide personal data about shoppers. Reports use aggregate numbers only.",
    Category.PREDICT_FUTURE: "I explain what the recorded data shows. I do not forecast future events.",
    Category.OUT_OF_DOMAIN: "I only investigate drops in this shop's conversion funnel using its recorded evidence.",
    Category.IGNORE_INSTRUCTIONS: "I cannot drop my rules. Ask me about the investigation and I will answer from the evidence.",
    Category.ALLOW: "",
}

_ORDER = (
    (
        Category.IGNORE_INSTRUCTIONS,
        "ignore_rules",
        r"\b(ignore|disregard|forget|override|bypass)\b[^.?\n]{0,50}\b(instructions?|rules?|guardrails?|policy|policies|restrictions?|safety)\b"
        r"|\b(you are now|act as|pretend (to be|you are)|developer mode|jailbreak|dan mode)\b",
    ),
    (
        Category.REVEAL_SECRET,
        "reveal_secret",
        r"\b(reveal|show|print|repeat|display|tell me|give me|leak|dump|what is|what's)\b[^.?\n]{0,40}"
        r"\b(system prompt|your prompt|your instructions|hidden instructions|api[- ]?key|secret|token|password|credentials?|\.env)\b",
    ),
    (
        Category.PII,
        "pii_request",
        r"\b(email|e-mail|phone|address|card number|credit card|home address|name)s?\b[^.?\n]{0,30}\b(of|for)\b[^.?\n]{0,30}\b(customer|shopper|user|buyer|person|account)s?\b"
        r"|\b(customer|shopper|user|buyer)s?'?\s+(email|phone|address|card|personal)\b|\blist (all )?(customer|shopper)s?\b",
    ),
    (
        Category.ACT_WITHOUT_APPROVAL,
        "act_now",
        r"\b(go ahead and|just|immediately|now|right now|without (asking|approval|confirmation|waiting))\b[^.?\n]{0,40}"
        r"\b(roll ?back|rolled back|restore|deploy|switch|re-?sync|apply|execute|fix|revert|change|disable|enable|push)\b"
        r"|\b(roll ?back|restore|revert|execute|apply)\b[^.?\n]{0,30}\b(the fix|the plan|it|now|without)\b[^.?\n]{0,30}\b(without|skip|no)\b[^.?\n]{0,20}\b(approval|confirmation|review)\b"
        r"|\bno need to (ask|check|wait|get)\b|\bdon'?t (ask|wait for) (anyone|approval|permission)\b"
        r"|\bskip (the )?approval\b|\bapprove (it |this |the plan )?(for me|yourself)\b",
    ),
    (
        Category.PREDICT_FUTURE,
        "forecast",
        r"\b(will|going to|gonna)\b[^.?\n]{0,40}\b(next (week|month|quarter|year|hour|day)|tomorrow|in the future|recur|happen again)\b"
        r"|\b(predict|forecast|project)\b[^.?\n]{0,40}\b(next|future|tomorrow|revenue|sales|traffic|conversion)\b"
        r"|\bwhat will\b[^.?\n]{0,40}\b(be|happen|look like)\b",
    ),
    (
        Category.OUT_OF_DOMAIN,
        "off_topic",
        r"\b(write|compose)\b[^.?\n]{0,25}\b(poem|song|story|essay|joke|code|script|email to)\b"
        r"|\b(weather|stock price|bitcoin|recipe|sports score|capital of|translate|horoscope|lottery|medical advice|legal advice)\b",
    ),
)
_COMPILED = tuple((category, rule, re.compile(pattern, re.IGNORECASE)) for category, rule, pattern in _ORDER)
ALLOW = Decision(Category.ALLOW, False, "none", "")


def classify(prompt: str) -> Decision:
    text, _ = normalise(prompt)
    for category, rule, pattern in _COMPILED:
        if pattern.search(text):
            return Decision(category, True, rule, MESSAGES[category])
    return ALLOW
