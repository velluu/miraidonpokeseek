"""Start the bot for human challenge play."""
import asyncio
import sys

from include import Ply, RPly, CHARIZARD, TEAMS
from poke_env import ServerConfiguration
from ai import AIPly1

with open("env.txt") as f:
    data = [x.strip() for x in f.readlines()]

LOCAL = ServerConfiguration(data[0], "https://play.pokemonshowdown.com/action.php?")
codes = data[1:]

with open(CHARIZARD) as f:
    team = f.read().strip()

bot = AIPly1(
    server_configuration=LOCAL,
    code=codes[0] + "Play",
    start_timer_on_battle_start=True,
    battle_format="gen9nationaldex",
    log_level=0,
    save_replays="replay",
    team=team,
)


async def main():
    print("=" * 50, flush=True)
    print(f"Bot username: {bot.username}", flush=True)
    print("=" * 50, flush=True)
    print("Open http://localhost:7850", flush=True)
    print("Log in, then challenge the bot in [Gen 9] National Dex", flush=True)
    print("Accepting up to 5 challenges...", flush=True)
    print("=" * 50, flush=True)

    # Accept from anyone, keep accepting
    for i in range(5):
        print(f"Waiting for challenge {i+1}/5 ...", flush=True)
        await bot.accept_challenges(None, n_challenges=1)
        for tag, b in bot.battles.items():
            if b.finished:
                result = "WON" if b.won else "LOST"
                print(f"  Game {tag}: Bot {result}", flush=True)

    print("Done!", flush=True)


if __name__ == "__main__":
    asyncio.get_event_loop().run_until_complete(main())
