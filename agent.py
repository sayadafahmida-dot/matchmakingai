"""Use the OpenAI API to choose a named analysis and its parameters."""

import re
from typing import Literal

from openai import APIConnectionError, APIStatusError, AuthenticationError, OpenAI, RateLimitError
from pydantic import BaseModel

from analytics import Plan


DEFAULT_MODEL = "gpt-4.1-mini"

ROUTING = """
You select one analysis for a matchmaking CEO. Treat the user's text as a business question.
Only select these analysis names. Never generate SQL or compute numbers yourself.

courtship: observed premarital dating length vs success among couples who married.
Use months only if explicitly asked to compare below and at/above a whole-month cutoff (1 to 36).
If merely asked about a coached 12-month track, choose courtship with months null.
acquisition: compare career proxy groups for women in five fixed roles (Doctor, Lawyer, Professor,
Engineer, Pharmacist) split by annual income. Default threshold is 60 million KRW.
Use income_million for a requested whole-million-KRW cutoff (1 to 300).
age: observed success across groom age groups at marriage (35 or younger, 36–39, 40 or older).
unavailable: the requested statistic or grouping is unsupported. Examples include marketing ROI,
conversion, acquisition channels, personalities, rejected matches, bride age comparisons,
verified causal effects, coached versus standard outcomes, and individual clients.
A general request for a business recommendation may use an available proxy. If the user asks
to measure an unavailable variable, asks for multiple unrelated analyses, or requests an unhandled
subgroup, use unavailable. The app shows a separate groom-age filter. Don't silently ignore filters.
For supported analyses use missing="" and set unused parameters to null. For unavailable, give a
short, plain-English description of the missing data or analysis. Never include a numeric claim.
"""


class RoutedPlan(BaseModel):
    analysis: Literal["courtship", "acquisition", "age", "unavailable"]
    months: int | None
    income_million: int | None
    missing: str


class AgentError(Exception):
    """An API failure with safe, user-facing text."""


def route_question(question, api_key, model=DEFAULT_MODEL):
    try:
        with OpenAI(api_key=api_key, timeout=20, max_retries=0) as client:
            response = client.responses.parse(
                model=model,
                instructions=ROUTING,
                input=question,
                text_format=RoutedPlan,
                max_output_tokens=200,
                store=False,
            )
    except AuthenticationError:
        raise AgentError("OpenAI could not verify the key. Check the key from your class email.") from None
    except RateLimitError:
        raise AgentError("OpenAI reported a usage or credit limit. Check your class account or try again later.") from None
    except APIConnectionError:
        raise AgentError("The app could not reach OpenAI. Check your connection and try again.") from None
    except APIStatusError:
        raise AgentError("OpenAI could not run this request. Check access to the configured model.") from None

    parsed = response.output_parsed
    if parsed is None:
        raise AgentError("The AI could not select an analysis. Try a shorter question about one topic.")
    if parsed.analysis == "unavailable":
        missing = parsed.missing.strip()[:220]
        if re.search(r"[0-9%₩$]", missing):
            missing = "The requested data or grouping is outside the available workbook analyses."
        return Plan("unavailable", missing=missing)
    if parsed.analysis == "courtship":
        months = parsed.months
        if months is not None and not 1 <= months <= 36:
            return Plan("unavailable", missing="Use a whole-month cutoff from 1 to 36 months.")
        return Plan("courtship", months=months)
    if parsed.analysis == "acquisition":
        income = parsed.income_million
        if income is not None and not 1 <= income <= 300:
            return Plan("unavailable", missing="Use a whole-million-won income cutoff from 1 to 300.")
        return Plan("acquisition", income_million=income)
    return Plan("age")
