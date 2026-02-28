"""Test Charizard mirror: our advanced engine vs basic Charizard engine."""
import asyncio
import sys

sys.modules['__main__'] = type(sys)('fake_main')

from include import Ply, RPly, CHARIZARD, TEAMS
from poke_env import ServerConfiguration
from ai import AIPly1, basic_choose, generic_teampreview

with open("env.txt") as f:
    data = [x.strip() for x in f.readlines()]
LOCAL = ServerConfiguration(data[0], "https://play.pokemonshowdown.com/action.php?")
CODES = data[1:]


class BasicCharizard(RPly):
    """Basic engine using the Charizard team."""
    TEAM = CHARIZARD
    def teampreview(self, battle):
        return generic_teampreview(battle, ["breloom","gengar","charizardmegay","gyarados","donphan","snorlax"])
    def choose_move(self, battle):
        return basic_choose(battle)


def make(cls, suffix):
    with open(CHARIZARD) as f:
        team = f.read().strip()
    return cls(
        server_configuration=LOCAL, code=CODES[0] + suffix,
        start_timer_on_battle_start=True, battle_format="gen9nationaldex",
        log_level=0, save_replays=False, team=team,
    )


async def main():
    n = 50
    print(f"Charizard mirror: Advanced vs Basic ({n} games)", flush=True)
    p1 = make(AIPly1, "M1")
    p2 = make(BasicCharizard, "M2")
    await p1.battle_against(p2, n_battles=n)
    w = sum(1 for b in p1.battles.values() if b.won)
    l = sum(1 for b in p1.battles.values() if b.won is False)
    d = n - w - l
    pct = w / (w + l) * 100 if (w + l) > 0 else 0
    print(f"  Advanced: {w}W - {l}L - {d}D ({pct:.1f}%)", flush=True)


if __name__ == "__main__":
    asyncio.get_event_loop().run_until_complete(main())
