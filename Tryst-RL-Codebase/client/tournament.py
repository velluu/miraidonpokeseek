"""Run ai1 vs all other bots and report win rates."""
import asyncio
import sys
import os

# Prevent driver's argparse from firing
sys.modules['__main__'] = type(sys)('fake_main')

from include import Ply, RPly, CHARIZARD, BLASTOISE, VENUSAUR, PIKACHU, TEAMS
from poke_env import ServerConfiguration
from ai import AIPly1, AIPly2, AIPly3, AIPly4

with open("env.txt") as f:
    data = [x.strip() for x in f.readlines()]
    SERVER_URL = data[0]
    CODES = data[1:]

LOCAL_SERVER = ServerConfiguration(
    SERVER_URL,
    "https://play.pokemonshowdown.com/action.php?"
)

TEAM_FILES = {
    "ai1": CHARIZARD, "ai2": BLASTOISE,
    "ai3": VENUSAUR, "ai4": PIKACHU, "random": CHARIZARD,
}
CLASSES = {"ai1": AIPly1, "ai2": AIPly2, "ai3": AIPly3, "ai4": AIPly4, "random": RPly}


def make_player(key, code_suffix="A", sr=False):
    cls = CLASSES[key]
    team_file = TEAM_FILES[key]
    if key == "random":
        import random as rnd
        team_file = rnd.choice(TEAMS)
    with open(team_file) as f:
        team = f.read().strip()
    code = CODES[0] + code_suffix
    return cls(
        server_configuration=LOCAL_SERVER,
        code=code,
        start_timer_on_battle_start=True,
        battle_format="gen9nationaldex",
        log_level=0,
        save_replays=sr,
        team=team,
    )


async def run_match(ai1_key, ai2_key, n=10):
    p1 = make_player(ai1_key, code_suffix="T1")
    p2 = make_player(ai2_key, code_suffix="T2")
    await p1.battle_against(p2, n_battles=n)
    wins = sum(1 for b in p1.battles.values() if b.won)
    losses = sum(1 for b in p1.battles.values() if b.won is False)
    draws = n - wins - losses
    return wins, losses, draws


async def tournament():
    n_games = 50
    opponents = ["ai2", "ai3", "ai4", "random"]
    results = {}

    for opp in opponents:
        print(f"ai1 vs {opp:>8} ({n_games} games) ... ", end="", flush=True)
        w, l, d = await run_match("ai1", opp, n=n_games)
        results[opp] = (w, l, d)
        print(f"{w}W - {l}L - {d}D")

    print()
    print("=" * 50)
    print(f"{'Matchup':<22} {'W':>3} {'L':>3} {'D':>3} {'Win%':>7}")
    print("=" * 50)
    tw, tl, td = 0, 0, 0
    for opp, (w, l, d) in results.items():
        played = w + l
        pct = (w / played * 100) if played > 0 else 0
        print(f"  ai1 vs {opp:<12} {w:>3} {l:>3} {d:>3} {pct:>6.1f}%")
        tw += w; tl += l; td += d
    print("-" * 50)
    total_pct = (tw / (tw + tl) * 100) if (tw + tl) > 0 else 0
    print(f"  {'OVERALL':<18} {tw:>3} {tl:>3} {td:>3} {total_pct:>6.1f}%")
    print("=" * 50)


if __name__ == "__main__":
    asyncio.get_event_loop().run_until_complete(tournament())
