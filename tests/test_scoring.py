"""Unit tests for scoring rules and tie resolutions."""

import pytest
from src.domain.scoring import (
    calculate_points_for_ranks,
    check_table_result_inconsistencies,
    compute_ranks_from_scores,
    build_table_placements,
    get_base_points,
)


def test_base_points():
    assert get_base_points(4) == [5.0, 3.0, 2.0, 1.0]
    assert get_base_points(3) == [5.0, 3.0, 1.0]
    with pytest.raises(ValueError):
        get_base_points(5)


def test_4_player_no_ties():
    ranks = {10: 1, 20: 2, 30: 3, 40: 4}
    pts = calculate_points_for_ranks(4, ranks)
    assert pts[10] == 5.0
    assert pts[20] == 3.0
    assert pts[30] == 2.0
    assert pts[40] == 1.0


def test_4_player_tie_for_first():
    # 2 players tie for 1st place -> split (5 + 3) / 2 = 4.0
    ranks = {10: 1, 20: 1, 30: 3, 40: 4}
    pts = calculate_points_for_ranks(4, ranks)
    assert pts[10] == 4.0
    assert pts[20] == 4.0
    assert pts[30] == 2.0
    assert pts[40] == 1.0


def test_4_player_tie_for_second():
    # 2 players tie for 2nd place -> split (3 + 2) / 2 = 2.5
    ranks = {10: 1, 20: 2, 30: 2, 40: 4}
    pts = calculate_points_for_ranks(4, ranks)
    assert pts[10] == 5.0
    assert pts[20] == 2.5
    assert pts[30] == 2.5
    assert pts[40] == 1.0


def test_4_player_3_way_tie_for_second():
    # 3 players tie for 2nd place -> split (3 + 2 + 1) / 3 = 2.0
    ranks = {10: 1, 20: 2, 30: 2, 40: 2}
    pts = calculate_points_for_ranks(4, ranks)
    assert pts[10] == 5.0
    assert pts[20] == 2.0
    assert pts[30] == 2.0
    assert pts[40] == 2.0


def test_4_player_4_way_tie():
    # 4 players tie for 1st place -> (5 + 3 + 2 + 1) / 4 = 2.75
    ranks = {10: 1, 20: 1, 30: 1, 40: 1}
    pts = calculate_points_for_ranks(4, ranks)
    assert pts[10] == 2.75
    assert pts[20] == 2.75
    assert pts[30] == 2.75
    assert pts[40] == 2.75


def test_3_player_no_ties():
    ranks = {10: 1, 20: 2, 30: 3}
    pts = calculate_points_for_ranks(3, ranks)
    assert pts[10] == 5.0
    assert pts[20] == 3.0
    assert pts[30] == 1.0


def test_3_player_tie_for_first():
    # 2 players tie for 1st -> (5 + 3) / 2 = 4.0
    ranks = {10: 1, 20: 1, 30: 3}
    pts = calculate_points_for_ranks(3, ranks)
    assert pts[10] == 4.0
    assert pts[20] == 4.0
    assert pts[30] == 1.0


def test_3_player_tie_for_second():
    # 2 players tie for 2nd -> (3 + 1) / 2 = 2.0
    ranks = {10: 1, 20: 2, 30: 2}
    pts = calculate_points_for_ranks(3, ranks)
    assert pts[10] == 5.0
    assert pts[20] == 2.0
    assert pts[30] == 2.0


def test_3_player_3_way_tie():
    # 3 players tie for 1st -> (5 + 3 + 1) / 3 = 3.0
    ranks = {10: 1, 20: 1, 30: 1}
    pts = calculate_points_for_ranks(3, ranks)
    assert pts[10] == 3.0
    assert pts[20] == 3.0
    assert pts[30] == 3.0


def test_compute_ranks_from_scores():
    scores = {1: 100, 2: 120, 3: 100, 4: 50}
    ranks = compute_ranks_from_scores(scores)
    assert ranks[2] == 1
    assert ranks[1] == 2
    assert ranks[3] == 2
    assert ranks[4] == 4


def test_build_table_placements():
    entries = [(1, 1, 100.0), (2, 1, 100.0), (3, 3, 50.0), (4, 4, 30.0)]
    placements = build_table_placements(4, entries)
    assert len(placements) == 4
    p1 = next(p for p in placements if p.player_number == 1)
    p2 = next(p for p in placements if p.player_number == 2)
    p3 = next(p for p in placements if p.player_number == 3)
    p4 = next(p for p in placements if p.player_number == 4)
    assert p1.points_awarded == 4.0
    assert p2.points_awarded == 4.0
    assert p3.points_awarded == 2.0
    assert p4.points_awarded == 1.0


@pytest.mark.parametrize(
    "capacity, ranks",
    [
        (4, [1, 2, 3, 4]),
        (4, [1, 1, 3, 4]),
        (4, [1, 2, 2, 4]),
        (4, [1, 2, 3, 3]),
        (4, [1, 1, 3, 3]),
        (4, [1, 1, 1, 4]),
        (4, [1, 2, 2, 2]),
        (4, [1, 1, 1, 1]),
        (3, [1, 2, 3]),
        (3, [1, 1, 3]),
        (3, [1, 2, 2]),
        (3, [1, 1, 1]),
    ],
)
def test_check_inconsistencies_valid_ranks_no_warnings(capacity, ranks):
    entries = [(idx + 1, rank, float(100 - rank * 10)) for idx, rank in enumerate(ranks)]
    assert check_table_result_inconsistencies(capacity, entries) == []


@pytest.mark.parametrize(
    "capacity, ranks, expected_substrings",
    [
        (4, [2, 2, 3, 4], ["kein 1. Platz", "erwartet: 1, 1, 3, 4"]),
        (3, [2, 2, 3], ["kein 1. Platz", "erwartet: 1, 1, 3"]),
        (4, [1, 3, 3, 4], ["höheren (besseren) Platz", "erwartet: 1, 2, 2, 4"]),
        (4, [1, 2, 4, 4], ["höheren (besseren) Platz", "erwartet: 1, 2, 3, 3"]),
        (3, [1, 3, 3], ["höheren (besseren) Platz", "erwartet: 1, 2, 2"]),
        (4, [1, 1, 2, 3], ["übersprungen", "erwartet: 1, 1, 3, 4"]),
        (4, [1, 2, 2, 3], ["übersprungen", "erwartet: 1, 2, 2, 4"]),
        (4, [1, 1, 1, 2], ["übersprungen", "erwartet: 1, 1, 1, 4"]),
        (3, [1, 1, 2], ["übersprungen", "erwartet: 1, 1, 3"]),
        (4, [2, 3, 4, 4], ["kein 1. Platz", "erwartet: 1, 2, 3, 3"]),
    ],
)
def test_check_inconsistencies_invalid_ranks(capacity, ranks, expected_substrings):
    entries = [(idx + 1, rank, float(100 - rank * 10)) for idx, rank in enumerate(ranks)]
    warnings = check_table_result_inconsistencies(capacity, entries)
    assert len(warnings) == 1
    for sub in expected_substrings:
        assert sub in warnings[0]


def test_check_inconsistencies_invalid_rank_tie_without_scores():
    entries = [(1, 2, None), (2, 2, None), (3, 3, None), (4, 4, None)]
    warnings = check_table_result_inconsistencies(4, entries)
    assert len(warnings) == 2
    assert any("kein 1. Platz" in w and "erwartet: 1, 1, 3, 4" in w for w in warnings)
    assert any(
        "Fehlende Spielpunkte bei Gleichstand: 2 Spieler teilen sich Platz 2" in w
        for w in warnings
    )


def test_check_inconsistencies_ties_and_missing_or_partial_scores():
    # Unique ranks without any raw scores -> no warnings
    assert check_table_result_inconsistencies(4, [(1, 1, None), (2, 2, None), (3, 3, None), (4, 4, None)]) == []
    assert check_table_result_inconsistencies(3, [(1, 1, None), (2, 2, None), (3, 3, None)]) == []

    # Ties without any raw scores (4-player and 3-player, 2/3/4-way, double tie)
    for capacity, ranks, expected_messages in [
        (4, [1, 1, 3, 4], ["2 Spieler teilen sich Platz 1"]),
        (3, [1, 2, 2], ["2 Spieler teilen sich Platz 2"]),
        (4, [1, 2, 2, 2], ["3 Spieler teilen sich Platz 2"]),
        (4, [1, 1, 1, 1], ["4 Spieler teilen sich Platz 1"]),
        (4, [1, 1, 3, 3], ["2 Spieler teilen sich Platz 1", "2 Spieler teilen sich Platz 3"]),
    ]:
        entries = [(idx + 1, rank, None) for idx, rank in enumerate(ranks)]
        warnings = check_table_result_inconsistencies(capacity, entries)
        assert len(warnings) == len(expected_messages)
        for msg in expected_messages:
            assert any("Fehlende Spielpunkte bei Gleichstand" in w and msg in w for w in warnings)

    # Tied rank missing scores while other ranks have scores
    tied_missing_others_scored = [(1, 1, None), (2, 1, None), (3, 3, 50.0), (4, 4, 30.0)]
    warnings = check_table_result_inconsistencies(4, tied_missing_others_scored)
    assert any("Unvollständige Spielpunkte: Nur für 2 von 4 Spielern" in w for w in warnings)
    assert any(
        "Fehlende Spielpunkte bei Gleichstand: 2 Spieler teilen sich Platz 1" in w
        for w in warnings
    )

    # Tied rank with only partial scores (2-way and 3-way)
    partial_2 = [(1, 1, 100.0), (2, 1, None), (3, 3, 80.0), (4, 4, 60.0)]
    warnings_2 = check_table_result_inconsistencies(4, partial_2)
    assert any("Unvollständige Spielpunkte: Nur für 3 von 4 Spielern" in w for w in warnings_2)
    assert any(
        "Unvollständige Spielpunkte bei Gleichstand: 2 Spieler teilen sich Platz 1, "
        "aber es wurden nur für 1 von 2 Spielern Spielpunkte erfasst." in w
        for w in warnings_2
    )

    partial_3 = [(1, 1, 100.0), (2, 1, 100.0), (3, 1, None), (4, 4, 60.0)]
    warnings_3 = check_table_result_inconsistencies(4, partial_3)
    assert any("Unvollständige Spielpunkte: Nur für 3 von 4 Spielern" in w for w in warnings_3)
    assert any(
        "Unvollständige Spielpunkte bei Gleichstand: 3 Spieler teilen sich Platz 1, "
        "aber es wurden nur für 2 von 3 Spielern Spielpunkte erfasst." in w
        for w in warnings_3
    )

    # 3-way tie with different AND missing scores
    mixed_3 = [(1, 1, 100.0), (2, 1, 80.0), (3, 1, None), (4, 4, 60.0)]
    warnings_mixed = check_table_result_inconsistencies(4, mixed_3)
    assert any("Unvollständige Spielpunkte: Nur für 3 von 4 Spielern" in w for w in warnings_mixed)
    assert any(
        "Auf Platz 1 wurden unterschiedliche Spielpunkte eingetragen (100, 80)." in w
        for w in warnings_mixed
    )

    # Ties with identical scores (including 0.0 and low-score-wins ascending) -> no warning
    assert check_table_result_inconsistencies(4, [(1, 1, 0.0), (2, 1, 0.0), (3, 3, 5.0), (4, 4, 10.0)]) == []
    assert check_table_result_inconsistencies(4, [(1, 1, 10.0), (2, 1, 10.0), (3, 3, 25.0), (4, 4, 40.0)]) == []


def test_check_inconsistencies_raw_scores_and_exclusions():
    # Partial raw scores
    partial = [(1, 1, 100.0), (2, 2, 80.0), (3, 3, 60.0), (4, 4, None)]
    warnings = check_table_result_inconsistencies(4, partial)
    assert any("Unvollständige Spielpunkte: Nur für 3 von 4 Spielern" in w for w in warnings)

    # Different raw scores on the same rank
    diff_same_rank = [(1, 1, 100.0), (2, 1, 85.0), (3, 3, 70.0), (4, 4, 50.0)]
    warnings = check_table_result_inconsistencies(4, diff_same_rank)
    assert any("Auf Platz 1 wurden unterschiedliche Spielpunkte eingetragen (100, 85)" in w for w in warnings)

    # Contradictory raw score order
    contradictory = [(1, 1, 80.0), (2, 2, 120.0), (3, 3, 50.0), (4, 4, 30.0)]
    warnings = check_table_result_inconsistencies(4, contradictory)
    assert any("Reihenfolge der Spielpunkte widerspricht den vergebenen Plätzen" in w for w in warnings)

    # Excluded: consistently ascending raw scores (low-score-wins games)
    ascending = [(1, 1, 10.0), (2, 2, 25.0), (3, 3, 40.0), (4, 4, 60.0)]
    assert check_table_result_inconsistencies(4, ascending) == []

    # Excluded: valid tiebreakers (same score, different ranks)
    tiebreaker_desc = [(1, 1, 100.0), (2, 2, 100.0), (3, 3, 80.0), (4, 4, 60.0)]
    tiebreaker_all_eq = [(1, 1, 50.0), (2, 2, 50.0), (3, 3, 50.0), (4, 4, 50.0)]
    tiebreaker_asc = [(1, 1, 10.0), (2, 2, 10.0), (3, 3, 25.0), (4, 4, 40.0)]
    assert check_table_result_inconsistencies(4, tiebreaker_desc) == []
    assert check_table_result_inconsistencies(4, tiebreaker_all_eq) == []
    assert check_table_result_inconsistencies(4, tiebreaker_asc) == []

    # Decimal formatting uses German comma
    decimal_diff = [(1, 1, 10.5), (2, 1, 9.25), (3, 3, 5.0), (4, 4, 2.0)]
    warnings = check_table_result_inconsistencies(4, decimal_diff)
    assert any("(10,5, 9,25)" in w for w in warnings)


def test_technical_validation_errors():
    with pytest.raises(ValueError, match="Ungültige Platzierung"):
        calculate_points_for_ranks(4, {1: 0, 2: 2, 3: 3, 4: 4})
    with pytest.raises(ValueError, match="Ungültige Platzierung"):
        calculate_points_for_ranks(4, {1: 1, 2: 2, 3: 3, 4: 5})
    with pytest.raises(ValueError, match="Ungültige Platzierung"):
        calculate_points_for_ranks(3, {1: 1, 2: 2, 3: 4})
    with pytest.raises(ValueError, match="Ungültige Platzierung"):
        calculate_points_for_ranks(4, {1: True, 2: 2, 3: 3, 4: 4})

    with pytest.raises(ValueError, match="Ungültige Spielpunkte"):
        build_table_placements(4, [(1, 1, float("nan")), (2, 2, 10.0), (3, 3, 5.0), (4, 4, 1.0)])
    with pytest.raises(ValueError, match="Ungültige Spielpunkte"):
        build_table_placements(4, [(1, 1, float("inf")), (2, 2, 10.0), (3, 3, 5.0), (4, 4, 1.0)])
