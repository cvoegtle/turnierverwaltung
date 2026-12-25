from __future__ import annotations
import datetime
import uuid
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

from src.domain.game import Game
from src.domain.player import Player
from src.domain.scoring import (
    DirectComparisonRecord,
    build_table_placements,
    check_table_result_inconsistencies,
    format_duel_record,
    resolve_first_place_tiebreaker,
)
from src.domain.seating import SeatingOptimizer
from src.domain.security import (
    hash_password,
    password_fingerprint as compute_password_fingerprint,
    validate_password,
    verify_password as verify_password_hash,
)
from src.domain.table import PlayerPlacement, Seat, Table


def normalize_player_name(name: str) -> str:
    """Normalizes a player name for case- and whitespace-insensitive comparison."""
    return " ".join(name.strip().split()).casefold()


@dataclass
class PlayerRoundAssignment:
    round_number: int
    game_name: str
    table: Optional[Table]
    seat: Optional[Seat]
    result: Optional[PlayerPlacement]


@dataclass
class StandingEntry:
    rank: int
    player: Player
    tiebreaker: Optional[DirectComparisonRecord] = None

    @property
    def total_score(self) -> float:
        return self.player.total_score

    def to_dict(self) -> Dict[str, Any]:
        data: Dict[str, Any] = {
            "rank": self.rank,
            "player": self.player.to_dict(),
            "total_score": self.total_score,
        }
        if self.tiebreaker is not None:
            data["tiebreaker"] = self.tiebreaker.to_dict()
        return data


@dataclass
class Tournament:
    name: str = "Spieleclub Paderborn Turnier"
    date: str = ""  # Termin, e.g. "2026-10-24"
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:8])
    created_at: str = field(
        default_factory=lambda: datetime.datetime.now(datetime.timezone.utc).isoformat()
    )
    players: Dict[int, Player] = field(default_factory=dict)
    games: Dict[int, Game] = field(
        default_factory=lambda: {
            1: Game(round_number=1, name=""),
            2: Game(round_number=2, name=""),
            3: Game(round_number=3, name=""),
            4: Game(round_number=4, name=""),
        }
    )
    rounds: Dict[int, List[Table]] = field(default_factory=dict)
    password_hash: Optional[str] = None

    @property
    def has_password(self) -> bool:
        """Returns True if a password hash is configured for this tournament."""
        return bool(self.password_hash)

    def set_password(self, password: str, confirm_password: Optional[str] = None) -> None:
        """Validates and stores a new password as a scrypt hash."""
        validate_password(password, confirm_password)
        self.password_hash = hash_password(password)

    def verify_password(self, candidate: str) -> bool:
        """Checks whether candidate matches the stored password hash."""
        return verify_password_hash(self.password_hash, candidate)

    def password_fingerprint(self) -> str:
        """Returns a short fingerprint of the stored password hash for session binding."""
        return compute_password_fingerprint(self.password_hash)

    @property
    def formatted_date(self) -> str:
        """Returns the tournament date formatted in German date format DD.MM.YYYY."""
        if not self.date:
            return ""
        try:
            parts = self.date.strip().split("-")
            if len(parts) == 3 and len(parts[0]) == 4:
                day_str = parts[2].split("T")[0].split(" ")[0]
                return f"{int(day_str):02d}.{int(parts[1]):02d}.{parts[0]}"
        except Exception:
            pass
        return self.date

    def has_results(self) -> bool:
        """Checks if any table results or player scores have been recorded."""
        for r_tables in self.rounds.values():
            for t in r_tables:
                if t.results:
                    return True
        return any(bool(p.scores) for p in self.players.values())

    # Player management
    def add_player(self, number: int, name: str) -> Player:
        if self.has_results():
            raise ValueError(
                "Es wurden bereits Spielergebnisse erfasst. Die Spielerverwaltung ist gesperrt."
            )
        if number in self.players:
            raise ValueError(f"Spielernummer {number} existiert bereits.")
        clean_name = name.strip()
        if not clean_name:
            raise ValueError("Spielername darf nicht leer sein.")
        player = Player(number=number, name=clean_name)
        self.players[number] = player
        return player

    def update_player(self, number: int, new_name: str) -> None:
        if self.has_results():
            raise ValueError(
                "Es wurden bereits Spielergebnisse erfasst. Die Spielerverwaltung ist gesperrt."
            )
        if number not in self.players:
            raise ValueError(f"Spieler mit Nummer {number} nicht gefunden.")
        clean_name = new_name.strip()
        if not clean_name:
            raise ValueError("Spielername darf nicht leer sein.")
        self.players[number].name = clean_name

    def remove_player(self, number: int) -> None:
        if self.has_results():
            raise ValueError(
                "Es wurden bereits Spielergebnisse erfasst. Die Spielerverwaltung ist gesperrt."
            )
        if number not in self.players:
            raise ValueError(f"Spieler mit Nummer {number} nicht gefunden.")
        del self.players[number]

    def get_player(self, number: int) -> Optional[Player]:
        return self.players.get(number)

    def get_player_table(self, player_number: int, round_num: int) -> Optional[Table]:
        """Returns the Table where the given player is seated in round_num, or None."""
        for table in self.rounds.get(round_num, []):
            if any(seat.player_number == player_number for seat in table.seats):
                return table
        return None

    def find_players_by_name(self, name: str) -> List[Player]:
        """Returns all players matching name (case- and whitespace-insensitive), sorted by number."""
        target = normalize_player_name(name)
        if not target:
            return []
        return [
            p
            for p in sorted(self.players.values(), key=lambda p: p.number)
            if normalize_player_name(p.name) == target
        ]

    def get_player_schedule(self, player_number: int) -> List[PlayerRoundAssignment]:
        """Returns round-by-round table, seat, and result assignments for the given player."""
        assignments: List[PlayerRoundAssignment] = []
        for r_num in (1, 2, 3, 4):
            table = self.get_player_table(player_number, r_num)
            seat = table.get_seat_for_player(player_number) if table else None
            result = table.get_result_for_player(player_number) if table else None
            game_name = self.get_game(r_num).name
            assignments.append(
                PlayerRoundAssignment(
                    round_number=r_num,
                    game_name=game_name,
                    table=table,
                    seat=seat,
                    result=result,
                )
            )
        return assignments

    def set_game(self, round_num: int, name: str) -> None:
        if round_num not in (1, 2, 3, 4):
            raise ValueError(f"Ungültige Rundennummer: {round_num}. Erlaubt sind 1 bis 4.")
        clean_name = name.strip()
        if not clean_name:
            raise ValueError("Spielname darf nicht leer sein oder nur aus Leerzeichen bestehen.")
        for r, g in self.games.items():
            if r != round_num and g.name.strip() and g.name.strip().casefold() == clean_name.casefold():
                raise ValueError(
                    f"Jedes Spiel muss anders heißen. '{clean_name}' wird bereits für Runde {r} verwendet."
                )
        self.games[round_num] = Game(round_number=round_num, name=clean_name)

    def set_all_games(self, game_names: Dict[int, str]) -> None:
        """Sets and validates all 4 games at once, ensuring no empty/whitespace names and unique names."""
        if set(game_names.keys()) != {1, 2, 3, 4}:
            raise ValueError("Es müssen genau 4 Spiele für die Runden 1 bis 4 angegeben werden.")
        cleaned: Dict[int, str] = {}
        for r_num in (1, 2, 3, 4):
            val = (game_names.get(r_num) or "").strip()
            if not val:
                raise ValueError(f"Spiel für Runde {r_num} darf nicht leer sein oder nur aus Leerzeichen bestehen.")
            cleaned[r_num] = val

        seen: Dict[str, int] = {}
        for r_num, clean_name in cleaned.items():
            norm = clean_name.casefold()
            if norm in seen:
                raise ValueError(
                    f"Jedes Spiel muss anders heißen. '{clean_name}' (Runde {r_num}) ist doppelt zu Runde {seen[norm]}."
                )
            seen[norm] = r_num

        for r_num, clean_name in cleaned.items():
            self.games[r_num] = Game(round_number=r_num, name=clean_name)

    def has_all_games(self) -> bool:
        """Checks if all 4 games are entered, non-empty, and pairwise distinct."""
        names = []
        for r_num in (1, 2, 3, 4):
            g = self.games.get(r_num)
            if not g:
                return False
            clean = g.name.strip()
            if not clean:
                return False
            names.append(clean.casefold())
        return len(names) == 4 and len(set(names)) == 4

    def get_game(self, round_num: int) -> Game:
        return self.games.get(round_num, Game(round_number=round_num, name=""))

    # Seating allocation
    def generate_seating_plan(self, seed: Optional[int] = None, iterations: int = 25000) -> None:
        player_numbers = sorted(self.players.keys())
        if len(player_numbers) < 3:
            raise ValueError("Mindestens 3 Spieler erforderlich, um Tische einzuteilen.")
        if len(player_numbers) == 5:
            raise ValueError("5 Spieler können nicht auf 3er- und 4er-Tische aufgeteilt werden.")

        optimizer = SeatingOptimizer(iterations=iterations)
        self.rounds = optimizer.generate_seating_plan(player_numbers, rounds=4, seed=seed)

        # Clear existing player round scores when new seating plan is generated
        for p in self.players.values():
            p.scores.clear()

    # Results recording
    def record_table_result(
        self,
        round_num: int,
        table_num: int,
        placements_data: List[Tuple[int, int, Optional[float]]],
    ) -> List[str]:
        """Records table results.

        placements_data is a list of (player_number, rank, optional_raw_score).
        Calculates awarded tournament points and updates player total scores.
        Returns a list of non-blocking consistency warning messages.
        """
        if round_num not in self.rounds:
            raise ValueError(f"Runde {round_num} wurde noch nicht eingeteilt.")

        tables = self.rounds[round_num]
        table = next((t for t in tables if t.table_number == table_num), None)
        if not table:
            raise ValueError(f"Tisch {table_num} in Runde {round_num} nicht gefunden.")

        seated_pnums = set(table.player_numbers)
        input_pnums = set(p[0] for p in placements_data)
        if seated_pnums != input_pnums:
            raise ValueError(
                f"Eingegebene Spieler {input_pnums} stimmen nicht mit Tischbelegung {seated_pnums} überein."
            )

        placements = build_table_placements(table.capacity, placements_data)
        warnings = check_table_result_inconsistencies(table.capacity, placements_data)
        table.results = placements

        # Update player scores
        for place in placements:
            p = self.players.get(place.player_number)
            if p:
                p.set_score(round_num, place.points_awarded)

        return warnings

    def clear_table_result(self, round_num: int, table_num: int) -> None:
        if round_num not in self.rounds:
            return
        table = next((t for t in self.rounds[round_num] if t.table_number == table_num), None)
        if not table:
            return
        for place in table.results:
            p = self.players.get(place.player_number)
            if p and round_num in p.scores:
                del p.scores[round_num]
        table.results = []

    # Standings calculation
    def get_standings(self) -> List[StandingEntry]:
        """Calculates tournament standings sorted by total points descending.

        Tiebreaker rule:
        - For ties on 1st place (Turniersieg), the head-to-head tiebreaker is
          applied ONLY if one player is strictly better in direct comparison
          against every single other player in the tied 1st-place group
          (strictly more won than lost direct duels across shared completed
          tables against each individual contender).
        - If such a unique winner exists, they receive rank 1 and all other
          tied players share rank 2.
        - Otherwise (draw, missing direct meeting, or cycle), no tiebreaker is
          applied and all players in the tied 1st-place group share rank 1.
        - All lower ranks share their rank on equal total points without a
          tiebreaker.
        """
        if not self.players:
            return []

        players_list = list(self.players.values())
        # Sort primarily by total score descending, secondary by player number for stable display
        sorted_players = sorted(
            players_list,
            key=lambda p: (-p.total_score, p.number),
        )

        max_score = sorted_players[0].total_score
        top_group = [p for p in sorted_players if p.total_score == max_score]
        remaining_players = [p for p in sorted_players if p.total_score < max_score]

        winners, runners_up, records = resolve_first_place_tiebreaker(top_group, self.rounds)

        standings: List[StandingEntry] = [
            StandingEntry(rank=1, player=p, tiebreaker=records.get(p.number))
            for p in winners
        ]
        if runners_up:
            runner_up_rank = 1 + len(winners)
            standings.extend(
                StandingEntry(rank=runner_up_rank, player=p, tiebreaker=records.get(p.number))
                for p in runners_up
            )

        for player in remaining_players:
            if player.total_score == standings[-1].total_score:
                rank = standings[-1].rank
            else:
                rank = len(standings) + 1
            standings.append(StandingEntry(rank=rank, player=player))

        return standings

    def get_standings_tiebreaker_note(
        self, standings: Optional[List[StandingEntry]] = None
    ) -> Optional[str]:
        """Returns a human-readable explanation if 1st place was decided by head-to-head."""
        entries = standings if standings is not None else self.get_standings()
        decided = [e for e in entries if e.tiebreaker and e.tiebreaker.decided]
        if not decided:
            return None

        winners = [e for e in decided if e.tiebreaker and e.tiebreaker.won_tiebreaker]
        runners_up = [e for e in decided if e.tiebreaker and not e.tiebreaker.won_tiebreaker]
        if not winners or not runners_up:
            return None

        def fmt_score(val: float) -> str:
            return f"{val:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")

        def fmt_entry(entry: StandingEntry) -> str:
            assert entry.tiebreaker is not None
            rec = format_duel_record(
                entry.tiebreaker.wins,
                entry.tiebreaker.losses,
                entry.tiebreaker.draws,
            )
            return f"{entry.player.name} ({rec})"

        score_str = fmt_score(decided[0].total_score)
        winners_str = ", ".join(fmt_entry(e) for e in winners)
        runners_up_str = ", ".join(fmt_entry(e) for e in runners_up)
        return (
            f"Bei Punktegleichstand um Platz 1 ({score_str} Pkt.) entschied der direkte "
            f"Vergleich: {winners_str} vor {runners_up_str}."
        )

    def to_mediawiki_table(self) -> str:
        """Generates a MediaWiki table (wikitable) of the current tournament standings."""
        standings_list = self.get_standings()
        caption = self.name
        if self.date:
            caption = f"{self.name} ({self.formatted_date})"

        r_headers = []
        for r_num in (1, 2, 3, 4):
            game_name = self.get_game(r_num).name.strip()
            if game_name:
                r_headers.append(game_name)
            else:
                r_headers.append(f"Runde {r_num}")

        lines = [
            '{| class="wikitable sortable"',
            f"|+ {caption}",
            "|-",
            f"! Platz !! Nr. !! Name !! {r_headers[0]} !! {r_headers[1]} !! {r_headers[2]} !! {r_headers[3]} !! Gesamtpunkte",
        ]

        def fmt_de(val: float) -> str:
            return f"{val:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")

        for entry in standings_list:
            p = entry.player
            r1 = fmt_de(p.scores.get(1, 0.0))
            r2 = fmt_de(p.scores.get(2, 0.0))
            r3 = fmt_de(p.scores.get(3, 0.0))
            r4 = fmt_de(p.scores.get(4, 0.0))
            total = f"'''{fmt_de(entry.total_score)}'''"
            lines.append("|-")
            lines.append(
                f"| {entry.rank} || {p.number} || {p.name} || {r1} || {r2} || {r3} || {r4} || {total}"
            )

        lines.append("|}")
        return "\n".join(lines) + "\n"

    # Serialization
    def to_dict(self, include_secrets: bool = False) -> Dict[str, Any]:
        data: Dict[str, Any] = {
            "id": self.id,
            "name": self.name,
            "date": self.date,
            "formatted_date": self.formatted_date,
            "created_at": self.created_at,
            "players": [p.to_dict() for p in self.players.values()],
            "games": [g.to_dict() for g in self.games.values()],
            "rounds": {
                str(r_num): [t.to_dict() for t in tables]
                for r_num, tables in self.rounds.items()
            },
        }
        if include_secrets and self.password_hash:
            data["password_hash"] = self.password_hash
        return data

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> Tournament:
        raw_hash = data.get("password_hash")
        tournament = cls(
            id=str(data.get("id", uuid.uuid4().hex[:8])),
            name=str(data.get("name", "Spieleclub Paderborn Turnier")),
            date=str(data.get("date", "")),
            created_at=str(
                data.get("created_at", datetime.datetime.now(datetime.timezone.utc).isoformat())
            ),
            password_hash=str(raw_hash) if raw_hash else None,
        )

        # Load players
        for p_data in data.get("players", []):
            p = Player.from_dict(p_data)
            tournament.players[p.number] = p

        # Load games
        tournament.games.clear()
        for g_data in data.get("games", []):
            g = Game.from_dict(g_data)
            tournament.games[g.round_number] = g

        # Ensure all 4 games exist
        for r_num in (1, 2, 3, 4):
            if r_num not in tournament.games:
                tournament.games[r_num] = Game(round_number=r_num, name="")

        # Load rounds
        tournament.rounds.clear()
        rounds_dict = data.get("rounds", {})
        for r_str, tables_data in rounds_dict.items():
            r_num = int(r_str)
            tournament.rounds[r_num] = [Table.from_dict(t) for t in tables_data]

        return tournament
