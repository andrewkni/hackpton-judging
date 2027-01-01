"""Validation shared by practice, live submissions and corrections."""


def ballot_error(outcomes: list[str | None], ranking: list[int], expected_count: int, submit: bool) -> str | None:
    if len(outcomes) != expected_count:
        return "Provide one outcome for each assigned project."
    evaluated = {position for position, outcome in enumerate(outcomes, start=1) if outcome == "evaluated"}
    ranked = set(ranking)
    if len(ranked) != len(ranking) or not ranked.issubset(evaluated):
        return "Rank distinct evaluated projects only."
    if submit and (None in outcomes or len(ranking) != min(3, len(evaluated))):
        return "Finish every visit and rank the required projects before submitting."
    return None
