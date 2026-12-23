"""Tests for visitor name cookie, personal 'Meine Tische' page, and cross-view highlighting."""

from urllib.parse import quote, unquote

import pytest

from src.config import Config
from src.domain.tournament import Tournament, normalize_player_name
from src.persistence.memory_repo import InMemoryTournamentRepository
from src.web.app import create_app


@pytest.fixture
def app_and_repo():
    config = Config()
    config.STORAGE_TYPE = "memory"
    config.SECRET_KEY = "test-secret-key"
    repo = InMemoryTournamentRepository()
    app = create_app(config=config, repository=repo)
    app.config["TESTING"] = True
    return app, repo


def create_tournament_with_seating(repo, name="Besucher-Cup", player_names=None, password="secret"):
    t = Tournament(name=name, date="2026-12-23")
    t.set_password(password, password)
    t.set_all_games({1: "Catan", 2: "Carcassonne", 3: "Azul", 4: "Wingspan"})
    names = player_names or [
        "Anna Schmidt",
        "Jürgen Müller",
        "Clara Meyer",
        "David Koch",
        "Eva Weber",
        "Felix Braun",
        "Gabi Klein",
        "Hans Wolf",
    ]
    for idx, p_name in enumerate(names, start=1):
        t.add_player(idx, p_name)
    t.generate_seating_plan(seed=42, iterations=200)
    repo.save(t)
    return t


def test_domain_find_players_by_name_and_schedule():
    assert normalize_player_name("  Jürgen   Müller  ") == "jürgen müller"

    t = Tournament(name="Test")
    t.set_all_games({1: "G1", 2: "G2", 3: "G3", 4: "G4"})
    t.add_player(1, "Jürgen Müller")
    t.add_player(2, "Anna")
    t.add_player(3, "Bernd")
    t.add_player(4, "Clara")
    t.add_player(5, "anna")  # duplicate name case-insensitive

    assert [p.number for p in t.find_players_by_name("jürgen  müller")] == [1]
    assert [p.number for p in t.find_players_by_name("ANNA")] == [2, 5]
    assert t.find_players_by_name("Unbekannt") == []
    assert t.find_players_by_name("   ") == []

    # Before seating: 4 rounds with table=None
    pre_schedule = t.get_player_schedule(1)
    assert len(pre_schedule) == 4
    assert [a.round_number for a in pre_schedule] == [1, 2, 3, 4]
    assert [a.game_name for a in pre_schedule] == ["G1", "G2", "G3", "G4"]
    assert all(a.table is None and a.seat is None and a.result is None for a in pre_schedule)

    # Remove duplicate so 4 players can be seated
    t.remove_player(5)
    t.generate_seating_plan(seed=1, iterations=50)
    schedule = t.get_player_schedule(1)
    assert all(a.table is not None and a.seat is not None and a.result is None for a in schedule)

    # Record result in round 1
    r1_table = schedule[0].table
    p_nums = r1_table.player_numbers
    placements = [(p_num, rank, None) for rank, p_num in enumerate(p_nums, start=1)]
    t.record_table_result(1, r1_table.table_number, placements)
    schedule_after = t.get_player_schedule(1)
    assert schedule_after[0].result is not None
    assert schedule_after[0].result.player_number == 1
    assert schedule_after[1].result is None


def test_visitor_name_cookie_set_umlauts_clear_and_open_redirect(app_and_repo):
    app, repo = app_and_repo
    t = create_tournament_with_seating(repo)
    client = app.test_client()

    # Visitor script asset is served
    js_resp = client.get("/static/js/visitor.js")
    assert js_resp.status_code == 200
    assert "openVisitorNameModal" in js_resp.get_data(as_text=True)

    # Works for locked/read-only visitors without tournament password
    resp = client.post(
        "/visitor/name",
        data={"visitor_name": "  Jürgen Müller  ", "next": f"/tournaments/{t.id}"},
    )
    assert resp.status_code == 302
    assert resp.headers["Location"].endswith(f"/tournaments/{t.id}")

    set_cookie = resp.headers.get("Set-Cookie", "")
    assert "visitor_name=" in set_cookie
    assert quote("Jürgen Müller", safe="") in set_cookie
    assert "HttpOnly" in set_cookie
    assert "SameSite=Lax" in set_cookie
    assert "Path=/" in set_cookie
    assert "Max-Age=" in set_cookie

    # Subsequent request retains visitor name
    dash_html = client.get(f"/tournaments/{t.id}").get_data(as_text=True)
    assert "Jürgen Müller" in dash_html
    assert "Meine Tische" in dash_html

    # Open redirect attempts fall back safely to main.index ("/tournaments")
    for evil in ["https://evil.example/steal", "//evil.example/steal", "/\\evil"]:
        redir = client.post(
            "/visitor/name",
            data={"visitor_name": "Jürgen Müller", "next": evil},
        )
        assert redir.status_code == 302
        assert redir.headers["Location"] in ("/", "/tournaments", "http://localhost/", "http://localhost/tournaments")

    # Clear cookie via dedicated endpoint
    clear_resp = client.post("/visitor/name/clear", data={"next": f"/tournaments/{t.id}"})
    assert clear_resp.status_code == 302
    assert clear_resp.headers["Location"].endswith(f"/tournaments/{t.id}")
    cleared_html = client.get(f"/tournaments/{t.id}").get_data(as_text=True)
    assert "Name angeben" in cleared_html
    assert "visitor-match-banner" not in cleared_html

    # Re-set then clear by submitting empty name
    client.post("/visitor/name", data={"visitor_name": "Anna Schmidt", "next": "/"})
    assert "Anna Schmidt" in client.get("/").get_data(as_text=True)
    empty_resp = client.post("/visitor/name", data={"visitor_name": "   ", "next": "/"})
    assert empty_resp.status_code == 302
    assert "Name angeben" in client.get("/").get_data(as_text=True)


def test_my_tables_page_states_and_guards(app_and_repo):
    app, repo = app_and_repo
    t = create_tournament_with_seating(repo)

    # Record result for Jürgen Müller's round 1 table
    juergen = t.find_players_by_name("Jürgen Müller")[0]
    r1_table = t.get_player_table(juergen.number, 1)
    ordered = [juergen.number] + [n for n in r1_table.player_numbers if n != juergen.number]
    t.record_table_result(1, r1_table.table_number, [(pn, rk, None) for rk, pn in enumerate(ordered, start=1)])
    repo.save(t)

    client = app.test_client()

    # 1. No cookie set -> inline form shown
    no_cookie_html = client.get(f"/tournaments/{t.id}/my-tables").get_data(as_text=True)
    assert "Wie heißt du?" in no_cookie_html
    assert "Name speichern &amp; Tische anzeigen" in no_cookie_html

    # 2. Non-matching cookie -> friendly not-found message and no navbar "Meine Tische" link
    client.post("/visitor/name", data={"visitor_name": "Nicht Im Turnier", "next": "/"})
    not_found_html = client.get(f"/tournaments/{t.id}/my-tables").get_data(as_text=True)
    assert "Spieler nicht gefunden" in not_found_html
    assert "Nicht Im Turnier" in not_found_html
    dash_no_match = client.get(f"/tournaments/{t.id}").get_data(as_text=True)
    assert "my-tables-link" not in dash_no_match

    # 3. Matching cookie (case-insensitive & extra whitespace) -> shows all 4 rounds & results
    client.post("/visitor/name", data={"visitor_name": "  jürgen   müller ", "next": f"/tournaments/{t.id}/my-tables"})
    my_html = client.get(f"/tournaments/{t.id}/my-tables").get_data(as_text=True)
    assert "Jürgen Müller" in my_html
    assert f"#{juergen.number}" in my_html
    assert "Platz 1" in my_html
    assert "Aktueller Platz" in my_html
    assert "Aktueller Rang" not in my_html
    assert "<th>Platz</th>" in my_html
    assert "<th>Rang</th>" not in my_html
    assert "5,00" in my_html
    assert "my-tables-link" in my_html
    assert "seat-chip-highlight" in my_html
    assert "visitor-row-highlight" in my_html
    assert 'class="visitor-you-badge" role="img" aria-label="Das bist du" title="Das bist du"><span class="visitor-you-icon" aria-hidden="true">👤</span></span>' in my_html
    assert ">Du<" not in my_html
    for r_num in (1, 2, 3, 4):
        tbl = t.get_player_table(juergen.number, r_num)
        assert f"Runde {r_num}" in my_html
        assert tbl.name in my_html
        assert f"/tournaments/{t.id}/rounds/{r_num}#table-{tbl.table_number}" in my_html

    # Shortcut /my-tables redirects to latest tournament
    shortcut_resp = client.get("/my-tables")
    assert shortcut_resp.status_code == 302
    assert shortcut_resp.headers["Location"].endswith(f"/tournaments/{t.id}/my-tables")

    # Incomplete tournament redirects /my-tables to games wizard
    incomplete = Tournament(name="Offen")
    incomplete.set_password("pw12", "pw12")
    repo.save(incomplete)
    inc_resp = client.get(f"/tournaments/{incomplete.id}/my-tables")
    assert inc_resp.status_code == 302
    assert inc_resp.headers["Location"].endswith(f"/tournaments/{incomplete.id}/games?wizard=1")


def test_cross_view_highlighting_with_and_without_cookie(app_and_repo):
    app, repo = app_and_repo
    t = create_tournament_with_seating(repo)

    # Record result in round 1 with Jürgen Müller on rank 1 (verifies podium + highlight coexistence)
    juergen = t.find_players_by_name("Jürgen Müller")[0]
    r1_table = t.get_player_table(juergen.number, 1)
    ordered = [juergen.number] + [n for n in r1_table.player_numbers if n != juergen.number]
    t.record_table_result(1, r1_table.table_number, [(pn, rk, None) for rk, pn in enumerate(ordered, start=1)])
    repo.save(t)

    # First verify NO highlights without cookie
    anon = app.test_client()
    for url in [
        "/",
        f"/tournaments/{t.id}",
        f"/tournaments/{t.id}/players",
        f"/tournaments/{t.id}/rounds/1",
        f"/tournaments/{t.id}/standings",
    ]:
        html = anon.get(url).get_data(as_text=True)
        assert "visitor-row-highlight" not in html
        assert "seat-chip-highlight" not in html
        assert "table-card-visitor" not in html
        assert "visitor-you-badge" not in html
        assert "tournament-card-visitor" not in html
        assert "round-visitor-table-pill" not in html
        assert "visitor-match-banner" not in html

    # Now set visitor cookie (and unlock in an editor client to verify result-entry form highlighting too)
    editor = app.test_client()
    editor.post(f"/tournaments/{t.id}/unlock", data={"password": "secret"})
    editor.post("/visitor/name", data={"visitor_name": "Jürgen Müller", "next": "/"})

    # 1. All tournaments overview
    ov_html = editor.get("/").get_data(as_text=True)
    assert "tournament-card-visitor" in ov_html
    assert f"👤 #{juergen.number}</span>" in ov_html
    assert "👤 Du spielst mit" not in ov_html
    assert f"/tournaments/{t.id}/my-tables" in ov_html

    # 2. Tournament dashboard
    dash_html = editor.get(f"/tournaments/{t.id}").get_data(as_text=True)
    assert "visitor-match-banner" in dash_html
    assert "round-visitor-table-pill" in dash_html
    assert "Meine Tische" in dash_html
    assert r1_table.name in dash_html

    # 3. Players view (with editable & readonly)
    players_html = editor.get(f"/tournaments/{t.id}/players").get_data(as_text=True)
    assert 'class="visitor-row-highlight"' in players_html
    assert 'class="visitor-you-badge" role="img" aria-label="Das bist du" title="Das bist du"><span class="visitor-you-icon" aria-hidden="true">👤</span></span>' in players_html
    assert ">Du<" not in players_html
    assert "badge-number-highlight" in players_html

    # 4. Round detail view (both completed results table and result entry form)
    round1_html = editor.get(f"/tournaments/{t.id}/rounds/1").get_data(as_text=True)
    assert "table-card-visitor" in round1_html
    assert "Dein Tisch" in round1_html
    assert "seat-chip-highlight" in round1_html
    assert '<span class="visitor-you-icon" aria-hidden="true">👤</span></span>' in round1_html
    assert ">Du<" not in round1_html
    assert round1_html.count("visitor-row-highlight") >= 2

    # 5. Round detail view for an open round (round 2)
    round2_html = editor.get(f"/tournaments/{t.id}/rounds/2").get_data(as_text=True)
    assert "table-card-visitor" in round2_html
    assert "Dein Tisch" in round2_html
    assert "seat-chip-highlight" in round2_html
    assert "visitor-row-highlight" in round2_html
    assert ">Du<" not in round2_html

    # 6. Standings view (player is rank 1)
    standings_html = editor.get(f"/tournaments/{t.id}/standings").get_data(as_text=True)
    assert "rank-first visitor-row-highlight" in standings_html
    assert 'class="visitor-you-badge no-print" role="img" aria-label="Das bist du" title="Das bist du"><span class="visitor-you-icon" aria-hidden="true">👤</span></span>' in standings_html
    assert ">Du<" not in standings_html

    # Verify read-only visitor also gets highlights without unlocking
    viewer = app.test_client()
    viewer.post("/visitor/name", data={"visitor_name": "jürgen müller", "next": "/"})
    viewer_r1 = viewer.get(f"/tournaments/{t.id}/rounds/1").get_data(as_text=True)
    assert "table-card-visitor" in viewer_r1
    assert "seat-chip-highlight" in viewer_r1
    assert "visitor-row-highlight" in viewer_r1
    assert "Ergebnis speichern" not in viewer_r1
