"""Full round-robin: every team with advanced engine vs every other team.
Shows which team+engine combo is strongest overall."""
import asyncio
import sys
from include import Ply, RPly, CHARIZARD, BLASTOISE, VENUSAUR, PIKACHU, TEAMS
from poke_env import ServerConfiguration
from ai import (
    AIPly1, choose_best_action, charizard_teampreview,
    generic_teampreview, evaluate_matchup
)

with open("env.txt") as f:
    data = [x.strip() for x in f.readlines()]
LOCAL = ServerConfiguration(data[0], "https://play.pokemonshowdown.com/action.php?")
CODES = data[1:]

N_GAMES = 30

# Create 4 classes that ALL use the advanced engine but different teams
class AdvCharizard(RPly):
    TEAM = CHARIZARD
    def teampreview(self, battle):
        return charizard_teampreview(battle)
    def choose_move(self, battle):
        return choose_best_action(battle)

class AdvBlastoise(RPly):
    TEAM = BLASTOISE
    def teampreview(self, battle):
        return generic_teampreview(battle, ["alakazam", "nidoking", "blastoisemega", "roserade", "rapidash", "donphan"])
    def choose_move(self, battle):
        return choose_best_action(battle)

class AdvVenusaur(RPly):
    TEAM = VENUSAUR
    def teampreview(self, battle):
        return generic_teampreview(battle, ["scizor", "starmie", "nidoking", "venusaurmega", "arcanine", "snorlax"])
    def choose_move(self, battle):
        return choose_best_action(battle)

class AdvPikachu(RPly):
    TEAM = PIKACHU
    def teampreview(self, battle):
        return generic_teampreview(battle, ["dragonite", "tyranitar", "gyarados", "arcanine", "roserade", "pikachu"])
    def choose_move(self, battle):
        return choose_best_action(battle)


ENTRIES = {
    "Charizard": (AdvCharizard, CHARIZARD),
    "Blastoise": (AdvBlastoise, BLASTOISE),
    "Venusaur":  (AdvVenusaur, VENUSAUR),
    "Pikachu":   (AdvPikachu, PIKACHU),
}


def make(cls, team_file, suffix):
    with open(team_file) as f:
        team = f.read().strip()
    return cls(
        server_configuration=LOCAL, code=CODES[0] + suffix,
        start_timer_on_battle_start=True, battle_format="gen9nationaldex",
        log_level=0, save_replays=False, team=team,
    )


async def head_to_head(name1, name2):
    cls1, tf1 = ENTRIES[name1]
    cls2, tf2 = ENTRIES[name2]
    p1 = make(cls1, tf1, "R1")
    p2 = make(cls2, tf2, "R2")
    await p1.battle_against(p2, n_battles=N_GAMES)
    w = sum(1 for b in p1.battles.values() if b.won)
    l = sum(1 for b in p1.battles.values() if b.won is False)
    return w, l


async def main():
    names = list(ENTRIES.keys())
    # wins[X] = total wins for team X across all matchups
    wins = {n: 0 for n in names}
    losses = {n: 0 for n in names}
    grid = {}

    for i, n1 in enumerate(names):
        for j, n2 in enumerate(names):
            if i >= j:
                continue
            print(f"  {n1:>10} vs {n2:<10} ({N_GAMES}g) ... ", end="", flush=True)
            w, l = await head_to_head(n1, n2)
            grid[(n1, n2)] = (w, l)
            grid[(n2, n1)] = (l, w)
            wins[n1] += w; losses[n1] += l
            wins[n2] += l; losses[n2] += w
            print(f"{w}-{l}", flush=True)

    print(flush=True)
    print("=" * 55, flush=True)
    print(f"{'TEAM':<12} {'W':>4} {'L':>4} {'Total':>6} {'Win%':>7}", flush=True)
    print("=" * 55, flush=True)
    ranking = sorted(names, key=lambda n: wins[n], reverse=True)
    for n in ranking:
        total = wins[n] + losses[n]
        pct = wins[n] / total * 100 if total > 0 else 0
        marker = " <-- OURS" if n == "Charizard" else ""
        print(f"  {n:<10} {wins[n]:>4} {losses[n]:>4} {total:>6} {pct:>6.1f}%{marker}", flush=True)
    print("=" * 55, flush=True)

    print(flush=True)
    print("Head-to-head detail:", flush=True)
    for i, n1 in enumerate(names):
        for j, n2 in enumerate(names):
            if i >= j:
                continue
            w, l = grid[(n1, n2)]
            print(f"  {n1:>10} vs {n2:<10}: {w}-{l}", flush=True)


if __name__ == "__main__":
    asyncio.get_event_loop().run_until_complete(main())
