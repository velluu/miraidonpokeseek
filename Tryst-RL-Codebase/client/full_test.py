"""Comprehensive test: ai1 vs ALL bots (ai2, ai3, ai4, random, ai1 mirror), 20 games each."""
import asyncio
import sys

sys.modules['__main__'] = type(sys)('fake_main')

from include import Ply, RPly, CHARIZARD, BLASTOISE, VENUSAUR, PIKACHU, TEAMS
from poke_env import ServerConfiguration
from ai import AIPly1, AIPly2, AIPly3, AIPly4, choose_best_action, charizard_teampreview

with open("env.txt") as f:
    data = [x.strip() for x in f.readlines()]
    SERVER_URL = data[0]
    CODES = data[1:]

LOCAL_SERVER = ServerConfiguration(
    SERVER_URL,
    "https://play.pokemonshowdown.com/action.php?"
)

# Mirror class: identical to AIPly1 but separate class for self-play
class AIPly1Mirror(RPly):
    TEAM = CHARIZARD
    def teampreview(self, battle):
        return charizard_teampreview(battle)
    def choose_move(self, battle):
        return choose_best_action(battle)

MATCHUPS = {
    "ai2 (Blastoise basic)":  (AIPly2, BLASTOISE),
    "ai3 (Venusaur basic)":   (AIPly3, VENUSAUR),
    "ai4 (Pikachu basic)":    (AIPly4, PIKACHU),
    "random":                  (RPly, None),  # random team
    "ai1 mirror (Charizard)": (AIPly1Mirror, CHARIZARD),
}

N_GAMES = 20


def make_player(cls, team_file, suffix):
    import random as rnd
    if team_file is None:
        team_file = rnd.choice(TEAMS)
    with open(team_file) as f:
        team = f.read().strip()
    return cls(
        server_configuration=LOCAL_SERVER,
        code=CODES[0] + suffix,
        start_timer_on_battle_start=True,
        battle_format="gen9nationaldex",
        log_level=0,
        save_replays=False,
        team=team,
    )


async def run_match(opp_name, opp_cls, opp_team, n):
    p1 = make_player(AIPly1, CHARIZARD, f"T{opp_name[:3]}1")
    p2 = make_player(opp_cls, opp_team, f"T{opp_name[:3]}2")
    await p1.battle_against(p2, n_battles=n)
    wins = sum(1 for b in p1.battles.values() if b.won)
    losses = sum(1 for b in p1.battles.values() if b.won is False)
    draws = n - wins - losses
    return wins, losses, draws


async def main():
    print(f"=" * 60)
    print(f"  COMPREHENSIVE TEST: ai1 (Charizard Advanced) vs ALL BOTS")
    print(f"  {N_GAMES} games per matchup")
    print(f"=" * 60)
    print()

    results = {}
    total_w, total_l, total_d = 0, 0, 0

    for opp_name, (opp_cls, opp_team) in MATCHUPS.items():
        print(f"  ai1 vs {opp_name:<25} ({N_GAMES}g) ... ", end="", flush=True)
        w, l, d = await run_match(opp_name, opp_cls, opp_team, N_GAMES)
        results[opp_name] = (w, l, d)
        played = w + l
        pct = (w / played * 100) if played > 0 else 0
        print(f"{w}W - {l}L - {d}D  ({pct:.1f}%)")
        total_w += w
        total_l += l
        total_d += d

    print()
    print("=" * 65)
    print(f"{'Matchup':<30} {'W':>3} {'L':>3} {'D':>3} {'Win%':>7}")
    print("=" * 65)
    for opp, (w, l, d) in results.items():
        played = w + l
        pct = (w / played * 100) if played > 0 else 0
        print(f"  ai1 vs {opp:<20} {w:>3} {l:>3} {d:>3} {pct:>6.1f}%")
    print("-" * 65)
    total_played = total_w + total_l
    total_pct = (total_w / total_played * 100) if total_played > 0 else 0
    print(f"  {'OVERALL':<28} {total_w:>3} {total_l:>3} {total_d:>3} {total_pct:>6.1f}%")
    print("=" * 65)


if __name__ == "__main__":
    asyncio.get_event_loop().run_until_complete(main())
