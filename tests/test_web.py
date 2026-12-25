"""Integration tests for Flask web UI, tournament creation, and workflows."""

import pytest
from src.config import Config
from src.domain.tournament import Tournament
from src.persistence.memory_repo import InMemoryTournamentRepository
from src.web.app import create_app


@pytest.fixture
def client():
    config = Config()
    config.STORAGE_TYPE = "memory"
    repo = InMemoryTournamentRepository()
    app = create_app(config=config, repository=repo)
    app.config["TESTING"] = True
    with app.test_client() as client:
        yield client


def test_tournaments_index_and_creation(client):
    # Initial page with no tournaments
    resp = client.get("/")
    assert resp.status_code == 200
    assert "Noch keine Turniere vorhanden" in resp.get_data(as_text=True)
    import datetime
    today_iso = datetime.date.today().isoformat()
    assert f'value="{today_iso}"' in resp.get_data(as_text=True)

    # Create tournament with name and date (Termin)
    resp = client.post(
        "/tournaments/new",
        data={
            "name": "Herbstturnier 2026",
            "date": "2026-10-24",
            "password": "geheim123",
            "password_confirm": "geheim123",
        },
        follow_redirects=True,
    )
    assert resp.status_code == 200
    content = resp.get_data(as_text=True)
    assert "Herbstturnier 2026" in content
    assert "24.10.2026" in content

    # Check that tournament appears on the overview page without displaying tournament ID
    resp = client.get("/tournaments")
    assert resp.status_code == 200
    assert "Herbstturnier 2026" in resp.get_data(as_text=True)
    assert "24.10.2026" in resp.get_data(as_text=True)
    assert "Spiele unvollständig" in resp.get_data(as_text=True)
    repo = client.application.extensions["repository"]
    t = repo.list_all()[0]
    assert f"ID: {t.id}" not in resp.get_data(as_text=True)

    # Dashboard cannot be accessed before games are entered (redirects to games)
    dash_resp = client.get(f"/tournaments/{t.id}")
    assert dash_resp.status_code == 302
    assert dash_resp.headers["Location"].endswith(f"/tournaments/{t.id}/games?wizard=1")

    # Enter games
    client.post(
        f"/tournaments/{t.id}/games",
        data={
            "game_1": "Game 1",
            "game_2": "Game 2",
            "game_3": "Game 3",
            "game_4": "Game 4",
        },
    )

    # Now dashboard can be accessed and does not display tournament ID
    dash_resp = client.get(f"/tournaments/{t.id}")
    assert dash_resp.status_code == 200
    assert "Turnier-ID" not in dash_resp.get_data(as_text=True)
    assert f"<code>{t.id}</code>" not in dash_resp.get_data(as_text=True)



def test_edit_and_delete_tournament(client):
    # Create tournament
    client.post(
        "/tournaments/new",
        data={
            "name": "Altes Turnier",
            "date": "2026-05-01",
            "password": "geheim123",
            "password_confirm": "geheim123",
        },
    )
    repo = client.application.extensions["repository"]
    t = repo.list_all()[0]
    t.set_all_games({1: "Spiel A", 2: "Spiel B", 3: "Spiel C", 4: "Spiel D"})
    repo.save(t)

    # Edit tournament
    resp = client.post(
        f"/tournaments/{t.id}/edit",
        data={"name": "Aktualisiertes Turnier", "date": "2026-05-02"},
        follow_redirects=True,
    )
    assert resp.status_code == 200
    assert "Aktualisiertes Turnier" in resp.get_data(as_text=True)
    assert "02.05.2026" in resp.get_data(as_text=True)

    # Delete tournament
    resp = client.post(f"/tournaments/{t.id}/delete", follow_redirects=True)
    assert resp.status_code == 200
    assert len(repo.list_all()) == 0


def test_players_crud_within_tournament(client):
    client.post(
        "/tournaments/new",
        data={
            "name": "Turnier 1",
            "date": "2026-10-24",
            "password": "geheim123",
            "password_confirm": "geheim123",
        },
    )
    repo = client.application.extensions["repository"]
    t = repo.list_all()[0]

    # Trying to add player before games are entered redirects to games
    blocked_resp = client.post(
        f"/tournaments/{t.id}/players/add",
        data={"number": "1", "name": "Alice"},
    )
    assert blocked_resp.status_code == 302
    assert blocked_resp.headers["Location"].endswith(f"/tournaments/{t.id}/games?wizard=1")

    # Enter games
    t.set_all_games({1: "Spiel 1", 2: "Spiel 2", 3: "Spiel 3", 4: "Spiel 4"})
    repo.save(t)

    # Add single player
    resp = client.post(
        f"/tournaments/{t.id}/players/add",
        data={"number": "1", "name": "Alice"},
        follow_redirects=True,
    )
    assert resp.status_code == 200
    html_content = resp.get_data(as_text=True)
    assert "Alice" in html_content
    assert "btn-icon-cloud" in html_content
    assert "💾" not in html_content

    # Bulk add players
    resp = client.post(
        f"/tournaments/{t.id}/players/bulk",
        data={"names": "Bob\nCharlie\nDavid\nEva\nFelix"},
        follow_redirects=True,
    )
    assert resp.status_code == 200
    content = resp.get_data(as_text=True)
    assert "Bob" in content
    assert "Felix" in content

    # Edit player
    resp = client.post(
        f"/tournaments/{t.id}/players/1/edit",
        data={"name": "Alice Wonderland"},
        follow_redirects=True,
    )
    assert resp.status_code == 200
    assert "Alice Wonderland" in resp.get_data(as_text=True)

    # Delete player
    resp = client.post(f"/tournaments/{t.id}/players/6/delete", follow_redirects=True)
    assert resp.status_code == 200
    assert "Felix" not in resp.get_data(as_text=True)


def test_games_configuration(client):
    client.post(
        "/tournaments/new",
        data={
            "name": "Turnier 1",
            "date": "2026-10-24",
            "password": "geheim123",
            "password_confirm": "geheim123",
        },
    )
    repo = client.application.extensions["repository"]
    t = repo.list_all()[0]

    # Post games without wizard and check redirect to tournament dashboard (overview)
    resp = client.post(
        f"/tournaments/{t.id}/games",
        data={
            "game_1": "Catan",
            "game_2": "Carcassonne",
            "game_3": "Azul",
            "game_4": "Wingspan",
        },
    )
    assert resp.status_code == 302
    assert resp.headers["Location"].endswith(f"/tournaments/{t.id}")

    # Follow redirect and verify dashboard contains success message
    follow_resp = client.get(resp.headers["Location"])
    assert follow_resp.status_code == 200
    assert "Spiele erfolgreich gespeichert" in follow_resp.get_data(as_text=True)

    resp = client.get(f"/tournaments/{t.id}/games")
    assert "Catan" in resp.get_data(as_text=True)
    assert "Wingspan" in resp.get_data(as_text=True)


def test_complete_tournament_flow(client):
    # 1. Create tournament
    client.post(
        "/tournaments/new",
        data={
            "name": "Meisterschaft 2026",
            "date": "2026-10-24",
            "password": "geheim123",
            "password_confirm": "geheim123",
        },
    )
    repo = client.application.extensions["repository"]
    t = repo.list_all()[0]

    # 2. Configure games (must be done before players / rounds!)
    client.post(
        f"/tournaments/{t.id}/games",
        data={
            "game_1": "Game A",
            "game_2": "Game B",
            "game_3": "Game C",
            "game_4": "Game D",
        },
    )

    # 3. Register 8 players
    for i in range(1, 9):
        client.post(
            f"/tournaments/{t.id}/players/add",
            data={"number": str(i), "name": f"Player {i}"},
        )

    # 4. Generate seating
    resp = client.post(f"/tournaments/{t.id}/rounds/generate", follow_redirects=True)
    assert resp.status_code == 200
    assert "Tischverteilung für alle 4 Runden erfolgreich berechnet" in resp.get_data(as_text=True)

    # Check dashboard: recalculate is now in danger zone, not top header action buttons
    dash_resp = client.get(f"/tournaments/{t.id}")
    dash_html = dash_resp.get_data(as_text=True)
    assert "Tischverteilung neu berechnen" in dash_html
    assert "danger-zone" in dash_html
    assert "Turnier-ID" not in dash_html

    # 5. View round 1
    resp = client.get(f"/tournaments/{t.id}/rounds/1")
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)
    assert "Tisch A" in html
    assert "Tisch B" in html

    # 6. Submit result for Table 1 (Tisch A)
    updated_t = repo.get(t.id)
    t1 = updated_t.rounds[1][0]
    p_nums = t1.player_numbers

    result_data = {
        f"rank_{p_nums[0]}": "1",
        f"score_{p_nums[0]}": "100",
        f"rank_{p_nums[1]}": "1",
        f"score_{p_nums[1]}": "100",
        f"rank_{p_nums[2]}": "3",
        f"score_{p_nums[2]}": "70",
        f"rank_{p_nums[3]}": "4",
        f"score_{p_nums[3]}": "50",
    }
    resp = client.post(
        f"/tournaments/{t.id}/rounds/1/tables/1/result",
        data=result_data,
        follow_redirects=True,
    )
    assert resp.status_code == 200
    assert "Ergebnisse für Tisch A (Runde 1) gespeichert" in resp.get_data(as_text=True)

    # Players page is now locked once results have been recorded
    players_locked_resp = client.get(f"/tournaments/{t.id}/players")
    assert players_locked_resp.status_code == 200
    players_locked_html = players_locked_resp.get_data(as_text=True)
    assert "Spielerseite gesperrt" in players_locked_html
    assert "Tisch A" in players_locked_html
    assert "Tisch B" in players_locked_html
    assert "Einzelnen Spieler hinzufügen" not in players_locked_html
    assert "btn-icon-delete" not in players_locked_html
    assert "btn-icon-cloud" not in players_locked_html

    # Attempting to add/edit/delete players via POST is blocked
    for post_url, post_data in [
        (f"/tournaments/{t.id}/players/add", {"number": "99", "name": "New"}),
        (f"/tournaments/{t.id}/players/bulk", {"names": "New1\nNew2"}),
        (f"/tournaments/{t.id}/players/1/edit", {"name": "Changed"}),
        (f"/tournaments/{t.id}/players/1/delete", {}),
    ]:
        block_resp = client.post(post_url, data=post_data, follow_redirects=True)
        assert "Die Spielerverwaltung ist gesperrt" in block_resp.get_data(as_text=True)

    # 7. Check standings
    resp = client.get(f"/tournaments/{t.id}/standings")
    assert resp.status_code == 200
    standings_html = resp.get_data(as_text=True)
    assert "Turnierwertung: Meisterschaft 2026" in standings_html
    assert "4,00" in standings_html

    # 8. Check exports
    wiki_resp = client.get(f"/tournaments/{t.id}/export/mediawiki")
    assert wiki_resp.status_code == 200
    assert wiki_resp.mimetype == "text/plain"
    wiki_text = wiki_resp.get_data(as_text=True)
    assert '{| class="wikitable sortable"' in wiki_text
    assert "! Platz !!" in wiki_text
    assert "! Rang !!" not in wiki_text
    assert "Gesamtpunkte" in wiki_text
    assert "4,00" in wiki_text
    assert "|}" in wiki_text

    csv_resp = client.get(f"/tournaments/{t.id}/export/csv")
    assert csv_resp.status_code == 404

    json_resp = client.get(f"/tournaments/{t.id}/export/json")
    assert json_resp.status_code == 200
    assert json_resp.mimetype == "application/json"


def test_guided_tournament_creation_wizard(client):
    # Step 1: Create tournament via POST /tournaments/new
    resp = client.post(
        "/tournaments/new",
        data={
            "name": "Wizard Cup",
            "date": "2026-11-15",
            "password": "geheim123",
            "password_confirm": "geheim123",
        },
    )
    assert resp.status_code == 302
    repo = client.application.extensions["repository"]
    t = repo.list_all()[0]
    assert resp.headers["Location"].endswith(f"/tournaments/{t.id}/games?wizard=1")

    # Step 2: User is guided to the Games step
    games_resp = client.get(resp.headers["Location"])
    assert games_resp.status_code == 200
    games_html = games_resp.get_data(as_text=True)
    assert "Schritt 2 von 3: Turnierspiele festlegen" in games_html
    assert "Wizard Cup" in games_html
    assert "15.11.2026" in games_html
    assert "Spiele speichern &amp; weiter zu den Spielern →" in games_html or "Spiele speichern & weiter zu den Spielern →" in games_html

    # Requirement checks: games are not prefilled, no skipping or cancel buttons
    assert 'value=""' in games_html
    assert "Spiele überspringen" not in games_html
    assert "Assistent beenden" not in games_html
    assert "Abbrechen" not in games_html

    # Cannot leave games step before games are entered
    skip_attempt = client.get(f"/tournaments/{t.id}/players")
    assert skip_attempt.status_code == 302
    assert skip_attempt.headers["Location"].endswith(f"/tournaments/{t.id}/games?wizard=1")

    # Cannot submit duplicate names
    dup_resp = client.post(
        f"/tournaments/{t.id}/games",
        data={
            "wizard": "1",
            "game_1": "Catan",
            "game_2": "catan",
            "game_3": "Azul",
            "game_4": "Wingspan",
        },
    )
    assert dup_resp.status_code == 200
    assert "Jedes Spiel muss anders heißen" in dup_resp.get_data(as_text=True)

    # Cannot submit whitespace-only names
    ws_resp = client.post(
        f"/tournaments/{t.id}/games",
        data={
            "wizard": "1",
            "game_1": "   ",
            "game_2": "Carcassonne",
            "game_3": "Azul",
            "game_4": "Wingspan",
        },
    )
    assert ws_resp.status_code == 200
    assert "darf nicht leer sein" in ws_resp.get_data(as_text=True)

    # Submit valid games in wizard mode
    resp_games_post = client.post(
        f"/tournaments/{t.id}/games",
        data={
            "wizard": "1",
            "game_1": "Die Siedler von Catan",
            "game_2": "Carcassonne",
            "game_3": "Azul",
            "game_4": "Wingspan",
        },
    )
    assert resp_games_post.status_code == 302
    assert resp_games_post.headers["Location"].endswith(f"/tournaments/{t.id}/players?wizard=1")

    # Step 3: User is guided to the Players step
    players_resp = client.get(resp_games_post.headers["Location"])
    assert players_resp.status_code == 200
    players_html = players_resp.get_data(as_text=True)
    assert "Schritt 3 von 3: Turnierteilnehmer erfassen" in players_html
    assert "Es werden noch mindestens" in players_html

    # Register players in wizard mode
    bulk_resp = client.post(
        f"/tournaments/{t.id}/players/bulk",
        data={
            "wizard": "1",
            "names": "Alice\nBob\nCharlie\nDiana",
        },
    )
    assert bulk_resp.status_code == 302
    assert bulk_resp.headers["Location"].endswith(f"/tournaments/{t.id}/players?wizard=1")

    # Inspect players page with registered players
    players_resp2 = client.get(bulk_resp.headers["Location"])
    players_html2 = players_resp2.get_data(as_text=True)
    assert "4 Spieler" in players_html2
    assert "Bereit zum Starten" in players_html2
    assert "Tische auslosen" in players_html2
    assert "Setup beenden & zum Dashboard" not in players_html2
    assert "btn-icon-delete" in players_html2

    # Finish wizard by calculating seating
    generate_resp = client.post(
        f"/tournaments/{t.id}/rounds/generate",
        data={"wizard": "1"},
        follow_redirects=True,
    )
    assert generate_resp.status_code == 200
    final_html = generate_resp.get_data(as_text=True)
    assert "Turnier-Setup erfolgreich abgeschlossen" in final_html
    assert "Runde 1" in final_html
    assert "Die Siedler von Catan" in final_html


def test_game_recording_mandatory_and_validation(client):
    # 1. Create a tournament
    client.post(
        "/tournaments/new",
        data={
            "name": "Sperr-Turnier",
            "date": "2026-10-30",
            "password": "geheim123",
            "password_confirm": "geheim123",
        },
    )
    repo = client.application.extensions["repository"]
    t = repo.list_all()[0]

    # Verify that trying to access any subroute redirects to games
    for route in [
        f"/tournaments/{t.id}",
        f"/tournaments/{t.id}/players",
        f"/tournaments/{t.id}/rounds/1",
        f"/tournaments/{t.id}/standings",
        f"/tournaments/{t.id}/export/mediawiki",
        f"/tournaments/{t.id}/export/json",
    ]:
        resp = client.get(route)
        assert resp.status_code == 302, f"Expected 302 for {route}"
        assert resp.headers["Location"].endswith(f"/tournaments/{t.id}/games?wizard=1")

    # Verify navbar on games page only shows games (Pflicht), no overview/players/rounds/standings
    games_resp = client.get(f"/tournaments/{t.id}/games")
    games_html = games_resp.get_data(as_text=True)
    assert "Spiele erfassen (Pflicht)" in games_html
    assert f"/tournaments/{t.id}/players" not in games_html
    assert f"/tournaments/{t.id}/standings" not in games_html
    assert "Spiele überspringen" not in games_html
    assert "Abbrechen" not in games_html

    # Cannot save if any game is empty or pure whitespace
    resp_empty = client.post(
        f"/tournaments/{t.id}/games",
        data={
            "game_1": "Catan",
            "game_2": "   ",
            "game_3": "Azul",
            "game_4": "Wingspan",
        },
    )
    assert resp_empty.status_code == 200
    assert "darf nicht leer sein" in resp_empty.get_data(as_text=True)
    assert 'value="Catan"' in resp_empty.get_data(as_text=True)

    # Cannot save if games have duplicate names (case-insensitive and trimmed)
    resp_dup = client.post(
        f"/tournaments/{t.id}/games",
        data={
            "game_1": "  Catan  ",
            "game_2": "catan",
            "game_3": "Azul",
            "game_4": "Wingspan",
        },
    )
    assert resp_dup.status_code == 200
    assert "Jedes Spiel muss anders heißen" in resp_dup.get_data(as_text=True)

    # Games with spaces between words are allowed, leading/trailing whitespace trimmed
    resp_ok = client.post(
        f"/tournaments/{t.id}/games",
        data={
            "wizard": "1",
            "game_1": "  Stone Age  ",
            "game_2": "Castle Combo",
            "game_3": "Rajas of the Ganges",
            "game_4": "Kingdomino",
        },
    )
    assert resp_ok.status_code == 302
    assert resp_ok.headers["Location"].endswith(f"/tournaments/{t.id}/players?wizard=1")

    # Verify games were trimmed and stored in repo
    updated_t = repo.get(t.id)
    assert updated_t.get_game(1).name == "Stone Age"
    assert updated_t.get_game(2).name == "Castle Combo"
    assert updated_t.get_game(3).name == "Rajas of the Ganges"
    assert updated_t.get_game(4).name == "Kingdomino"
    assert updated_t.has_all_games() is True

    # Now subroutes can be accessed
    assert client.get(f"/tournaments/{t.id}").status_code == 200
    assert client.get(f"/tournaments/{t.id}/players").status_code == 200


def test_mobile_view_markup_and_assets(client):
    # Static nav script is served
    js_resp = client.get("/static/js/nav.js")
    assert js_resp.status_code == 200
    assert "updateNavLayout" in js_resp.get_data(as_text=True)

    # Create and configure a tournament with players and seating
    client.post(
        "/tournaments/new",
        data={
            "name": "Mobil-Cup 2026",
            "date": "2026-12-22",
            "password": "geheim123",
            "password_confirm": "geheim123",
        },
    )
    repo = client.application.extensions["repository"]
    t = repo.list_all()[0]
    client.post(
        f"/tournaments/{t.id}/games",
        data={
            "game_1": "Catan",
            "game_2": "Carcassonne",
            "game_3": "Azul",
            "game_4": "Wingspan",
        },
    )
    for i in range(1, 5):
        client.post(
            f"/tournaments/{t.id}/players/add",
            data={"number": str(i), "name": f"Spieler {i}"},
        )
    client.post(f"/tournaments/{t.id}/rounds/generate")

    # Overview has viewport-fit=cover and single adaptive popover nav
    index_html = client.get("/").get_data(as_text=True)
    assert "viewport-fit=cover" in index_html
    assert 'aria-label="Hauptnavigation"' in index_html
    assert 'popovertarget="site-menu"' in index_html
    assert 'id="site-menu" class="site-menu" popover="auto"' in index_html
    assert 'aria-current="page"' in index_html
    assert "/static/js/nav.js" in index_html

    # Players table has accessible scroll region and data-label attributes
    players_html = client.get(f"/tournaments/{t.id}/players").get_data(as_text=True)
    assert 'role="region"' in players_html
    assert 'tabindex="0"' in players_html
    assert 'data-label="Catan"' in players_html
    assert 'data-label="Punkte bisher"' in players_html
    assert 'min-width: 260px;' not in players_html

    # Standings table has accessible scroll region and data-label attributes
    standings_html = client.get(f"/tournaments/{t.id}/standings").get_data(as_text=True)
    assert 'role="region"' in standings_html
    assert 'data-label="Wingspan"' in standings_html
    assert 'data-label="Gesamt"' in standings_html
    assert '>Platz</th>' in standings_html
    assert '>Rang</th>' not in standings_html
    assert 'aria-current="page"' in standings_html

    # Round detail marks active round in nav submenu & tabs and labels form cells
    round_html = client.get(f"/tournaments/{t.id}/rounds/2").get_data(as_text=True)
    assert 'id="rounds-submenu"' in round_html
    assert 'aria-controls="rounds-submenu"' in round_html
    assert 'aria-label="Rundenauswahl"' in round_html
    assert 'aria-current="page"' in round_html
    assert 'data-label="Platz"' in round_html
    assert 'Platz (Rang)' not in round_html
    assert '– Platz –' in round_html
    assert '– Rang –' not in round_html
    assert 'data-label="Spielpunkte (opt.)"' in round_html


def test_table_result_inconsistency_warnings(client):
    client.post(
        "/tournaments/new",
        data={
            "name": "Konsistenz-Cup 2026",
            "date": "2026-12-22",
            "password": "geheim123",
            "password_confirm": "geheim123",
        },
    )
    repo = client.application.extensions["repository"]
    t = repo.list_all()[0]
    client.post(
        f"/tournaments/{t.id}/games",
        data={
            "game_1": "Catan",
            "game_2": "Carcassonne",
            "game_3": "Azul",
            "game_4": "Wingspan",
        },
    )
    for i in range(1, 5):
        client.post(
            f"/tournaments/{t.id}/players/add",
            data={"number": str(i), "name": f"Spieler {i}"},
        )
    client.post(f"/tournaments/{t.id}/rounds/generate")

    t = repo.get(t.id)
    p_nums = t.rounds[1][0].player_numbers
    result_url = f"/tournaments/{t.id}/rounds/1/tables/1/result"

    # 1. Consistent result with tiebreaker -> saved, no warning
    resp = client.post(
        result_url,
        data={
            f"rank_{p_nums[0]}": "1",
            f"score_{p_nums[0]}": "100",
            f"rank_{p_nums[1]}": "2",
            f"score_{p_nums[1]}": "100",
            f"rank_{p_nums[2]}": "3",
            f"score_{p_nums[2]}": "80",
            f"rank_{p_nums[3]}": "4",
            f"score_{p_nums[3]}": "60",
        },
        follow_redirects=True,
    )
    html = resp.get_data(as_text=True)
    assert "alert-success" in html
    assert "alert-warning" not in html

    # 2. Consistently ascending scores (low-score-wins game) -> saved, no warning
    resp = client.post(
        result_url,
        data={
            f"rank_{p_nums[0]}": "1",
            f"score_{p_nums[0]}": "10",
            f"rank_{p_nums[1]}": "2",
            f"score_{p_nums[1]}": "25",
            f"rank_{p_nums[2]}": "3",
            f"score_{p_nums[2]}": "40",
            f"rank_{p_nums[3]}": "4",
            f"score_{p_nums[3]}": "60",
        },
        follow_redirects=True,
    )
    html = resp.get_data(as_text=True)
    assert "alert-success" in html
    assert "alert-warning" not in html

    # 2b. Unique ranks without raw scores -> saved, no warning
    resp = client.post(
        result_url,
        data={
            f"rank_{p_nums[0]}": "1",
            f"rank_{p_nums[1]}": "2",
            f"rank_{p_nums[2]}": "3",
            f"rank_{p_nums[3]}": "4",
        },
        follow_redirects=True,
    )
    html = resp.get_data(as_text=True)
    assert "alert-success" in html
    assert "alert-warning" not in html

    # 2c. Tie with identical raw scores -> saved, no warning
    resp = client.post(
        result_url,
        data={
            f"rank_{p_nums[0]}": "1",
            f"score_{p_nums[0]}": "100",
            f"rank_{p_nums[1]}": "1",
            f"score_{p_nums[1]}": "100",
            f"rank_{p_nums[2]}": "3",
            f"score_{p_nums[2]}": "80",
            f"rank_{p_nums[3]}": "4",
            f"score_{p_nums[3]}": "60",
        },
        follow_redirects=True,
    )
    html = resp.get_data(as_text=True)
    assert "alert-success" in html
    assert "alert-warning" not in html

    # 2d. Tie without raw scores -> saved AND warning shown
    resp = client.post(
        result_url,
        data={
            f"rank_{p_nums[0]}": "1",
            f"rank_{p_nums[1]}": "1",
            f"rank_{p_nums[2]}": "3",
            f"rank_{p_nums[3]}": "4",
        },
        follow_redirects=True,
    )
    html = resp.get_data(as_text=True)
    assert "alert-success" in html
    assert "alert-warning" in html
    assert "Fehlende Spielpunkte bei Gleichstand" in html
    assert "Platz 1" in html

    # 2e. Tie with partial raw scores -> saved AND warning shown
    resp = client.post(
        result_url,
        data={
            f"rank_{p_nums[0]}": "1",
            f"score_{p_nums[0]}": "100",
            f"rank_{p_nums[1]}": "1",
            f"score_{p_nums[1]}": "",
            f"rank_{p_nums[2]}": "3",
            f"score_{p_nums[2]}": "80",
            f"rank_{p_nums[3]}": "4",
            f"score_{p_nums[3]}": "60",
        },
        follow_redirects=True,
    )
    html = resp.get_data(as_text=True)
    assert "alert-success" in html
    assert "alert-warning" in html
    assert "Unvollständige Spielpunkte bei Gleichstand" in html
    assert "Platz 1" in html

    # 3. Inconsistent ranks (2, 2, 3, 4) -> still saved AND warning shown
    resp = client.post(
        result_url,
        data={
            f"rank_{p_nums[0]}": "2",
            f"rank_{p_nums[1]}": "2",
            f"rank_{p_nums[2]}": "3",
            f"rank_{p_nums[3]}": "4",
        },
        follow_redirects=True,
    )
    html = resp.get_data(as_text=True)
    assert "alert-success" in html
    assert "alert-warning" in html
    assert "Hinweis (Tisch A):" in html
    assert "erwartet: 1, 1, 3, 4" in html
    assert repo.get(t.id).rounds[1][0].is_completed is True

    # 4. Inconsistent ranks (1, 1, 2, 3) -> still saved AND warning shown
    resp = client.post(
        result_url,
        data={
            f"rank_{p_nums[0]}": "1",
            f"rank_{p_nums[1]}": "1",
            f"rank_{p_nums[2]}": "2",
            f"rank_{p_nums[3]}": "3",
        },
        follow_redirects=True,
    )
    html = resp.get_data(as_text=True)
    assert "alert-success" in html
    assert "alert-warning" in html
    assert "übersprungen" in html
    assert "erwartet: 1, 1, 3, 4" in html

    # 5. Inconsistent raw scores (partial + different on same rank + contradictory order)
    resp = client.post(
        result_url,
        data={
            f"rank_{p_nums[0]}": "1",
            f"score_{p_nums[0]}": "80",
            f"rank_{p_nums[1]}": "1",
            f"score_{p_nums[1]}": "120",
            f"rank_{p_nums[2]}": "3",
            f"score_{p_nums[2]}": "50",
            f"rank_{p_nums[3]}": "4",
            f"score_{p_nums[3]}": "",
        },
        follow_redirects=True,
    )
    html = resp.get_data(as_text=True)
    assert "alert-success" in html
    assert "Unvollständige Spielpunkte: Nur für 3 von 4 Spielern" in html
    assert "Auf Platz 1 wurden unterschiedliche Spielpunkte eingetragen (80, 120)" in html
    # Also test contradictory order across distinct ranks
    resp = client.post(
        result_url,
        data={
            f"rank_{p_nums[0]}": "1",
            f"score_{p_nums[0]}": "80",
            f"rank_{p_nums[1]}": "2",
            f"score_{p_nums[1]}": "120",
            f"rank_{p_nums[2]}": "3",
            f"score_{p_nums[2]}": "50",
            f"rank_{p_nums[3]}": "4",
            f"score_{p_nums[3]}": "30",
        },
        follow_redirects=True,
    )
    html = resp.get_data(as_text=True)
    assert "alert-success" in html
    assert "Reihenfolge der Spielpunkte widerspricht den vergebenen Plätzen" in html

    # 6. Technically invalid inputs (rank=99 or score=nan) -> rejected with alert-danger, not saved
    client.post(f"/tournaments/{t.id}/rounds/1/tables/1/clear")
    assert repo.get(t.id).rounds[1][0].is_completed is False

    resp = client.post(
        result_url,
        data={
            f"rank_{p_nums[0]}": "99",
            f"rank_{p_nums[1]}": "2",
            f"rank_{p_nums[2]}": "3",
            f"rank_{p_nums[3]}": "4",
        },
        follow_redirects=True,
    )
    html = resp.get_data(as_text=True)
    assert "alert-danger" in html
    assert "Ungültige Platzierung" in html
    assert repo.get(t.id).rounds[1][0].is_completed is False

    resp = client.post(
        result_url,
        data={
            f"rank_{p_nums[0]}": "1",
            f"score_{p_nums[0]}": "nan",
            f"rank_{p_nums[1]}": "2",
            f"rank_{p_nums[2]}": "3",
            f"rank_{p_nums[3]}": "4",
        },
        follow_redirects=True,
    )
    html = resp.get_data(as_text=True)
    assert "alert-danger" in html
    assert "Ungültige Spielpunkte" in html
    assert repo.get(t.id).rounds[1][0].is_completed is False


def test_dashboard_optimal_table_size_only_for_four_player_tables(client):
    repo = client.application.extensions["repository"]

    def make_dashboard_html(player_count: int, with_rounds: bool) -> str:
        t = Tournament(
            name=f"Turnier {player_count}p {with_rounds}",
            date="2026-12-23",
        )
        t.set_all_games({1: "Spiel 1", 2: "Spiel 2", 3: "Spiel 3", 4: "Spiel 4"})
        for i in range(1, player_count + 1):
            t.add_player(i, f"Spieler {i}")
        if with_rounds:
            t.generate_seating_plan(seed=42, iterations=10)
        repo.save(t)
        resp = client.get(f"/tournaments/{t.id}")
        assert resp.status_code == 200
        return resp.get_data(as_text=True)

    # 1. 0 and 5 players (no rounds): warning shown, no optimal message
    for count in (0, 5):
        html = make_dashboard_html(count, with_rounds=False)
        assert "Min. 6 Spieler empfohlen" in html
        assert "Optimale Tischgröße" not in html

    # 2. 6 players (without and with generated rounds: two 3-player tables): neither message
    for with_rounds in (False, True):
        html = make_dashboard_html(6, with_rounds=with_rounds)
        assert "Min. 6 Spieler empfohlen" not in html
        assert "Optimale Tischgröße" not in html

    # 3. 7 players (with generated rounds: one 4-player, one 3-player): neither message
    html = make_dashboard_html(7, with_rounds=True)
    assert "Min. 6 Spieler empfohlen" not in html
    assert "Optimale Tischgröße" not in html

    # 4. 8 players (without and with generated rounds: two 4-player tables): optimal shown
    for with_rounds in (False, True):
        html = make_dashboard_html(8, with_rounds=with_rounds)
        assert "Optimale Tischgröße" in html
        assert "Min. 6 Spieler empfohlen" not in html

    # 5. 4 players (with generated rounds: one 4-player table): optimal shown
    html = make_dashboard_html(4, with_rounds=True)
    assert "Optimale Tischgröße" in html
    assert "Min. 6 Spieler empfohlen" not in html

    # 6. 3 players (with generated rounds: one 3-player table): neither message
    html = make_dashboard_html(3, with_rounds=True)
    assert "Min. 6 Spieler empfohlen" not in html
    assert "Optimale Tischgröße" not in html


def test_standings_and_exports_first_place_tiebreaker(client):
    from src.domain.table import Seat, Table

    repo = client.application.extensions["repository"]
    t = Tournament(name="DV-Cup 2026", date="2026-12-23")
    t.set_all_games({1: "Catan", 2: "Azul", 3: "Carcassonne", 4: "Wingspan"})
    for idx, name in enumerate(["Anna", "Bernd", "Clara", "David", "Eva", "Felix"], start=1):
        t.add_player(idx, name)

    t.rounds[1] = [
        Table(1, 1, 3, [Seat(1, 1), Seat(2, 2), Seat(3, 3)]),
        Table(2, 1, 3, [Seat(1, 4), Seat(2, 5), Seat(3, 6)]),
    ]
    t.rounds[2] = [
        Table(1, 2, 3, [Seat(1, 1), Seat(2, 4), Seat(3, 6)]),
        Table(2, 2, 3, [Seat(1, 2), Seat(2, 3), Seat(3, 5)]),
    ]
    # Round 1: Anna beats Bernd directly (5 vs 3)
    t.record_table_result(1, 1, [(1, 1, None), (2, 2, None), (3, 3, None)])
    t.record_table_result(1, 2, [(4, 1, None), (5, 2, None), (6, 3, None)])
    # Round 2: Anna=3, Bernd=5 -> both 8,00 total
    t.record_table_result(2, 1, [(1, 2, None), (4, 3, None), (6, 1, None)])
    t.record_table_result(2, 2, [(2, 1, None), (3, 2, None), (5, 3, None)])
    repo.save(t)

    # Standings page shows DV badge, tooltip, footnote and order Anna (1) before Bernd (2)
    resp = client.get(f"/tournaments/{t.id}/standings")
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)
    assert "tiebreaker-badge-win" in html
    assert ">DV</span>" in html
    assert "Direkter Vergleich um Platz 1 gewonnen (Bilanz 1:0)" in html
    assert "Direkter Vergleich um Platz 1 gegen Anna verloren (Bilanz 0:1)" in html
    assert "standings-tiebreaker-note" in html
    assert "Bei Punktegleichstand um Platz 1 (8,00 Pkt.) entschied der direkte Vergleich: Anna (1:0) vor Bernd (0:1)." in html
    assert html.index("Anna") < html.index("Bernd")

    # MediaWiki export reflects decided ranks while keeping existing columns
    wiki_resp = client.get(f"/tournaments/{t.id}/export/mediawiki")
    assert wiki_resp.status_code == 200
    wiki = wiki_resp.get_data(as_text=True)
    assert "! Platz !! Nr. !! Name !! Catan !! Azul !! Carcassonne !! Wingspan !! Gesamtpunkte" in wiki
    assert "| 1 || 1 || Anna ||" in wiki
    assert "| 2 || 2 || Bernd ||" in wiki

    # my-tables page displays DV badge for Anna
    client.post("/visitor/name", data={"visitor_name": "Anna", "next": f"/tournaments/{t.id}/my-tables"})
    my_resp = client.get(f"/tournaments/{t.id}/my-tables")
    assert my_resp.status_code == 200
    my_html = my_resp.get_data(as_text=True)
    assert "Platz 1" in my_html
    assert "tiebreaker-badge-win" in my_html
    assert ">DV</span>" in my_html

    # Undecided tie (no head-to-head meeting) -> no DV badge, no footnote, both rank 1
    t2 = Tournament(name="Geteilt-Cup 2026", date="2026-12-23")
    t2.set_all_games({1: "Catan", 2: "Azul", 3: "Carcassonne", 4: "Wingspan"})
    for idx, name in enumerate(["Anna", "Bernd", "Clara", "David", "Eva", "Felix"], start=1):
        t2.add_player(idx, name)
    t2.rounds[1] = [
        Table(1, 1, 3, [Seat(1, 1), Seat(2, 3), Seat(3, 5)]),
        Table(2, 1, 3, [Seat(1, 2), Seat(2, 4), Seat(3, 6)]),
    ]
    t2.record_table_result(1, 1, [(1, 1, None), (3, 2, None), (5, 3, None)])
    t2.record_table_result(1, 2, [(2, 1, None), (4, 2, None), (6, 3, None)])
    repo.save(t2)

    resp2 = client.get(f"/tournaments/{t2.id}/standings")
    assert resp2.status_code == 200
    html2 = resp2.get_data(as_text=True)
    assert "tiebreaker-badge" not in html2
    assert "standings-tiebreaker-note" not in html2
    assert html2.count("rank-first") == 2




