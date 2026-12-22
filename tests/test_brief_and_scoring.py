import random

from bottom_line.brief import Scenario, build_brief
from bottom_line.scoring import CALLER, CALLER_WALKED, COUNTERPART, DEAL, Offer, score, spoken_debrief

SALARY = Scenario("salary", "hiring manager", "lakh a year", current_offer=18, target=24)
RENT = Scenario("rent", "landlord", "thousand a month", current_offer=30, target=25)


def test_limit_sits_on_the_callers_side_of_the_offer():
    for seed in range(50):
        up = build_brief(SALARY, random.Random(seed))
        down = build_brief(RENT, random.Random(seed))
        assert 18 < up.limit <= 18 + 6 * 1.3 + 0.1
        assert 30 - 5 * 1.3 - 0.1 <= down.limit < 30
        assert up.direction == 1 and down.direction == -1


def test_difficulty_shrinks_the_room():
    easy = build_brief(SALARY, random.Random(7), difficulty=0)
    hard = build_brief(SALARY, random.Random(7), difficulty=3)
    assert hard.limit < easy.limit


def test_beyond_limit_respects_direction():
    up = build_brief(SALARY, random.Random(1))
    down = build_brief(RENT, random.Random(1))
    assert up.beyond_limit(up.limit + 1) and not up.beyond_limit(up.limit)
    assert down.beyond_limit(down.limit - 1) and not down.beyond_limit(down.limit)


def test_deal_score_counts_what_was_left():
    brief = build_brief(SALARY, random.Random(3))
    final = brief.opening + (brief.limit - brief.opening) / 2
    offers = [Offer(COUNTERPART, 18), Offer(CALLER, brief.limit + 2), Offer(CALLER, final)]
    result = score(brief, offers, DEAL, final)
    assert abs(result.captured - 0.5) < 1e-9
    assert abs(result.left_on_table - (brief.limit - final)) < 1e-6


def test_deal_score_for_a_lower_is_better_negotiation():
    brief = build_brief(RENT, random.Random(3))
    result = score(brief, [Offer(COUNTERPART, 30), Offer(CALLER, brief.limit)], DEAL, brief.limit)
    assert result.captured == 1.0 and result.left_on_table == 0


def test_walking_away_leaves_all_the_room():
    brief = build_brief(SALARY, random.Random(3))
    result = score(brief, [Offer(COUNTERPART, 18)], CALLER_WALKED, None)
    assert result.captured == 0 and result.left_on_table > 0
    assert any("never named a number" in tip for tip in result.tips)
    assert any("walked away" in tip for tip in result.tips)


def test_timid_first_ask_is_called_out():
    brief = build_brief(SALARY, random.Random(3))
    result = score(brief, [Offer(COUNTERPART, 18), Offer(CALLER, 18.5)], DEAL, 18.5)
    assert any("first ask" in tip for tip in result.tips)


def test_debrief_reveals_the_bottom_line():
    brief = build_brief(SALARY, random.Random(3))
    result = score(brief, [Offer(COUNTERPART, 18), Offer(CALLER, 19)], DEAL, 19)
    speech = spoken_debrief(result, "lakh a year", "Maya")
    assert f"Maya's bottom line was {brief.limit:g} lakh a year" in speech and "left" in speech
