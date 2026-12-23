"""Scoring rules for 4-player and 3-player tables with tie resolution."""

from __future__ import annotations
import math
from collections import defaultdict
from typing import Dict, List, Optional, Tuple
from src.domain.table import PlayerPlacement

POINTS_4_PLAYER = [5.0, 3.0, 2.0, 1.0]
POINTS_3_PLAYER = [5.0, 3.0, 1.0]


def get_base_points(capacity: int) -> List[float]:
    """Returns the base points for a table with the given capacity."""
    if capacity == 4:
        return list(POINTS_4_PLAYER)
    elif capacity == 3:
        return list(POINTS_3_PLAYER)
    raise ValueError(f"Ungültige Tischgröße: {capacity}. Erlaubt sind 3 oder 4 Plätze.")


def compute_ranks_from_scores(scores: Dict[int, float], reverse: bool = True) -> Dict[int, int]:
    """Computes placement ranks from raw scores (e.g., game victory points).

    If reverse=True (default), higher score gets rank 1.
    Tied scores receive the same rank.
    Example: {1: 100, 2: 100, 3: 80, 4: 50} -> {1: 1, 2: 1, 3: 3, 4: 4}
    """
    if not scores:
        return {}

    sorted_players = sorted(scores.items(), key=lambda item: item[1], reverse=reverse)
    ranks: Dict[int, int] = {}
    current_rank = 1
    for idx, (p_num, score) in enumerate(sorted_players):
        if idx > 0 and score == sorted_players[idx - 1][1]:
            ranks[p_num] = ranks[sorted_players[idx - 1][0]]
        else:
            current_rank = idx + 1
            ranks[p_num] = current_rank
    return ranks


def calculate_points_for_ranks(capacity: int, player_ranks: Dict[int, int]) -> Dict[int, float]:
    """Calculates tournament points for players at a table based on their placement ranks.

    Points distribution:
    - 4-player table: 1st=5, 2nd=3, 3rd=2, 4th=1
    - 3-player table: 1st=5, 2nd=3, 3rd=1

    Ties:
    Points for the tied positions are summed and divided equally among tied players.
    """
    base_points = get_base_points(capacity)
    player_count = len(player_ranks)
    if player_count != capacity:
        raise ValueError(
            f"Anzahl Spieler ({player_count}) stimmt nicht mit Tischgröße ({capacity}) überein."
        )

    for p_num, rank in player_ranks.items():
        if not isinstance(rank, int) or isinstance(rank, bool) or rank < 1 or rank > capacity:
            raise ValueError(
                f"Ungültige Platzierung ({rank}) für Spieler #{p_num}. Erlaubt sind Plätze 1 bis {capacity}."
            )

    # Group players by rank
    rank_groups = defaultdict(list)
    for p_num, rank in player_ranks.items():
        rank_groups[rank].append(p_num)

    # Sort ranks ascending (rank 1 is best)
    sorted_ranks = sorted(rank_groups.keys())

    points_awarded: Dict[int, float] = {}
    current_pos = 0  # 0-indexed position in base_points

    for rank in sorted_ranks:
        tied_players = rank_groups[rank]
        k = len(tied_players)
        slice_points = base_points[current_pos : current_pos + k]
        avg_points = round(sum(slice_points) / k, 2)
        for p_num in tied_players:
            points_awarded[p_num] = avg_points
        current_pos += k

    return points_awarded


def build_table_placements(
    capacity: int,
    entries: List[Tuple[int, int, Optional[float]]],
) -> List[PlayerPlacement]:
    """Builds a list of PlayerPlacement objects from a list of (player_number, rank, raw_score)."""
    for p_num, _, raw_score in entries:
        if raw_score is not None and not math.isfinite(raw_score):
            raise ValueError(f"Ungültige Spielpunkte für Spieler #{p_num}.")

    player_ranks = {p_num: rank for p_num, rank, _ in entries}
    points = calculate_points_for_ranks(capacity, player_ranks)

    placements = []
    for p_num, rank, raw_score in entries:
        placements.append(
            PlayerPlacement(
                player_number=p_num,
                rank=rank,
                points_awarded=points[p_num],
                raw_score=raw_score,
            )
        )
    return placements


def _format_score(score: float) -> str:
    if score.is_integer():
        return str(int(score))
    return f"{score:g}".replace(".", ",")


def check_table_result_inconsistencies(
    capacity: int,
    entries: List[Tuple[int, int, Optional[float]]],
) -> List[str]:
    """Checks table result entries for non-blocking consistency warnings."""
    warnings: List[str] = []
    if not entries:
        return warnings

    # Category A: Standard competition ranking ("1-2-2-4") check
    entered_sorted = sorted(rank for _, rank, _ in entries)
    expected_sorted: List[int] = []
    group_comparisons: List[Tuple[int, int]] = []  # (entered_rank, expected_rank)
    current_pos = 1
    idx = 0
    while idx < len(entered_sorted):
        r = entered_sorted[idx]
        count = 0
        while idx < len(entered_sorted) and entered_sorted[idx] == r:
            count += 1
            idx += 1
        expected_sorted.extend([current_pos] * count)
        group_comparisons.append((r, current_pos))
        current_pos += count

    if entered_sorted != expected_sorted:
        entered_str = ", ".join(str(r) for r in entered_sorted)
        expected_str = ", ".join(str(r) for r in expected_sorted)
        if 1 not in entered_sorted:
            warnings.append(
                f"Inkonsistente Platzierung ({entered_str}): Es wurde kein 1. Platz vergeben. "
                f"Bei Gleichstand erhalten alle beteiligten Spieler den höheren (besseren) Platz "
                f"(erwartet: {expected_str})."
            )
        elif any(ent < exp for ent, exp in group_comparisons):
            warnings.append(
                f"Inkonsistente Platzierung ({entered_str}): Nach einem Gleichstand werden die "
                f"belegten Plätze übersprungen (erwartet: {expected_str})."
            )
        else:
            warnings.append(
                f"Inkonsistente Platzierung ({entered_str}): Bei Gleichstand erhalten alle "
                f"beteiligten Spieler den höheren (besseren) Platz (erwartet: {expected_str})."
            )

    # Category B: Optional raw score checks
    # Excluded per user request:
    # - Same score with different ranks (valid tiebreaker)
    # - Consistently ascending scores (e.g., low-score-wins games like 10, 25, 40, 60)
    scored_entries = [(p_num, rank, score) for p_num, rank, score in entries if score is not None]
    if not scored_entries:
        return warnings

    if len(scored_entries) < len(entries):
        warnings.append(
            f"Unvollständige Spielpunkte: Nur für {len(scored_entries)} von {len(entries)} "
            f"Spielern wurden Spielpunkte eingetragen."
        )

    scores_by_rank: Dict[int, List[float]] = defaultdict(list)
    for _, rank, score in scored_entries:
        scores_by_rank[rank].append(score)

    for rank in sorted(scores_by_rank.keys()):
        rank_scores = scores_by_rank[rank]
        if len(set(rank_scores)) > 1:
            formatted = ", ".join(_format_score(s) for s in rank_scores)
            warnings.append(
                f"Inkonsistente Spielpunkte: Auf Platz {rank} wurden unterschiedliche "
                f"Spielpunkte eingetragen ({formatted})."
            )

    desc_pairs = 0
    asc_pairs = 0
    for i in range(len(scored_entries)):
        _, r1, s1 = scored_entries[i]
        for j in range(i + 1, len(scored_entries)):
            _, r2, s2 = scored_entries[j]
            if r1 == r2 or s1 == s2:
                continue
            if r1 < r2:
                better_s, worse_s = s1, s2
            else:
                better_s, worse_s = s2, s1
            if better_s > worse_s:
                desc_pairs += 1
            elif better_s < worse_s:
                asc_pairs += 1

    if desc_pairs > 0 and asc_pairs > 0:
        warnings.append(
            "Inkonsistente Spielpunkte: Die Reihenfolge der Spielpunkte widerspricht den vergebenen Plätzen."
        )

    return warnings
