"""Unit tests for Tournament aggregate root."""

import pytest
from src.domain.tournament import Tournament


def test_tournament_creation_with_name_and_date():
    t = Tournament(name="Paderborner Herbstturnier 2026", date="2026-10-24")
    assert t.name == "Paderborner Herbstturnier 2026"
    assert t.date == "2026-10-24"
    assert t.formatted_date == "24.10.2026"
    assert t.id is not None
    assert len(t.id) > 0

    # Serialization with id and date
    d = t.to_dict()
    assert d["name"] == "Paderborner Herbstturnier 2026"
    assert d["date"] == "2026-10-24"
    assert d["formatted_date"] == "24.10.2026"
    assert d["id"] == t.id

    t2 = Tournament.from_dict(d)
    assert t2.id == t.id
    assert t2.name == t.name
    assert t2.date == "2026-10-24"
    assert t2.formatted_date == "24.10.2026"

    # Various date formats
    assert Tournament(date="2026-05-02").formatted_date == "02.05.2026"
    assert Tournament(date="15.11.2026").formatted_date == "15.11.2026"
    assert Tournament(date="").formatted_date == ""


def test_player_management():
    t = Tournament()
    p1 = t.add_player(1, "Alice")
    assert p1.number == 1
    assert p1.name == "Alice"

    # Duplicate number
    with pytest.raises(ValueError):
        t.add_player(1, "Bob")

    # Update player
    t.update_player(1, "Alice Cooper")
    assert t.get_player(1).name == "Alice Cooper"

    # Remove player
    t.remove_player(1)
    assert t.get_player(1) is None


def test_game_management():
    t = Tournament()
    # Initially games are not prefilled
    assert t.get_game(1).name == ""
    assert t.get_game(2).name == ""
    assert t.get_game(3).name == ""
    assert t.get_game(4).name == ""
    assert t.has_all_games() is False

    # Cannot set empty or pure whitespace name
    with pytest.raises(ValueError, match="nicht leer"):
        t.set_game(1, "")
    with pytest.raises(ValueError, match="nur aus Leerzeichen"):
        t.set_game(1, "   ")

    t.set_game(1, "Catan")
    assert t.get_game(1).name == "Catan"

    # Cannot set duplicate name (case-insensitive)
    with pytest.raises(ValueError, match="Jedes Spiel muss anders heißen"):
        t.set_game(2, "catan")

    t.set_game(2, "Carcassonne")
    t.set_game(3, "Azul")
    t.set_game(4, "Wingspan")

    assert t.get_game(1).name == "Catan"
    assert t.get_game(2).name == "Carcassonne"
    assert t.get_game(3).name == "Azul"
    assert t.get_game(4).name == "Wingspan"
    assert t.has_all_games() is True

    # Invalid round number
    with pytest.raises(ValueError):
        t.set_game(5, "Invalid")

    # set_all_games with duplicates or missing
    with pytest.raises(ValueError, match="Jedes Spiel muss anders heißen"):
        t.set_all_games({1: "Catan", 2: "Catan", 3: "Azul", 4: "Wingspan"})

    with pytest.raises(ValueError, match="nicht leer"):
        t.set_all_games({1: "Catan", 2: "   ", 3: "Azul", 4: "Wingspan"})

    # Valid set_all_games with multi-word names
    t.set_all_games({1: "Die Siedler", 2: "Stone Age", 3: "Azul", 4: "Wingspan"})
    assert t.get_game(1).name == "Die Siedler"
    assert t.get_game(2).name == "Stone Age"
    assert t.has_all_games() is True


def test_tournament_lifecycle_and_standings():
    t = Tournament()
    for i in range(1, 9):
        t.add_player(i, f"Player {i}")

    t.generate_seating_plan(seed=42, iterations=1000)
    assert len(t.rounds) == 4

    # Table 1 in Round 1: suppose players are p1, p2, p3, p4
    table1 = t.rounds[1][0]
    p_nums = table1.player_numbers

    # Record result: tie for 1st place between first two players
    placements_data = [
        (p_nums[0], 1, 100.0),
        (p_nums[1], 1, 100.0),
        (p_nums[2], 3, 80.0),
        (p_nums[3], 4, 60.0),
    ]
    t.record_table_result(1, table1.table_number, placements_data)

    assert table1.is_completed
    assert t.has_results() is True
    assert t.get_player(p_nums[0]).scores[1] == 4.0
    assert t.get_player(p_nums[1]).scores[1] == 4.0
    assert t.get_player(p_nums[2]).scores[1] == 2.0
    assert t.get_player(p_nums[3]).scores[1] == 1.0

    # Once results are recorded, player management is locked
    with pytest.raises(ValueError, match="gesperrt"):
        t.add_player(99, "Latecomer")
    with pytest.raises(ValueError, match="gesperrt"):
        t.update_player(1, "Renamed")
    with pytest.raises(ValueError, match="gesperrt"):
        t.remove_player(8)

    # Test clearing table results
    t.clear_table_result(1, table1.table_number)
    assert not table1.is_completed
    assert t.has_results() is False
    assert 1 not in t.get_player(p_nums[0]).scores


def test_standings_no_tiebreaker():
    t = Tournament()
    p1 = t.add_player(1, "Anna")
    p2 = t.add_player(2, "Bernd")
    p3 = t.add_player(3, "Clara")
    p4 = t.add_player(4, "David")

    # Anna and Bernd have 15 points each (tied)
    p1.set_score(1, 5.0)
    p1.set_score(2, 5.0)
    p1.set_score(3, 5.0)  # 15.0

    p2.set_score(1, 5.0)
    p2.set_score(2, 5.0)
    p2.set_score(3, 5.0)  # 15.0

    # Clara has 10 points
    p3.set_score(1, 5.0)
    p3.set_score(2, 5.0)  # 10.0

    # David has 5 points
    p4.set_score(1, 5.0)  # 5.0

    standings = t.get_standings()
    assert len(standings) == 4

    # Ranks: Anna and Bernd both Rank 1, Clara Rank 3, David Rank 4
    assert standings[0].rank == 1
    assert standings[0].total_score == 15.0

    assert standings[1].rank == 1
    assert standings[1].total_score == 15.0

    assert standings[2].rank == 3
    assert standings[2].total_score == 10.0

    assert standings[3].rank == 4
    assert standings[3].total_score == 5.0


def test_serialization():
    t = Tournament(name="Sommerturnier 2026")
    t.add_player(1, "Anna")
    t.add_player(2, "Bernd")
    t.add_player(3, "Clara")
    t.add_player(4, "David")
    t.add_player(5, "Eva")
    t.add_player(6, "Felix")

    t.set_game(1, "Siedler")
    t.generate_seating_plan(seed=99, iterations=500)

    data = t.to_dict()
    assert data["name"] == "Sommerturnier 2026"
    assert len(data["players"]) == 6
    assert len(data["rounds"]) == 4

    reconstructed = Tournament.from_dict(data)
    assert reconstructed.name == "Sommerturnier 2026"
    assert len(reconstructed.players) == 6
    assert reconstructed.get_game(1).name == "Siedler"
    assert len(reconstructed.rounds) == 4
    assert reconstructed.rounds[1][0].capacity in (3, 4)


def test_alphabetical_table_labeling():
    from src.domain.table import Table, table_number_to_label, table_label_to_number

    assert table_number_to_label(1) == "A"
    assert table_number_to_label(2) == "B"
    assert table_number_to_label(3) == "C"
    assert table_number_to_label(26) == "Z"
    assert table_number_to_label(27) == "AA"

    assert table_label_to_number("A") == 1
    assert table_label_to_number("b") == 2
    assert table_label_to_number("Z") == 26
    assert table_label_to_number("AA") == 27

    t = Table(table_number=1, round_number=1, capacity=4)
    assert t.table_label == "A"
    assert t.name == "Tisch A"
    assert t.to_dict()["table_label"] == "A"

    t2 = Table(table_number=2, round_number=1, capacity=4)
    assert t2.table_label == "B"
    assert t2.name == "Tisch B"


def test_tournament_password_hashing_and_serialization():
    t = Tournament(name="Geschütztes Turnier", date="2026-12-01")
    assert t.has_password is False
    assert t.password_hash is None
    assert t.verify_password("anything") is False
    assert t.password_fingerprint() == ""

    # Validation errors
    for bad_pw, bad_confirm, match in [
        ("", "", "nicht leer"),
        ("    ", "    ", "nicht leer"),
        ("abc", "abc", "mindestens 4 Zeichen"),
        ("abcd", "efgh", "stimmen nicht überein"),
    ]:
        with pytest.raises(ValueError, match=match):
            t.set_password(bad_pw, bad_confirm)

    # Set valid password
    t.set_password("geheim123", "geheim123")
    assert t.has_password is True
    assert t.password_hash is not None
    assert t.password_hash.startswith("scrypt:")
    assert "geheim123" not in t.password_hash
    assert t.verify_password("geheim123") is True
    assert t.verify_password("falsch") is False
    assert t.verify_password("") is False

    # Same password produces different hashes (random salt)
    first_hash = t.password_hash
    first_fp = t.password_fingerprint()
    assert len(first_fp) == 16
    t.set_password("geheim123", "geheim123")
    assert t.password_hash != first_hash
    assert t.password_fingerprint() != first_fp
    assert t.verify_password("geheim123") is True

    # Public serialization omits password_hash
    public_dict = t.to_dict()
    assert "password_hash" not in public_dict

    # Secret serialization includes password_hash and round-trips
    secret_dict = t.to_dict(include_secrets=True)
    assert secret_dict["password_hash"] == t.password_hash
    restored = Tournament.from_dict(secret_dict)
    assert restored.has_password is True
    assert restored.verify_password("geheim123") is True
    assert restored.verify_password("falsch") is False

    # Backwards compatibility: from_dict without password_hash
    legacy = Tournament.from_dict(public_dict)
    assert legacy.has_password is False
    assert legacy.password_hash is None
    assert legacy.verify_password("geheim123") is False


def test_security_verify_malformed_hashes():
    from src.domain.security import verify_password

    assert verify_password(None, "secret") is False
    assert verify_password("", "secret") is False
    assert verify_password("plain$salt$hash", "secret") is False
    assert verify_password("scrypt:notanint:8:1$00$00", "secret") is False
    assert verify_password("scrypt:3:8:1$00$00", "secret") is False  # n not power of 2
    assert verify_password("scrypt:16384:8:1$zzzz$00", "secret") is False
    assert verify_password("scrypt:16384:8:1$00$", "secret") is False


def test_record_table_result_returns_warnings_but_saves():
    t = Tournament()
    for i in range(1, 5):
        t.add_player(i, f"Player {i}")
    t.generate_seating_plan(seed=42, iterations=100)
    table = t.rounds[1][0]
    p_nums = table.player_numbers

    # Consistent tiebreaker result -> no warnings
    warnings_ok = t.record_table_result(
        1,
        table.table_number,
        [
            (p_nums[0], 1, 100.0),
            (p_nums[1], 2, 100.0),
            (p_nums[2], 3, 80.0),
            (p_nums[3], 4, 60.0),
        ],
    )
    assert warnings_ok == []
    assert table.is_completed is True

    # Inconsistent ranks and contradictory raw scores -> warnings returned, result still saved
    warnings_bad = t.record_table_result(
        1,
        table.table_number,
        [
            (p_nums[0], 2, 80.0),
            (p_nums[1], 2, 120.0),
            (p_nums[2], 3, 100.0),
            (p_nums[3], 4, 30.0),
        ],
    )
    assert table.is_completed is True
    assert t.get_player(p_nums[0]).scores[1] == 4.0
    assert t.get_player(p_nums[1]).scores[1] == 4.0
    assert any("erwartet: 1, 1, 3, 4" in w for w in warnings_bad)
    assert any("unterschiedliche Spielpunkte" in w for w in warnings_bad)
    assert any("Reihenfolge der Spielpunkte widerspricht" in w for w in warnings_bad)

    # Tie without raw scores -> warning returned, result still saved
    warnings_tie_no_score = t.record_table_result(
        1,
        table.table_number,
        [
            (p_nums[0], 1, None),
            (p_nums[1], 1, None),
            (p_nums[2], 3, None),
            (p_nums[3], 4, None),
        ],
    )
    assert table.is_completed is True
    assert t.get_player(p_nums[0]).scores[1] == 4.0
    assert t.get_player(p_nums[1]).scores[1] == 4.0
    assert any("Fehlende Spielpunkte bei Gleichstand" in w for w in warnings_tie_no_score)


def _make_round_table(round_num: int, table_num: int, player_numbers: list[int]):
    from src.domain.table import Seat, Table

    seats = [Seat(position=i + 1, player_number=p) for i, p in enumerate(player_numbers)]
    return Table(table_number=table_num, round_number=round_num, capacity=len(player_numbers), seats=seats)


def _setup_tiebreaker_tournament(names: list[str]) -> Tournament:
    t = Tournament(name="Tiebreaker Cup", date="2026-12-23")
    t.set_all_games({1: "Spiel 1", 2: "Spiel 2", 3: "Spiel 3", 4: "Spiel 4"})
    for idx, name in enumerate(names, start=1):
        t.add_player(idx, name)
    return t


def test_standings_tiebreaker_2_way_decided():
    # Players 1 (Anna), 2 (Bernd), 3 (Clara), 4 (David)
    # R1: Anna beats Bernd (Anna 5, Bernd 3, Clara 2, David 1)
    # R2: Bernd beats Anna (wait - separate tables to keep equal total)
    # Use 6 players across 2x3-player tables:
    # R1 T1 [1,2,3]: 1=1st(5), 2=2nd(3), 3=3rd(1)  |  R1 T2 [4,5,6]: 4=1st(5), 5=2nd(3), 6=3rd(1)
    # R2 T1 [1,4,5]: 1=2nd(3), 4=3rd(1), 5=1st(5)  |  R2 T2 [2,3,6]: 2=1st(5), 3=2nd(3), 6=3rd(1)
    # Totals: Anna(1)=8, Bernd(2)=8, Eva(5)=8? No, adjust:
    # Make Anna(1)=8, Bernd(2)=8, Clara(3)=4, David(4)=6, Eva(5)=3, Felix(6)=2
    t = _setup_tiebreaker_tournament(["Anna", "Bernd", "Clara", "David", "Eva", "Felix"])
    t.rounds[1] = [
        _make_round_table(1, 1, [1, 2, 3]),
        _make_round_table(1, 2, [4, 5, 6]),
    ]
    t.rounds[2] = [
        _make_round_table(2, 1, [1, 4, 6]),
        _make_round_table(2, 2, [2, 3, 5]),
    ]
    # R1: 1(5) > 2(3) > 3(1) ; 4(5) > 5(3) > 6(1)
    t.record_table_result(1, 1, [(1, 1, None), (2, 2, None), (3, 3, None)])
    t.record_table_result(1, 2, [(4, 1, None), (5, 2, None), (6, 3, None)])
    # R2: 6(5) > 1(3) > 4(1) ; 2(5) > 3(3) > 5(1)
    t.record_table_result(2, 1, [(1, 2, None), (4, 3, None), (6, 1, None)])
    t.record_table_result(2, 2, [(2, 1, None), (3, 2, None), (5, 3, None)])
    # Totals: Anna(1)=8, Bernd(2)=8, David(4)=6, Felix(6)=6, Clara(3)=4, Eva(5)=4

    standings = t.get_standings()
    assert [(e.rank, e.player.name, e.total_score) for e in standings] == [
        (1, "Anna", 8.0),
        (2, "Bernd", 8.0),
        (3, "David", 6.0),
        (3, "Felix", 6.0),
        (5, "Clara", 4.0),
        (5, "Eva", 4.0),
    ]
    assert standings[0].tiebreaker is not None
    assert standings[0].tiebreaker.decided is True
    assert standings[0].tiebreaker.won_tiebreaker is True
    assert standings[0].tiebreaker.wins == 1
    assert standings[0].tiebreaker.losses == 0
    assert standings[0].tiebreaker.draws == 0
    assert standings[0].tiebreaker.net == 1
    assert "gewonnen (Bilanz 1:0)" in standings[0].tiebreaker.summary
    assert standings[0].to_dict()["tiebreaker"]["net"] == 1

    assert standings[1].tiebreaker is not None
    assert standings[1].tiebreaker.decided is True
    assert standings[1].tiebreaker.won_tiebreaker is False
    assert "gegen Anna verloren (Bilanz 0:1)" in standings[1].tiebreaker.summary

    # Lower ranks (3rd place tie between David & Felix) never get a tiebreaker
    assert standings[2].tiebreaker is None
    assert standings[3].tiebreaker is None
    assert "tiebreaker" not in standings[2].to_dict()

    note = t.get_standings_tiebreaker_note(standings)
    assert note == (
        "Bei Punktegleichstand um Platz 1 (8,00 Pkt.) entschied der direkte Vergleich: "
        "Anna (1:0) vor Bernd (0:1)."
    )

    wiki = t.to_mediawiki_table()
    assert "! Platz !! Nr. !! Name !! Spiel 1 !! Spiel 2 !! Spiel 3 !! Spiel 4 !! Gesamtpunkte" in wiki
    assert "| 1 || 1 || Anna ||" in wiki
    assert "| 2 || 2 || Bernd ||" in wiki

    # Clearing the head-to-head table dynamically resets the tiebreaker
    t.clear_table_result(1, 1)
    # Restore equal scores without head-to-head meeting
    t.get_player(1).set_score(1, 5.0)
    t.get_player(2).set_score(1, 3.0)
    standings_after_clear = t.get_standings()
    assert standings_after_clear[0].rank == 1
    assert standings_after_clear[1].rank == 1
    assert standings_after_clear[0].tiebreaker is None
    assert standings_after_clear[1].tiebreaker is None
    assert t.get_standings_tiebreaker_note(standings_after_clear) is None


def test_standings_tiebreaker_2_way_multiple_meetings_2_to_1_and_1_to_1():
    # 2:1 -> decided
    t = _setup_tiebreaker_tournament(["Anna", "Bernd", "Clara"])
    t.rounds[1] = [_make_round_table(1, 1, [1, 2, 3])]
    t.rounds[2] = [_make_round_table(2, 1, [1, 2, 3])]
    t.rounds[3] = [_make_round_table(3, 1, [1, 2, 3])]
    t.record_table_result(1, 1, [(1, 1, None), (2, 2, None), (3, 3, None)])  # A>B (5,3,1)
    t.record_table_result(2, 1, [(1, 2, None), (2, 1, None), (3, 3, None)])  # B>A (3,5,1)
    t.record_table_result(3, 1, [(1, 1, None), (2, 2, None), (3, 3, None)])  # A>B (5,3,1)
    # Give Bernd +2 in round 4 at a separate table so totals are equal (13 vs 13)
    t.rounds[4] = [_make_round_table(4, 1, [1, 3, 2])]
    # Manually set round 4 scores without adding a 4th head-to-head table result
    t.get_player(1).set_score(4, 1.0)
    t.get_player(2).set_score(4, 3.0)
    t.get_player(3).set_score(4, 5.0)
    # Totals: Anna=14, Bernd=14, Clara=8; H2H Anna vs Bernd is 2:1
    standings = t.get_standings()
    assert [(e.rank, e.player.name) for e in standings] == [
        (1, "Anna"),
        (2, "Bernd"),
        (3, "Clara"),
    ]
    assert standings[0].tiebreaker.wins == 2
    assert standings[0].tiebreaker.losses == 1
    assert standings[0].tiebreaker.net == 1

    # 1:1 -> shared 1st place (no tiebreaker separation)
    t2 = _setup_tiebreaker_tournament(["Anna", "Bernd", "Clara"])
    t2.rounds[1] = [_make_round_table(1, 1, [1, 2, 3])]
    t2.rounds[2] = [_make_round_table(2, 1, [1, 2, 3])]
    t2.record_table_result(1, 1, [(1, 1, None), (2, 2, None), (3, 3, None)])  # A>B (5,3,1)
    t2.record_table_result(2, 1, [(1, 2, None), (2, 1, None), (3, 3, None)])  # B>A (3,5,1)
    standings2 = t2.get_standings()
    assert [(e.rank, e.player.name, e.total_score) for e in standings2] == [
        (1, "Anna", 8.0),
        (1, "Bernd", 8.0),
        (3, "Clara", 2.0),
    ]
    assert standings2[0].tiebreaker is None
    assert standings2[1].tiebreaker is None
    assert t2.get_standings_tiebreaker_note(standings2) is None


def test_standings_tiebreaker_2_way_table_draw_and_no_meeting():
    # Table draw (0:0, 1 draw) -> shared 1st
    t_draw = _setup_tiebreaker_tournament(["Anna", "Bernd", "Clara"])
    t_draw.rounds[1] = [_make_round_table(1, 1, [1, 2, 3])]
    t_draw.record_table_result(1, 1, [(1, 1, None), (2, 1, None), (3, 3, None)])
    standings_draw = t_draw.get_standings()
    assert [(e.rank, e.player.name) for e in standings_draw] == [
        (1, "Anna"),
        (1, "Bernd"),
        (3, "Clara"),
    ]
    assert standings_draw[0].tiebreaker is None

    # Never met -> shared 1st
    t_none = _setup_tiebreaker_tournament(["Anna", "Bernd", "Clara", "David", "Eva", "Felix"])
    t_none.rounds[1] = [
        _make_round_table(1, 1, [1, 3, 5]),
        _make_round_table(1, 2, [2, 4, 6]),
    ]
    t_none.record_table_result(1, 1, [(1, 1, None), (3, 2, None), (5, 3, None)])
    t_none.record_table_result(1, 2, [(2, 1, None), (4, 2, None), (6, 3, None)])
    standings_none = t_none.get_standings()
    assert [(e.rank, e.player.name) for e in standings_none[:2]] == [
        (1, "Anna"),
        (1, "Bernd"),
    ]
    assert standings_none[0].tiebreaker is None
    assert standings_none[1].tiebreaker is None
    assert standings_none[2].rank == 3


def test_standings_tiebreaker_2nd_place_not_applied():
    t = _setup_tiebreaker_tournament(["Anna", "Bernd", "Clara", "David", "Eva", "Felix"])
    t.rounds[1] = [
        _make_round_table(1, 1, [1, 4, 5]),
        _make_round_table(1, 2, [2, 3, 6]),
    ]
    # Anna leads alone with 5; Bernd beats Clara directly (both 3? No, give them equal total 4)
    t.record_table_result(1, 1, [(1, 1, None), (4, 2, None), (5, 3, None)])  # 1:5, 4:3, 5:1
    t.record_table_result(1, 2, [(2, 1, None), (3, 2, None), (6, 3, None)])  # 2:5, 3:3, 6:1
    # Adjust scores so Anna=10, Bernd=6, Clara=6 despite Bernd beating Clara in R1 T2
    t.get_player(1).set_score(2, 5.0)
    t.get_player(2).set_score(2, 1.0)
    t.get_player(3).set_score(2, 3.0)
    standings = t.get_standings()
    assert [(e.rank, e.player.name, e.total_score) for e in standings[:3]] == [
        (1, "Anna", 10.0),
        (2, "Bernd", 6.0),
        (2, "Clara", 6.0),
    ]
    assert standings[0].tiebreaker is None
    assert standings[1].tiebreaker is None
    assert standings[2].tiebreaker is None


def test_standings_tiebreaker_3_way_scenarios():
    # 1. Clear dominance with all pairs met: A>B, A>C, B>C -> A=1 (2:0), B&C=2 (0:1 vs Anna), D=4
    t_clear = _setup_tiebreaker_tournament(["Anna", "Bernd", "Clara", "David"])
    t_clear.rounds[1] = [_make_round_table(1, 1, [1, 2, 3, 4])]
    t_clear.record_table_result(1, 1, [(1, 1, None), (2, 2, None), (3, 3, None), (4, 4, None)])
    for p_num, s in [(1, 5.0), (2, 7.0), (3, 8.0), (4, 3.0)]:
        t_clear.get_player(p_num).set_score(2, s)
    st_clear = t_clear.get_standings()
    assert [(e.rank, e.player.name, e.total_score) for e in st_clear] == [
        (1, "Anna", 10.0),
        (2, "Bernd", 10.0),
        (2, "Clara", 10.0),
        (4, "David", 4.0),
    ]
    assert (st_clear[0].tiebreaker.wins, st_clear[0].tiebreaker.losses) == (2, 0)
    assert (st_clear[1].tiebreaker.wins, st_clear[1].tiebreaker.losses) == (0, 1)
    assert (st_clear[2].tiebreaker.wins, st_clear[2].tiebreaker.losses) == (0, 1)
    assert "gegen Anna verloren (Bilanz 0:1)" in st_clear[1].tiebreaker.summary
    assert "gegen Anna verloren (Bilanz 0:1)" in st_clear[2].tiebreaker.summary
    assert st_clear[3].tiebreaker is None
    assert t_clear.get_standings_tiebreaker_note(st_clear) == (
        "Bei Punktegleichstand um Platz 1 (10,00 Pkt.) entschied der direkte Vergleich: "
        "Anna (2:0) vor Bernd (0:1), Clara (0:1)."
    )

    # 2. Clear dominance when runners-up never met: A>B, A>C (B & C never met) -> A=1, B&C=2, D=4
    t_dom_no_ru = _setup_tiebreaker_tournament(["Anna", "Bernd", "Clara", "David", "Eva", "Felix"])
    t_dom_no_ru.rounds[1] = [
        _make_round_table(1, 1, [1, 2, 4]),
        _make_round_table(1, 2, [3, 5, 6]),
    ]
    t_dom_no_ru.rounds[2] = [
        _make_round_table(2, 1, [1, 3, 5]),
        _make_round_table(2, 2, [2, 4, 6]),
    ]
    t_dom_no_ru.record_table_result(1, 1, [(1, 1, None), (2, 2, None), (4, 3, None)])  # A>B
    t_dom_no_ru.record_table_result(1, 2, [(3, 1, None), (5, 2, None), (6, 3, None)])
    t_dom_no_ru.record_table_result(2, 1, [(1, 1, None), (3, 2, None), (5, 3, None)])  # A>C
    t_dom_no_ru.record_table_result(2, 2, [(2, 1, None), (4, 2, None), (6, 3, None)])
    t_dom_no_ru.get_player(2).set_score(3, 2.0)
    t_dom_no_ru.get_player(3).set_score(3, 2.0)
    st_dom_no_ru = t_dom_no_ru.get_standings()
    assert [(e.rank, e.player.name) for e in st_dom_no_ru[:4]] == [
        (1, "Anna"),
        (2, "Bernd"),
        (2, "Clara"),
        (4, "David"),
    ]
    assert (st_dom_no_ru[0].tiebreaker.wins, st_dom_no_ru[0].tiebreaker.losses) == (2, 0)
    assert (st_dom_no_ru[1].tiebreaker.wins, st_dom_no_ru[1].tiebreaker.losses) == (0, 1)
    assert (st_dom_no_ru[2].tiebreaker.wins, st_dom_no_ru[2].tiebreaker.losses) == (0, 1)

    # 3. Missing meeting with one contender: A>B, B>C, A & C never met -> NO tiebreaker (all share rank 1)
    t_missing = _setup_tiebreaker_tournament(["Anna", "Bernd", "Clara", "David", "Eva", "Felix"])
    t_missing.rounds[1] = [
        _make_round_table(1, 1, [1, 2, 4]),
        _make_round_table(1, 2, [3, 5, 6]),
    ]
    t_missing.rounds[2] = [
        _make_round_table(2, 1, [2, 3, 5]),
        _make_round_table(2, 2, [1, 4, 6]),
    ]
    t_missing.record_table_result(1, 1, [(1, 1, None), (2, 2, None), (4, 3, None)])  # A>B
    t_missing.record_table_result(1, 2, [(3, 1, None), (5, 2, None), (6, 3, None)])
    t_missing.record_table_result(2, 1, [(2, 1, None), (3, 2, None), (5, 3, None)])  # B>C
    t_missing.record_table_result(2, 2, [(1, 1, None), (4, 2, None), (6, 3, None)])
    t_missing.get_player(2).set_score(3, 2.0)
    t_missing.get_player(3).set_score(3, 2.0)
    st_missing = t_missing.get_standings()
    assert [(e.rank, e.player.name) for e in st_missing[:3]] == [
        (1, "Anna"),
        (1, "Bernd"),
        (1, "Clara"),
    ]
    assert all(e.tiebreaker is None for e in st_missing[:3])
    assert t_missing.get_standings_tiebreaker_note(st_missing) is None

    # 4. Two players tie each other and both beat 3rd: A=B, A>C, B>C -> NO tiebreaker
    t_shared = _setup_tiebreaker_tournament(["Anna", "Bernd", "Clara", "David"])
    t_shared.rounds[1] = [_make_round_table(1, 1, [1, 2, 3, 4])]
    t_shared.record_table_result(1, 1, [(1, 1, None), (2, 1, None), (3, 3, None), (4, 4, None)])
    t_shared.get_player(3).set_score(2, 2.0)  # Anna=4, Bernd=4, Clara=4, David=1
    st_shared = t_shared.get_standings()
    assert [(e.rank, e.player.name, e.total_score) for e in st_shared] == [
        (1, "Anna", 4.0),
        (1, "Bernd", 4.0),
        (1, "Clara", 4.0),
        (4, "David", 1.0),
    ]
    assert all(e.tiebreaker is None for e in st_shared)
    assert t_shared.get_standings_tiebreaker_note(st_shared) is None

    # 5. Leader beats one and draws another: A>B, A=C, B=C -> NO tiebreaker
    t_partial_draw = _setup_tiebreaker_tournament(["Anna", "Bernd", "Clara", "David", "Eva", "Felix"])
    t_partial_draw.rounds[1] = [_make_round_table(1, 1, [1, 2, 4])]  # A>B
    t_partial_draw.rounds[2] = [_make_round_table(2, 1, [1, 3, 5])]  # A=C
    t_partial_draw.rounds[3] = [_make_round_table(3, 1, [2, 3, 6])]  # B=C
    t_partial_draw.record_table_result(1, 1, [(1, 1, None), (2, 2, None), (4, 3, None)])
    t_partial_draw.record_table_result(2, 1, [(1, 1, None), (3, 1, None), (5, 3, None)])
    t_partial_draw.record_table_result(3, 1, [(2, 1, None), (3, 1, None), (6, 3, None)])
    t_partial_draw.get_player(2).set_score(4, 2.0)
    t_partial_draw.get_player(3).set_score(4, 1.0)  # Anna=9, Bernd=9, Clara=9
    st_partial_draw = t_partial_draw.get_standings()
    assert [(e.rank, e.player.name, e.total_score) for e in st_partial_draw[:3]] == [
        (1, "Anna", 9.0),
        (1, "Bernd", 9.0),
        (1, "Clara", 9.0),
    ]
    assert all(e.tiebreaker is None for e in st_partial_draw[:3])

    # 6. Best overall net balance (+1) but lost 0:1 to one contender:
    # A>B (2:0), B>C (1:0), C>A (1:0) -> net A=+1, C=0, B=-1 -> NO tiebreaker
    t_net_trap = _setup_tiebreaker_tournament(["Anna", "Bernd", "Clara", "David", "Eva", "Felix"])
    t_net_trap.rounds[1] = [_make_round_table(1, 1, [1, 2, 4])]  # A>B
    t_net_trap.rounds[2] = [_make_round_table(2, 1, [1, 2, 5])]  # A>B
    t_net_trap.rounds[3] = [_make_round_table(3, 1, [2, 3, 6])]  # B>C
    t_net_trap.rounds[4] = [_make_round_table(4, 1, [3, 1, 4])]  # C>A
    t_net_trap.record_table_result(1, 1, [(1, 1, None), (2, 2, None), (4, 3, None)])
    t_net_trap.record_table_result(2, 1, [(1, 1, None), (2, 2, None), (5, 3, None)])
    t_net_trap.record_table_result(3, 1, [(2, 1, None), (3, 2, None), (6, 3, None)])
    t_net_trap.record_table_result(4, 1, [(3, 1, None), (1, 2, None), (4, 3, None)])
    # Equalize totals at 13 (Anna=5+5+3=13, Bernd=3+3+5+2=13, Clara=3+5+5=13)
    t_net_trap.get_player(2).set_score(4, 2.0)
    t_net_trap.get_player(3).set_score(1, 5.0)
    st_net_trap = t_net_trap.get_standings()
    assert [(e.rank, e.player.name, e.total_score) for e in st_net_trap[:3]] == [
        (1, "Anna", 13.0),
        (1, "Bernd", 13.0),
        (1, "Clara", 13.0),
    ]
    assert all(e.tiebreaker is None for e in st_net_trap[:3])
    assert t_net_trap.get_standings_tiebreaker_note(st_net_trap) is None

    # 7. 3-way cycle (A>B, B>C, C>A) -> NO tiebreaker (all share rank 1)
    t_cycle = _setup_tiebreaker_tournament(["Anna", "Bernd", "Clara", "David", "Eva", "Felix"])
    t_cycle.rounds[1] = [_make_round_table(1, 1, [1, 2, 4])]  # A>B
    t_cycle.rounds[2] = [_make_round_table(2, 1, [2, 3, 5])]  # B>C
    t_cycle.rounds[3] = [_make_round_table(3, 1, [3, 1, 6])]  # C>A
    t_cycle.record_table_result(1, 1, [(1, 1, None), (2, 2, None), (4, 3, None)])
    t_cycle.record_table_result(2, 1, [(2, 1, None), (3, 2, None), (5, 3, None)])
    t_cycle.record_table_result(3, 1, [(3, 1, None), (1, 2, None), (6, 3, None)])
    st_cycle = t_cycle.get_standings()
    assert [(e.rank, e.player.name, e.total_score) for e in st_cycle[:3]] == [
        (1, "Anna", 8.0),
        (1, "Bernd", 8.0),
        (1, "Clara", 8.0),
    ]
    assert all(e.tiebreaker is None for e in st_cycle[:3])
    assert st_cycle[3].rank == 4

    # 8. Dominance with mixed wins, losses, and draws:
    # A beats B 2:1, A beats C 1:0 with 1 draw -> A=1 (3:1, 1 Unent.), B=2 (1:2), C=2 (0:1, 1 Unent.)
    t_mixed = _setup_tiebreaker_tournament(["Anna", "Bernd", "Clara", "David", "Eva", "Felix"])
    t_mixed.rounds[1] = [_make_round_table(1, 1, [1, 2, 4])]  # A>B
    t_mixed.rounds[2] = [_make_round_table(2, 1, [1, 2, 5])]  # A>B
    t_mixed.rounds[3] = [_make_round_table(3, 1, [1, 2, 6])]  # B>A
    t_mixed.rounds[4] = [_make_round_table(4, 1, [1, 3, 4])]  # A>C
    t_mixed.rounds[5] = [_make_round_table(5, 1, [1, 3, 5])]  # A=C
    t_mixed.record_table_result(1, 1, [(1, 1, None), (2, 2, None), (4, 3, None)])  # 1:5, 2:3
    t_mixed.record_table_result(2, 1, [(1, 1, None), (2, 2, None), (5, 3, None)])  # 1:5, 2:3
    t_mixed.record_table_result(3, 1, [(2, 1, None), (1, 2, None), (6, 3, None)])  # 2:5, 1:3
    t_mixed.record_table_result(4, 1, [(1, 1, None), (3, 2, None), (4, 3, None)])  # 1:5, 3:3
    t_mixed.record_table_result(5, 1, [(1, 1, None), (3, 1, None), (5, 3, None)])  # 1:4, 3:4
    # Equalize totals at 22: Anna=5+5+3+5+4=22, Bernd=3+3+5+11=22, Clara=3+4+15=22
    t_mixed.get_player(2).set_score(4, 11.0)
    t_mixed.get_player(3).set_score(1, 15.0)
    st_mixed = t_mixed.get_standings()
    assert [(e.rank, e.player.name, e.total_score) for e in st_mixed[:3]] == [
        (1, "Anna", 22.0),
        (2, "Bernd", 22.0),
        (2, "Clara", 22.0),
    ]
    assert (st_mixed[0].tiebreaker.wins, st_mixed[0].tiebreaker.losses, st_mixed[0].tiebreaker.draws) == (3, 1, 1)
    assert (st_mixed[1].tiebreaker.wins, st_mixed[1].tiebreaker.losses, st_mixed[1].tiebreaker.draws) == (1, 2, 0)
    assert (st_mixed[2].tiebreaker.wins, st_mixed[2].tiebreaker.losses, st_mixed[2].tiebreaker.draws) == (0, 1, 1)
    assert t_mixed.get_standings_tiebreaker_note(st_mixed) == (
        "Bei Punktegleichstand um Platz 1 (22,00 Pkt.) entschied der direkte Vergleich: "
        "Anna (3:1, 1 Unent.) vor Bernd (1:2), Clara (0:1, 1 Unent.)."
    )


def test_standings_empty_tournament():
    t = Tournament()
    assert t.get_standings() == []
    assert t.get_standings_tiebreaker_note() is None

