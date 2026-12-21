"""Integration tests for tournament password protection, read-only UI, and rate limiting."""

import json
import pytest

from src.config import Config
from src.domain.tournament import Tournament
from src.persistence.memory_repo import InMemoryTournamentRepository
from src.web.app import create_app
from src.web.auth import UnlockRateLimiter


@pytest.fixture
def app_and_repo():
    config = Config()
    config.STORAGE_TYPE = "memory"
    config.SECRET_KEY = "test-secret-key"
    config.ADMIN_PASSWORD_HASH = None
    repo = InMemoryTournamentRepository()
    app = create_app(config=config, repository=repo)
    app.config["TESTING"] = True
    return app, repo


def create_configured_tournament(client, repo, name="Schutz-Turnier", password="secret-password"):
    resp = client.post(
        "/tournaments/new",
        data={
            "name": name,
            "date": "2026-12-21",
            "password": password,
            "password_confirm": password,
        },
    )
    assert resp.status_code == 302
    t = next(item for item in repo.list_all() if item.name == name)

    # Configure games
    client.post(
        f"/tournaments/{t.id}/games",
        data={
            "game_1": "Catan",
            "game_2": "Carcassonne",
            "game_3": "Azul",
            "game_4": "Wingspan",
        },
    )

    # Register 4 players
    for i in range(1, 5):
        client.post(
            f"/tournaments/{t.id}/players/add",
            data={"number": str(i), "name": f"Spieler {i}"},
        )

    # Generate seating
    client.post(f"/tournaments/{t.id}/rounds/generate")
    return repo.get(t.id)


def test_creation_requires_valid_password_and_hides_hash_from_export(app_and_repo):
    app, repo = app_and_repo
    client = app.test_client()

    # Missing password
    r1 = client.post(
        "/tournaments/new",
        data={"name": "Ohne PW", "date": "2026-12-21", "password": "", "password_confirm": ""},
    )
    assert r1.status_code == 200
    assert "Passwort darf nicht leer sein" in r1.get_data(as_text=True)
    assert repo.list_all() == []

    # Too short password
    r2 = client.post(
        "/tournaments/new",
        data={"name": "Kurz PW", "date": "2026-12-21", "password": "abc", "password_confirm": "abc"},
    )
    assert r2.status_code == 200
    assert "mindestens 4 Zeichen" in r2.get_data(as_text=True)
    assert 'value="Kurz PW"' in r2.get_data(as_text=True)
    assert repo.list_all() == []

    # Mismatch
    r3 = client.post(
        "/tournaments/new",
        data={
            "name": "Mismatch PW",
            "date": "2026-12-21",
            "password": "password1",
            "password_confirm": "password2",
        },
    )
    assert r3.status_code == 200
    assert "stimmen nicht überein" in r3.get_data(as_text=True)
    assert repo.list_all() == []

    # Valid creation stores scrypt hash and unlocks creator session
    t = create_configured_tournament(client, repo, password="super-secret-pw")
    assert t.has_password is True
    assert t.password_hash.startswith("scrypt:")
    assert "super-secret-pw" not in t.password_hash

    # Public JSON export must not expose password_hash or plaintext
    export_resp = client.get(f"/tournaments/{t.id}/export/json")
    assert export_resp.status_code == 200
    export_text = export_resp.get_data(as_text=True)
    assert "password_hash" not in export_text
    assert "super-secret-pw" not in export_text
    assert t.password_hash not in export_text
    assert json.loads(export_text)["name"] == t.name


def test_locked_viewer_readonly_ui_and_403_on_all_mutating_endpoints(app_and_repo):
    app, repo = app_and_repo
    creator = app.test_client()
    t = create_configured_tournament(creator, repo)

    # Record a result for table 1 so completed-table actions exist
    table1 = t.rounds[1][0]
    p_nums = table1.player_numbers
    creator.post(
        f"/tournaments/{t.id}/rounds/1/tables/1/result",
        data={
            f"rank_{p_nums[0]}": "1",
            f"rank_{p_nums[1]}": "2",
            f"rank_{p_nums[2]}": "3",
            f"rank_{p_nums[3]}": "4",
        },
    )

    viewer = app.test_client()

    # All GET routes remain publicly accessible
    for url in [
        "/",
        f"/tournaments/{t.id}",
        f"/tournaments/{t.id}/games",
        f"/tournaments/{t.id}/players",
        f"/tournaments/{t.id}/rounds/1",
        f"/tournaments/{t.id}/rounds/2",
        f"/tournaments/{t.id}/standings",
        f"/tournaments/{t.id}/export/mediawiki",
        f"/tournaments/{t.id}/export/json",
    ]:
        resp = viewer.get(url)
        assert resp.status_code == 200, f"Expected 200 for {url}, got {resp.status_code}"

    # Verify read-only UI across pages
    overview_html = viewer.get("/").get_data(as_text=True)
    assert "Schreibgeschützt" in overview_html
    assert f"/tournaments/{t.id}/delete" not in overview_html

    dash_html = viewer.get(f"/tournaments/{t.id}").get_data(as_text=True)
    assert "Schreibgeschützter Modus" in dash_html
    assert "unlock-modal" in dash_html
    assert "Entsperren" in dash_html
    assert "Daten bearbeiten" not in dash_html
    assert "Passwort ändern" not in dash_html
    assert "danger-zone" not in dash_html
    assert "Spiele ansehen" in dash_html

    games_html = viewer.get(f"/tournaments/{t.id}/games").get_data(as_text=True)
    assert "Catan" in games_html
    assert "games-readonly-list" in games_html
    assert "Spiele speichern" not in games_html

    players_html = viewer.get(f"/tournaments/{t.id}/players").get_data(as_text=True)
    assert "Spieler 1" in players_html
    assert "Einzelnen Spieler hinzufügen" not in players_html
    assert "btn-icon-delete" not in players_html
    assert "btn-icon-cloud" not in players_html

    round1_html = viewer.get(f"/tournaments/{t.id}/rounds/1").get_data(as_text=True)
    assert "Ergebnis bearbeiten" not in round1_html
    assert "Zurücksetzen" not in round1_html
    assert "Ergebnis speichern" not in round1_html

    round2_html = viewer.get(f"/tournaments/{t.id}/rounds/2").get_data(as_text=True)
    assert "Noch kein Ergebnis eingetragen." in round2_html
    assert "Ergebnis speichern" not in round2_html

    # Snapshot state before attempting unauthorized writes
    before_dict = repo.get(t.id).to_dict(include_secrets=True)

    # All 11 mutating endpoints must return 403 Forbidden
    mutating_requests = [
        (f"/tournaments/{t.id}/edit", {"name": "Hacked", "date": "2026-01-01"}),
        (f"/tournaments/{t.id}/delete", {}),
        (
            f"/tournaments/{t.id}/password",
            {
                "current_password": "secret-password",
                "new_password": "new-password",
                "new_password_confirm": "new-password",
            },
        ),
        (
            f"/tournaments/{t.id}/games",
            {"game_1": "X", "game_2": "Y", "game_3": "Z", "game_4": "W"},
        ),
        (f"/tournaments/{t.id}/players/add", {"number": "99", "name": "Intruder"}),
        (f"/tournaments/{t.id}/players/bulk", {"names": "Bad1\nBad2"}),
        (f"/tournaments/{t.id}/players/1/edit", {"name": "Hacked Player"}),
        (f"/tournaments/{t.id}/players/1/delete", {}),
        (f"/tournaments/{t.id}/rounds/generate", {}),
        (
            f"/tournaments/{t.id}/rounds/2/tables/1/result",
            {
                f"rank_{p_nums[0]}": "1",
                f"rank_{p_nums[1]}": "2",
                f"rank_{p_nums[2]}": "3",
                f"rank_{p_nums[3]}": "4",
            },
        ),
        (f"/tournaments/{t.id}/rounds/1/tables/1/clear", {}),
    ]

    for endpoint, payload in mutating_requests:
        resp = viewer.post(endpoint, data=payload)
        assert resp.status_code == 403, f"Expected 403 for {endpoint}, got {resp.status_code}"
        assert "403 – Schreibgeschützt" in resp.get_data(as_text=True)

    # Verify nothing changed in the repository
    assert repo.get(t.id).to_dict(include_secrets=True) == before_dict


def test_unlock_lock_isolation_and_open_redirect_protection(app_and_repo):
    app, repo = app_and_repo
    creator = app.test_client()
    t_a = create_configured_tournament(creator, repo, name="Turnier A", password="pw-alpha")
    t_b = create_configured_tournament(creator, repo, name="Turnier B", password="pw-beta")

    viewer = app.test_client()

    # Wrong password keeps tournament locked
    bad_resp = viewer.post(
        f"/tournaments/{t_a.id}/unlock",
        data={"password": "wrong", "next": f"/tournaments/{t_a.id}/games"},
        follow_redirects=True,
    )
    assert bad_resp.status_code == 200
    assert "Falsches Passwort" in bad_resp.get_data(as_text=True)
    assert viewer.post(f"/tournaments/{t_a.id}/edit", data={"name": "Nope"}).status_code == 403

    # Open redirect attempts fall back safely to dashboard
    for evil_next in ["https://evil.example/phish", "//evil.example/phish", "/\\evil.example"]:
        redir_resp = viewer.post(
            f"/tournaments/{t_a.id}/unlock",
            data={"password": "pw-alpha", "next": evil_next},
        )
        assert redir_resp.status_code == 302
        assert redir_resp.headers["Location"].endswith(f"/tournaments/{t_a.id}")

    # Tournament A is unlocked, Tournament B remains locked (isolation)
    assert viewer.post(
        f"/tournaments/{t_a.id}/edit",
        data={"name": "Turnier A Neu", "date": "2026-12-22"},
    ).status_code == 302
    assert repo.get(t_a.id).name == "Turnier A Neu"
    assert viewer.post(
        f"/tournaments/{t_b.id}/edit",
        data={"name": "Turnier B Hack", "date": "2026-12-22"},
    ).status_code == 403
    assert repo.get(t_b.id).name == "Turnier B"

    # Locking Tournament A revokes edit rights immediately
    lock_resp = viewer.post(f"/tournaments/{t_a.id}/lock", follow_redirects=True)
    assert lock_resp.status_code == 200
    assert "wieder schreibgeschützt" in lock_resp.get_data(as_text=True)
    assert viewer.post(f"/tournaments/{t_a.id}/edit", data={"name": "After Lock"}).status_code == 403


def test_unlock_incomplete_tournament_does_not_redirect_loop(app_and_repo):
    app, repo = app_and_repo
    creator = app.test_client()
    creator.post(
        "/tournaments/new",
        data={
            "name": "Incomplete",
            "date": "2026-12-21",
            "password": "init-pw",
            "password_confirm": "init-pw",
        },
    )
    t = repo.list_all()[0]

    viewer = app.test_client()
    # POST to games while locked must return 403 (not 302 wizard redirect)
    assert viewer.post(
        f"/tournaments/{t.id}/games",
        data={"game_1": "A", "game_2": "B", "game_3": "C", "game_4": "D"},
    ).status_code == 403

    # Unlocking an incomplete tournament works directly
    unlock_resp = viewer.post(
        f"/tournaments/{t.id}/unlock",
        data={"password": "init-pw", "next": f"/tournaments/{t.id}/games"},
    )
    assert unlock_resp.status_code == 302
    assert unlock_resp.headers["Location"].endswith(f"/tournaments/{t.id}/games")

    # Now viewer can save games
    save_resp = viewer.post(
        f"/tournaments/{t.id}/games",
        data={"game_1": "A", "game_2": "B", "game_3": "C", "game_4": "D"},
    )
    assert save_resp.status_code == 302
    assert repo.get(t.id).has_all_games() is True


def test_change_password_invalidates_other_sessions(app_and_repo):
    app, repo = app_and_repo
    session_a = app.test_client()
    session_b = app.test_client()

    t = create_configured_tournament(session_a, repo, password="old-password")
    old_hash = t.password_hash

    # Session B unlocks with old password
    session_b.post(f"/tournaments/{t.id}/unlock", data={"password": "old-password"})
    assert session_b.post(f"/tournaments/{t.id}/edit", data={"name": "By B"}).status_code == 302

    # Wrong current password rejected
    wrong_cur = session_a.post(
        f"/tournaments/{t.id}/password",
        data={
            "current_password": "wrong",
            "new_password": "new-password",
            "new_password_confirm": "new-password",
        },
        follow_redirects=True,
    )
    assert "aktuelle Passwort ist nicht korrekt" in wrong_cur.get_data(as_text=True)
    assert repo.get(t.id).password_hash == old_hash

    # Mismatched / too short new password rejected
    short_resp = session_a.post(
        f"/tournaments/{t.id}/password",
        data={
            "current_password": "old-password",
            "new_password": "12",
            "new_password_confirm": "12",
        },
        follow_redirects=True,
    )
    assert "mindestens 4 Zeichen" in short_resp.get_data(as_text=True)
    assert repo.get(t.id).password_hash == old_hash

    # Valid password change rotates hash and keeps session A unlocked
    ok_resp = session_a.post(
        f"/tournaments/{t.id}/password",
        data={
            "current_password": "old-password",
            "new_password": "new-password",
            "new_password_confirm": "new-password",
        },
        follow_redirects=True,
    )
    assert "erfolgreich geändert" in ok_resp.get_data(as_text=True)
    updated_t = repo.get(t.id)
    assert updated_t.password_hash != old_hash
    assert updated_t.verify_password("new-password") is True
    assert updated_t.verify_password("old-password") is False

    # Session A stays unlocked
    assert session_a.post(f"/tournaments/{t.id}/edit", data={"name": "By A"}).status_code == 302

    # Session B is immediately invalidated
    assert session_b.post(f"/tournaments/{t.id}/edit", data={"name": "By B again"}).status_code == 403

    # Old password no longer unlocks; new password does
    session_b.post(f"/tournaments/{t.id}/unlock", data={"password": "old-password"})
    assert session_b.post(f"/tournaments/{t.id}/edit", data={"name": "Still blocked"}).status_code == 403
    session_b.post(f"/tournaments/{t.id}/unlock", data={"password": "new-password"})
    assert session_b.post(f"/tournaments/{t.id}/edit", data={"name": "Now allowed"}).status_code == 302


def test_legacy_tournament_without_password_is_permanently_readonly(app_and_repo):
    app, repo = app_and_repo
    legacy = Tournament(name="Bestandsturnier", date="2026-10-10")
    legacy.set_all_games({1: "Tichu", 2: "Stone Age", 3: "Wispwood", 4: "Castle Combo"})
    legacy.add_player(1, "Anna")
    repo.save(legacy)

    client = app.test_client()
    dash_resp = client.get(f"/tournaments/{legacy.id}")
    assert dash_resp.status_code == 200
    dash_html = dash_resp.get_data(as_text=True)
    assert "hat kein Passwort und ist nur lesbar" in dash_html
    assert "unlock-modal" not in dash_html
    assert "Entsperren" not in dash_html

    # Cannot unlock
    unlock_resp = client.post(
        f"/tournaments/{legacy.id}/unlock",
        data={"password": "any-password"},
        follow_redirects=True,
    )
    assert "dauerhaft schreibgeschützt" in unlock_resp.get_data(as_text=True)

    # All mutations & delete return 403
    assert client.post(f"/tournaments/{legacy.id}/edit", data={"name": "Changed"}).status_code == 403
    assert client.post(f"/tournaments/{legacy.id}/delete").status_code == 403
    assert client.post(
        f"/tournaments/{legacy.id}/players/add",
        data={"number": "2", "name": "Bob"},
    ).status_code == 403
    assert repo.get(legacy.id) is not None


def test_unlock_rate_limiting_sliding_window(app_and_repo):
    app, repo = app_and_repo
    now = [1000.0]
    app.extensions["unlock_rate_limiter"] = UnlockRateLimiter(
        max_attempts=5,
        window_seconds=60,
        time_func=lambda: now[0],
    )

    creator = app.test_client()
    t = create_configured_tournament(creator, repo, password="correct-password")

    viewer = app.test_client()
    for _ in range(5):
        resp = viewer.post(f"/tournaments/{t.id}/unlock", data={"password": "wrong-password"})
        assert resp.status_code == 302

    # 6th attempt within 60 seconds is rate-limited with 429
    blocked = viewer.post(f"/tournaments/{t.id}/unlock", data={"password": "correct-password"})
    assert blocked.status_code == 429
    assert int(blocked.headers["Retry-After"]) >= 1
    assert "429 – Zu viele Versuche" in blocked.get_data(as_text=True)

    # After 60 seconds pass, attempts are allowed again and success resets limiter
    now[0] += 61.0
    ok_resp = viewer.post(
        f"/tournaments/{t.id}/unlock",
        data={"password": "correct-password"},
        follow_redirects=True,
    )
    assert ok_resp.status_code == 200
    assert "Bearbeitungsmodus" in ok_resp.get_data(as_text=True)
    assert viewer.post(f"/tournaments/{t.id}/edit", data={"name": "Unlocked After Wait"}).status_code == 302


def test_admin_reset_disabled_when_not_configured(app_and_repo):
    app, repo = app_and_repo
    creator = app.test_client()
    t = create_configured_tournament(creator, repo, password="original-password")
    old_hash = t.password_hash

    viewer = app.test_client()
    dash_html = viewer.get(f"/tournaments/{t.id}").get_data(as_text=True)
    assert "admin-reset-password" not in dash_html
    assert "Admin-Reset" not in dash_html

    resp = viewer.post(
        f"/tournaments/{t.id}/admin-reset-password",
        data={
            "admin_password": "any-admin-password",
            "new_password": "hacked-password",
            "new_password_confirm": "hacked-password",
        },
    )
    assert resp.status_code == 403
    assert repo.get(t.id).password_hash == old_hash


def test_admin_reset_password_flow_and_session_invalidation(app_and_repo):
    from src.domain.security import hash_password

    app, repo = app_and_repo
    app.config["ADMIN_PASSWORD_HASH"] = hash_password("master-secret")

    creator = app.test_client()
    t = create_configured_tournament(creator, repo, password="old-tournament-pw")
    old_hash = t.password_hash

    admin_client = app.test_client()
    dash_html = admin_client.get(f"/tournaments/{t.id}").get_data(as_text=True)
    assert "Passwort vergessen? (Admin-Reset)" in dash_html
    assert f"/tournaments/{t.id}/admin-reset-password" in dash_html

    # Wrong admin password rejected
    bad_admin = admin_client.post(
        f"/tournaments/{t.id}/admin-reset-password",
        data={
            "admin_password": "wrong-master",
            "new_password": "new-tournament-pw",
            "new_password_confirm": "new-tournament-pw",
        },
        follow_redirects=True,
    )
    assert "Falsches Admin-Passwort" in bad_admin.get_data(as_text=True)
    assert repo.get(t.id).password_hash == old_hash
    assert admin_client.post(f"/tournaments/{t.id}/edit", data={"name": "Nope"}).status_code == 403

    # Right admin password but mismatched / too short new password rejected
    mismatch = admin_client.post(
        f"/tournaments/{t.id}/admin-reset-password",
        data={
            "admin_password": "master-secret",
            "new_password": "new-pw-1",
            "new_password_confirm": "new-pw-2",
        },
        follow_redirects=True,
    )
    assert "stimmen nicht überein" in mismatch.get_data(as_text=True)
    assert repo.get(t.id).password_hash == old_hash

    short_pw = admin_client.post(
        f"/tournaments/{t.id}/admin-reset-password",
        data={
            "admin_password": "master-secret",
            "new_password": "12",
            "new_password_confirm": "12",
        },
        follow_redirects=True,
    )
    assert "mindestens 4 Zeichen" in short_pw.get_data(as_text=True)
    assert repo.get(t.id).password_hash == old_hash

    # Open redirect protection on next parameter
    for evil_next in ["https://evil.example/x", "//evil.example/x"]:
        redir = admin_client.post(
            f"/tournaments/{t.id}/admin-reset-password",
            data={
                "admin_password": "master-secret",
                "new_password": "new-tournament-pw",
                "new_password_confirm": "new-tournament-pw",
                "next": evil_next,
            },
        )
        assert redir.status_code == 302
        assert redir.headers["Location"].endswith(f"/tournaments/{t.id}")

    updated_t = repo.get(t.id)
    assert updated_t.password_hash != old_hash
    assert updated_t.verify_password("new-tournament-pw") is True
    assert updated_t.verify_password("old-tournament-pw") is False

    # Admin client is now unlocked
    assert admin_client.post(f"/tournaments/{t.id}/edit", data={"name": "Admin Reset Done"}).status_code == 302
    assert repo.get(t.id).name == "Admin Reset Done"

    # Previously unlocked creator session is immediately invalidated
    assert creator.post(f"/tournaments/{t.id}/edit", data={"name": "Stale Session"}).status_code == 403

    # Old tournament password no longer unlocks; new password does
    other = app.test_client()
    other.post(f"/tournaments/{t.id}/unlock", data={"password": "old-tournament-pw"})
    assert other.post(f"/tournaments/{t.id}/edit", data={"name": "Old PW"}).status_code == 403
    other.post(f"/tournaments/{t.id}/unlock", data={"password": "new-tournament-pw"})
    assert other.post(f"/tournaments/{t.id}/edit", data={"name": "New PW"}).status_code == 302


def test_admin_reset_on_legacy_and_incomplete_tournaments(app_and_repo):
    from src.domain.security import hash_password

    app, repo = app_and_repo
    app.config["ADMIN_PASSWORD_HASH"] = hash_password("master-secret")

    # Legacy tournament without password_hash
    legacy = Tournament(name="Altbestand", date="2026-10-10")
    legacy.set_all_games({1: "Tichu", 2: "Stone Age", 3: "Wispwood", 4: "Castle Combo"})
    repo.save(legacy)

    admin_client = app.test_client()
    dash_html = admin_client.get(f"/tournaments/{legacy.id}").get_data(as_text=True)
    assert "Passwort als Admin setzen" in dash_html
    assert "unlock-modal" in dash_html

    resp = admin_client.post(
        f"/tournaments/{legacy.id}/admin-reset-password",
        data={
            "admin_password": "master-secret",
            "new_password": "legacy-new-pw",
            "new_password_confirm": "legacy-new-pw",
        },
        follow_redirects=True,
    )
    assert resp.status_code == 200
    assert "per Admin-Reset neu gesetzt" in resp.get_data(as_text=True)
    assert repo.get(legacy.id).verify_password("legacy-new-pw") is True
    assert admin_client.post(f"/tournaments/{legacy.id}/edit", data={"name": "Altbestand Gerettet"}).status_code == 302

    # Another viewer can now unlock legacy tournament with the new password
    viewer = app.test_client()
    viewer.post(f"/tournaments/{legacy.id}/unlock", data={"password": "legacy-new-pw"})
    assert viewer.post(f"/tournaments/{legacy.id}/players/add", data={"number": "1", "name": "Anna"}).status_code == 302

    # Incomplete tournament (no games yet)
    creator = app.test_client()
    creator.post(
        "/tournaments/new",
        data={
            "name": "Unvollständig",
            "date": "2026-12-21",
            "password": "forgot-this-pw",
            "password_confirm": "forgot-this-pw",
        },
    )
    incomplete = next(x for x in repo.list_all() if x.name == "Unvollständig")

    recover_client = app.test_client()
    reset_resp = recover_client.post(
        f"/tournaments/{incomplete.id}/admin-reset-password",
        data={
            "admin_password": "master-secret",
            "new_password": "recovered-pw",
            "new_password_confirm": "recovered-pw",
            "next": f"/tournaments/{incomplete.id}/games",
        },
    )
    assert reset_resp.status_code == 302
    assert reset_resp.headers["Location"].endswith(f"/tournaments/{incomplete.id}/games")
    assert recover_client.post(
        f"/tournaments/{incomplete.id}/games",
        data={"game_1": "G1", "game_2": "G2", "game_3": "G3", "game_4": "G4"},
    ).status_code == 302
    assert repo.get(incomplete.id).has_all_games() is True


def test_admin_reset_global_rate_limiting_across_tournaments(app_and_repo):
    from src.domain.security import hash_password

    app, repo = app_and_repo
    app.config["ADMIN_PASSWORD_HASH"] = hash_password("master-secret")

    now = [2000.0]
    app.extensions["unlock_rate_limiter"] = UnlockRateLimiter(
        max_attempts=5,
        window_seconds=60,
        time_func=lambda: now[0],
    )

    creator = app.test_client()
    t_a = create_configured_tournament(creator, repo, name="Rate A", password="pw-a")
    t_b = create_configured_tournament(creator, repo, name="Rate B", password="pw-b")

    attacker = app.test_client()
    # 3 failed attempts on tournament A + 2 failed attempts on tournament B = 5 total from same IP
    for _ in range(3):
        r = attacker.post(
            f"/tournaments/{t_a.id}/admin-reset-password",
            data={
                "admin_password": "wrong",
                "new_password": "new-pw",
                "new_password_confirm": "new-pw",
            },
        )
        assert r.status_code == 302
    for _ in range(2):
        r = attacker.post(
            f"/tournaments/{t_b.id}/admin-reset-password",
            data={
                "admin_password": "wrong",
                "new_password": "new-pw",
                "new_password_confirm": "new-pw",
            },
        )
        assert r.status_code == 302

    # 6th attempt on tournament A (even with right admin password) is blocked globally with 429
    blocked = attacker.post(
        f"/tournaments/{t_a.id}/admin-reset-password",
        data={
            "admin_password": "master-secret",
            "new_password": "new-pw",
            "new_password_confirm": "new-pw",
        },
    )
    assert blocked.status_code == 429
    assert int(blocked.headers["Retry-After"]) >= 1
    assert "429 – Zu viele Versuche" in blocked.get_data(as_text=True)

    # After 60s window expires, admin reset succeeds
    now[0] += 61.0
    ok_resp = attacker.post(
        f"/tournaments/{t_a.id}/admin-reset-password",
        data={
            "admin_password": "master-secret",
            "new_password": "recovered-pw",
            "new_password_confirm": "recovered-pw",
        },
        follow_redirects=True,
    )
    assert ok_resp.status_code == 200
    assert "per Admin-Reset neu gesetzt" in ok_resp.get_data(as_text=True)
    assert repo.get(t_a.id).verify_password("recovered-pw") is True

