from include import (
    Ply, RPly, CHARIZARD, BLASTOISE, VENUSAUR, PIKACHU, Battle, BattleOrder,
    TEAMS, valid_move, get_pokemon, calc_damage,
    pkmn_moves as PKMN_MOVES, moves as MOVE_OBJECTS,
)
from poke_env.environment.move import Move
from poke_env.environment.pokemon import Pokemon
from poke_env.environment.status import Status
from poke_env.environment.effect import Effect
from poke_env.environment.move_category import MoveCategory
from poke_env.environment.pokemon_type import PokemonType
from poke_env.data import GenData, to_id_str
import random
import math

def _mean(lst):
    return sum(lst) / len(lst) if lst else 0

# ============================================================================
#  CONSTANTS
# ============================================================================

PRIORITY_MAP = {
    "fakeout": 3, "extremespeed": 2,
    "machpunch": 1, "iceshard": 1, "bulletpunch": 1, "aquajet": 1,
}
SLEEP_MOVES = {"spore", "sleeppowder", "hypnosis", "sing", "lovelykiss"}
TOXIC_MOVES = {"toxic"}
BURN_MOVES = {"willowisp"}
PARA_MOVES = {"thunderwave", "stunspore", "glare", "nuzzle"}
SETUP_PHYSICAL = {"swordsdance", "dragondance"}
SETUP_SPECIAL = {"nastyplot", "calmmind"}
SETUP_MOVES = SETUP_PHYSICAL | SETUP_SPECIAL
TAUNT_MOVES = {"taunt"}
RECOVERY_MOVES = {"recover", "roost", "softboiled", "synthesis"}
PIVOT_MOVES = {"uturn", "voltswitch"}

GRASS = PokemonType.GRASS
ELECTRIC = PokemonType.ELECTRIC
FIRE = PokemonType.FIRE
POISON = PokemonType.POISON
STEEL = PokemonType.STEEL

# ============================================================================
#  HELPERS
# ============================================================================

def get_speed(pokemon):
    return get_pokemon(pokemon).stats.get("spe", 100)

def get_hp_frac(pokemon):
    return pokemon.current_hp_fraction if pokemon.current_hp_fraction else 0

def get_abs_hp(pokemon):
    p = get_pokemon(pokemon)
    return math.floor(p.stats["hp"] * get_hp_frac(pokemon))

def get_max_hp(pokemon):
    return get_pokemon(pokemon).stats["hp"]

def count_alive(team):
    return sum(1 for m in team.values() if not m.fainted and get_hp_frac(m) > 0)

def any_enemy_asleep(battle):
    return any(
        not m.fainted and m.status == Status.SLP
        for m in battle.opponent_team.values()
    )

def is_immune_status(enemy, move_id):
    t = enemy.types if hasattr(enemy, 'types') else ()
    if move_id in SLEEP_MOVES:   return GRASS in t
    if move_id in TOXIC_MOVES:   return POISON in t or STEEL in t
    if move_id in BURN_MOVES:    return FIRE in t
    if move_id in PARA_MOVES:    return ELECTRIC in t
    return False

def get_enemy_moves(enemy_pkmn):
    """Return list of (move_id, Move) for the enemy Pokemon."""
    names = PKMN_MOVES.get(enemy_pkmn.species, [])
    result = []
    for n in names:
        mid = to_id_str(n)
        if mid in MOVE_OBJECTS:
            result.append((mid, MOVE_OBJECTS[mid]))
    return result

def move_priority(move_id):
    return PRIORITY_MAP.get(move_id, 0)


# ============================================================================
#  DAMAGE HELPERS
# ============================================================================

def best_dmg_info(attacker, defender):
    """(best_avg_pct, guaranteed_ko, best_move_id)"""
    try:
        get_pokemon(attacker); get_pokemon(defender)
        dmgs = calc_damage(attacker, defender)
        d_hp = get_abs_hp(defender)
        d_max = get_max_hp(defender)
        bp, bko, bid = 0, False, None
        for mid, rolls in dmgs.items():
            pct = _mean(rolls)/d_max*100 if d_max>0 and rolls else 0
            if pct > bp:
                bp, bko, bid = pct, (min(rolls) >= d_hp if rolls else False), mid
        return bp, bko, bid
    except Exception:
        return 0, False, None

def enemy_best_pct(my_pkmn, enemy):
    try:
        m = get_pokemon(my_pkmn); get_pokemon(enemy)
        mmax = m.stats["hp"]
        dmgs = calc_damage(enemy, my_pkmn)
        return max((_mean(r)/mmax*100 for r in dmgs.values() if r), default=0)
    except Exception:
        return 50

def enemy_can_ko(my_pkmn, enemy):
    try:
        hp = get_abs_hp(my_pkmn)
        if hp <= 0: return True
        get_pokemon(enemy)
        for r in calc_damage(enemy, my_pkmn).values():
            if r and max(r) >= hp: return True
        return False
    except Exception:
        return False

def evaluate_matchup(my_pkmn, enemy):
    try:
        get_pokemon(my_pkmn); get_pokemon(enemy)
        op, oko, _ = best_dmg_info(my_pkmn, enemy)
        tp = enemy_best_pct(my_pkmn, enemy)
        faster = get_speed(my_pkmn) > get_speed(enemy)
        s = op - tp*0.7 + (10 if faster else -5)
        if oko and faster: s += 100
        elif oko: s += 40
        return s
    except Exception:
        return 0


# ============================================================================
#  TEAM DETECTION
# ============================================================================

def detect_team(battle):
    """Identify opponent's team from team preview."""
    sp = {m.species.lower() for m in battle.opponent_team.values()}
    if "charizardmegay" in sp: return "charizard"
    if "blastoisemega" in sp:  return "blastoise"
    if "venusaurmega" in sp:   return "venusaur"
    if "pikachu" in sp:        return "pikachu"
    # fallback heuristics
    if "breloom" in sp and "gengar" in sp: return "charizard"
    if "alakazam" in sp and "rapidash" in sp: return "blastoise"
    if "scizor" in sp and "starmie" in sp: return "venusaur"
    if "dragonite" in sp and "tyranitar" in sp: return "pikachu"
    return "unknown"


# ============================================================================
#  MINIMAX ROUND EVALUATION
# ============================================================================

def simulate_round_value(my_move_id, my_move_obj, e_move_id, e_move_obj,
                         my_pkmn, enemy_pkmn, battle):
    """Simulate one round of (my_move vs enemy_move) and return a score.
    Higher = better for us."""

    my_hp = get_abs_hp(my_pkmn);  my_max = get_max_hp(my_pkmn)
    e_hp  = get_abs_hp(enemy_pkmn); e_max = get_max_hp(enemy_pkmn)
    my_spd = get_speed(my_pkmn);  e_spd = get_speed(enemy_pkmn)

    my_pri = move_priority(my_move_id)
    e_pri  = move_priority(e_move_id)
    i_first = (my_pri > e_pri) or (my_pri == e_pri and my_spd > e_spd)

    # Damage calcs
    my_dmg_rolls = calc_damage(my_pkmn, enemy_pkmn).get(my_move_id, [0]*16)
    e_dmg_rolls  = calc_damage(enemy_pkmn, my_pkmn).get(e_move_id, [0]*16)

    my_is_status = my_move_obj and my_move_obj.category == MoveCategory.STATUS
    e_is_status  = e_move_obj  and e_move_obj.category  == MoveCategory.STATUS

    my_avg = 0 if my_is_status else (_mean(my_dmg_rolls) if my_dmg_rolls else 0)
    e_avg  = 0 if e_is_status  else (_mean(e_dmg_rolls)  if e_dmg_rolls  else 0)

    # Accuracy adjustment
    if my_move_obj and my_move_obj.accuracy and my_move_obj.accuracy < 100 and not my_is_status:
        my_avg *= my_move_obj.accuracy / 100.0
    if e_move_obj and e_move_obj.accuracy and e_move_obj.accuracy < 100 and not e_is_status:
        e_avg *= e_move_obj.accuracy / 100.0

    # Fake Out check
    if my_move_id == "fakeout" and battle.turn > 1:
        my_avg = 0
    if e_move_id == "fakeout" and battle.turn > 1:
        e_avg = 0

    # Simulate
    if i_first:
        new_e_hp = max(0, e_hp - my_avg)
        new_my_hp = my_hp if new_e_hp <= 0 else max(0, my_hp - e_avg)
    else:
        new_my_hp = max(0, my_hp - e_avg)
        new_e_hp = e_hp if new_my_hp <= 0 else max(0, e_hp - my_avg)

    # Base score: HP advantage after round
    score = (new_my_hp/my_max - new_e_hp/e_max) * 200

    # KO bonuses
    if new_e_hp <= 0: score += 400
    if new_my_hp <= 0: score -= 400

    # Status move value
    e_has_status = enemy_pkmn.status is not None and enemy_pkmn.status != Status.FNT
    my_has_status = my_pkmn.status is not None and my_pkmn.status != Status.FNT

    if my_is_status and new_my_hp > 0:
        if my_move_id in SLEEP_MOVES:
            if not e_has_status and not is_immune_status(enemy_pkmn, my_move_id) and not any_enemy_asleep(battle):
                score += 150
            else:
                score -= 30
        elif my_move_id in SETUP_MOVES:
            boost_stat = "atk" if my_move_id in SETUP_PHYSICAL else "spa"
            cur = my_pkmn.boosts.get(boost_stat, 0)
            if cur < 4 and not enemy_can_ko(my_pkmn, enemy_pkmn):
                setup_val = 100 if cur < 2 else 60
                if enemy_pkmn.status == Status.SLP:
                    setup_val += 80
                score += setup_val
            else:
                score -= 20
        elif my_move_id in TOXIC_MOVES or my_move_id in BURN_MOVES:
            if not e_has_status and not is_immune_status(enemy_pkmn, my_move_id):
                score += 60
        elif my_move_id in PARA_MOVES:
            if not e_has_status and not is_immune_status(enemy_pkmn, my_move_id):
                score += 60 if e_spd > my_spd else 30
        elif my_move_id in TAUNT_MOVES:
            score += 30

    # Enemy status is bad for us
    if e_is_status and new_e_hp > 0:
        if e_move_id in SLEEP_MOVES:
            if not my_has_status and not is_immune_status(my_pkmn, e_move_id):
                score -= 150
        elif e_move_id in SETUP_MOVES:
            score -= 80
        elif e_move_id in TAUNT_MOVES:
            score -= 40

    return score


# ============================================================================
#  MINIMAX DECISION ENGINE
# ============================================================================

def minimax_choose(battle):
    """Expectimax: weighted average of outcomes (enemy more likely to play good moves)."""
    actions = Ply.possible_moves(battle)
    if not actions:
        return Ply.choose_default_move()

    my = battle.active_pokemon
    enemy = battle.opponent_active_pokemon
    if my is None or enemy is None:
        return actions[0] if actions else Ply.choose_default_move()

    try:
        get_pokemon(my); get_pokemon(enemy)
    except Exception:
        pass

    e_moves = get_enemy_moves(enemy)
    if not e_moves:
        return heuristic_choose(battle)

    late_game = battle.turn > 40

    best_val = float('-inf')
    best_act = None

    for action in actions:
        if isinstance(action.order, Move):
            mv = action.order
            mid = mv.id

            if late_game and mv.category == MoveCategory.STATUS:
                if mid in SLEEP_MOVES and not any_enemy_asleep(battle):
                    val = 50
                else:
                    val = -100
            else:
                # Evaluate against every enemy move
                scores = []
                for emid, emv in e_moves:
                    try:
                        v = simulate_round_value(mid, mv, emid, emv,
                                                 my, enemy, battle)
                    except Exception:
                        v = 0
                    scores.append(v)

                if scores:
                    # Expectimax blend
                    avg = _mean(scores)
                    worst = min(scores)
                    val = 0.7 * avg + 0.3 * worst
                else:
                    val = 0

            # Sweep mode bonus
            if (my.boosts.get("spa",0) >= 2 or my.boosts.get("atk",0) >= 2):
                if mv.category != MoveCategory.STATUS:
                    val += 60

        elif isinstance(action.order, Pokemon):
            sw = action.order
            if sw.fainted or get_hp_frac(sw) <= 0:
                val = -9999
            else:
                val = score_switch_mm(sw, battle, my, enemy, e_moves)
        else:
            val = -999

        if val > best_val:
            best_val = val
            best_act = action

    return best_act if best_act else Ply.choose_default_move()


def score_switch_mm(switch_mon, battle, my_pkmn, enemy, e_moves):
    """Score a switch using minimax: enemy hits switch-in with their best move."""
    try:
        get_pokemon(switch_mon); get_pokemon(enemy)
    except Exception:
        return -200

    sw_hp = get_abs_hp(switch_mon)
    sw_max = get_max_hp(switch_mon)

    # Worst-case: enemy uses their most damaging move on switch-in
    worst_dmg = 0
    for emid, emv in e_moves:
        if emv.category == MoveCategory.STATUS:
            continue
        rolls = calc_damage(enemy, switch_mon).get(emid, [0]*16)
        d = max(rolls) if rolls else 0
        worst_dmg = max(worst_dmg, d)

    if worst_dmg >= sw_hp:
        return -400  # switch into KO

    new_hp_frac = (sw_hp - worst_dmg) / sw_max
    mu = evaluate_matchup(switch_mon, enemy)
    score = mu + new_hp_frac * 40 - 40  # -40 switch cost

    # Current situation check
    if my_pkmn and not my_pkmn.fainted:
        cur_mu = evaluate_matchup(my_pkmn, enemy)
        doomed = enemy_can_ko(my_pkmn, enemy)
        _, our_ko, _ = best_dmg_info(my_pkmn, enemy)

        if doomed and not our_ko:
            score += 120  # we're dying for nothing, escape
        elif cur_mu > mu - 10:
            score -= 80  # current matchup is fine, don't switch

        # Preserve Breloom for future Spores
        my_sp = my_pkmn.species.lower() if hasattr(my_pkmn, 'species') else ""
        if "breloom" in my_sp and doomed:
            unstatused = sum(1 for m in battle.opponent_team.values()
                            if not m.fainted and m.status is None)
            if unstatused > 1:
                score += 60

    # Boosted sweeper: don't switch out
    if my_pkmn and not my_pkmn.fainted:
        if (my_pkmn.boosts.get("spa",0) >= 2 or my_pkmn.boosts.get("atk",0) >= 2):
            if not enemy_can_ko(my_pkmn, enemy):
                score -= 200

    # Post-Spore: switch to sweeper
    sw_sp = switch_mon.species.lower() if hasattr(switch_mon, 'species') else ""
    if enemy.status == Status.SLP:
        if "gengar" in sw_sp and switch_mon.boosts.get("spa",0) < 4:
            score += 150
        elif "charizard" in sw_sp:
            score += 100

    return score


# ============================================================================
#  HEURISTIC FALLBACK (for when minimax can't determine enemy moves)
# ============================================================================

def heuristic_choose(battle):
    """Greedy heuristic fallback."""
    actions = Ply.possible_moves(battle)
    if not actions: return Ply.choose_default_move()
    my = battle.active_pokemon
    enemy = battle.opponent_active_pokemon
    if my is None or enemy is None:
        return actions[0]
    try: get_pokemon(my); get_pokemon(enemy)
    except: pass
    best_s, best_a = -99999, None
    for a in actions:
        try:
            if isinstance(a.order, Move):
                s = _hscore_move(a, battle, my, enemy)
            elif isinstance(a.order, Pokemon):
                s = evaluate_matchup(a.order, enemy) - 50
            else: s = -999
        except: s = -998
        if s > best_s: best_s, best_a = s, a
    return best_a if best_a else Ply.choose_default_move()

def _hscore_move(action, battle, my, enemy):
    mv = action.order
    mid = mv.id
    e_hp = get_abs_hp(enemy); e_max = get_max_hp(enemy)
    rolls = calc_damage(my, enemy).get(mid, [0]*16)
    dpct = _mean(rolls)/e_max*100 if e_max > 0 and rolls else 0
    if mv.category == MoveCategory.STATUS:
        if mid in SLEEP_MOVES: return 300
        if mid in SETUP_MOVES: return 150
        return 50
    s = dpct
    if rolls and min(rolls) >= e_hp: s += 500
    if mv.accuracy and mv.accuracy < 100: s *= mv.accuracy/100
    return s


# ============================================================================
#  FORCED SWITCH (after faint)
# ============================================================================

def score_forced_switch(sw, battle, enemy):
    if sw.fainted or get_hp_frac(sw) <= 0: return -9999
    s = evaluate_matchup(sw, enemy) + get_hp_frac(sw)*50
    _, ko, _ = best_dmg_info(sw, enemy)
    if ko: s += 120
    if ko and get_speed(sw) > get_speed(enemy): s += 80
    sp = sw.species.lower() if hasattr(sw, 'species') else ""
    if "breloom" in sp and count_alive(battle.opponent_team) > 1 and s < 50:
        s -= 40

    return s


# ============================================================================
#  TEAM PREVIEW — Charizard team with counter strategies
# ============================================================================

def charizard_teampreview(battle):
    team_list = list(battle.team.values())
    opp_team = detect_team(battle)

    # Find our Pokemon by species
    idx = {}
    for i, mon in enumerate(team_list):
        sp = mon.species.lower() if hasattr(mon, 'species') else ""
        for key in ["breloom","gengar","charizard","gyarados","donphan","snorlax"]:
            if key in sp:
                idx[key] = i
                break

    # Base scores from matchup analysis
    scores = {}
    for i, mon in enumerate(team_list):
        total = 0
        for opp in battle.opponent_team.values():
            try: total += evaluate_matchup(mon, opp)
            except: pass
        scores[i] = total

    # ---- TEAM-SPECIFIC COUNTER LEADS ----
    if opp_team == "blastoise":
        # Snorlax is the best lead: immune to Shadow Ball, tanks Psychic (20%),
        # Body Slam 2HKOs Alakazam with 30% paralyze, Thunder Punch 2x Blastoise,
        # Fire Punch 2x Roserade. Covers their whole team.
        if "snorlax" in idx:
            scores[idx["snorlax"]] += 400
        # Donphan EQ OHKOs Alakazam if they don't switch — good backup
        if "donphan" in idx:
            scores[idx["donphan"]] += 150
        # Don't lead Breloom (Alakazam Taunts before we Spore)
        if "breloom" in idx:
            scores[idx["breloom"]] -= 200

    elif opp_team == "venusaur":
        # Scizor is 4x weak to Fire. Lead Charizard to Fire Blast it.
        # Starmie (137 spd) outspeeds us but Charizard (134) is close.
        if "charizard" in idx:
            scores[idx["charizard"]] += 300
        if "gengar" in idx:
            scores[idx["gengar"]] += 100
        # Breloom is bad: Starmie/Arcanine OHKO it, Venusaur immune to Spore
        if "breloom" in idx:
            scores[idx["breloom"]] -= 150

    elif opp_team == "pikachu":
        # No fast Psychic/Fire threats to Breloom. Spore is safe.
        # Dragonite is their biggest threat (Dragon Dance sweep).
        if "breloom" in idx:
            scores[idx["breloom"]] += 300
        # Donphan Ice Shard for Dragonite chip
        if "donphan" in idx:
            scores[idx["donphan"]] += 50

    elif opp_team == "charizard":
        # Mirror: lead Gengar to OHKO their Breloom with Sludge Bomb.
        # Gengar (132 spd) outspeeds Breloom (91), Sludge Bomb is STAB+2x = guaranteed OHKO.
        # Breloom Mach Punch is immune (Ghost), Seed Bomb only does 35%.
        # This preserves OUR Breloom for Spore later.
        if "gengar" in idx:
            scores[idx["gengar"]] += 400
        # Keep Breloom alive for mid-game Spore
        if "breloom" in idx:
            scores[idx["breloom"]] -= 100

    else:
        # Unknown team: check Breloom safety
        if "breloom" in idx:
            breloom = team_list[idx["breloom"]]
            breloom_hp = get_max_hp(breloom)
            breloom_spd = get_speed(breloom)
            threats = 0
            for opp in battle.opponent_team.values():
                try:
                    if get_speed(opp) > breloom_spd:
                        get_pokemon(opp)
                        for r in calc_damage(opp, breloom).values():
                            if r and max(r) >= breloom_hp:
                                threats += 1; break
                except: pass
            if threats >= 2:
                scores[idx["breloom"]] -= 150
                if "gengar" in idx: scores[idx["gengar"]] += 200
                if "charizard" in idx: scores[idx["charizard"]] += 180
            else:
                scores[idx["breloom"]] += 300

    ordered = sorted(scores, key=lambda k: -scores[k])
    return "/team " + "".join(str(i+1) for i in ordered)


# ============================================================================
#  MASTER DECISION FUNCTION
# ============================================================================

def choose_best_action(battle):
    actions = Ply.possible_moves(battle)
    if not actions: return Ply.choose_default_move()
    my = battle.active_pokemon
    enemy = battle.opponent_active_pokemon
    if my is None or enemy is None:
        return actions[0] if actions else Ply.choose_default_move()

    # Forced switch
    if my.fainted:
        best_s, best_a = -99999, None
        for a in actions:
            if isinstance(a.order, Pokemon):
                s = score_forced_switch(a.order, battle, enemy)
                if s > best_s: best_s, best_a = s, a
        return best_a if best_a else Ply.choose_default_move()

    # Tactical override: guaranteed KO when safe to take it
    override = _check_guaranteed_ko(actions, my, enemy, battle)
    if override:
        return override

    # Use minimax for normal turns
    return minimax_choose(battle)


def _check_guaranteed_ko(actions, my, enemy, battle):
    """If we have a guaranteed KO AND will survive to use it, take it."""
    try:
        get_pokemon(my); get_pokemon(enemy)
        e_hp = get_abs_hp(enemy)
        if e_hp <= 0:
            return None
        my_spd = get_speed(my); e_spd = get_speed(enemy)
        my_hp = get_abs_hp(my)
        dmgs = calc_damage(my, enemy)
    except Exception:
        return None

    # Check if enemy can KO us first
    enemy_kos_us = False
    if e_spd > my_spd:
        try:
            e_dmgs = calc_damage(enemy, my)
            for r in e_dmgs.values():
                if r and max(r) >= my_hp:
                    enemy_kos_us = True
                    break
        except Exception:
            pass

    ko_options = []  # (priority_score, action)
    for a in actions:
        if not isinstance(a.order, Move):
            continue
        mv = a.order
        mid = mv.id
        if mv.category == MoveCategory.STATUS:
            continue
        rolls = dmgs.get(mid, [0]*16)
        if not rolls or min(rolls) < e_hp:
            continue
        # This move is a guaranteed KO
        pri = move_priority(mid)
        acc = mv.accuracy if mv.accuracy else 100

        # If enemy is faster and can KO us, only take priority KOs
        if enemy_kos_us and pri <= 0:
            continue

        sort_key = (pri * 1000, acc, _mean(rolls))
        ko_options.append((sort_key, a))

    if not ko_options:
        return None

    ko_options.sort(key=lambda x: x[0], reverse=True)
    return ko_options[0][1]


# ============================================================================
#  GENERIC TEAM PREVIEW (for other AIs)
# ============================================================================

def generic_teampreview(battle, lead_priorities):
    scores = {}
    for i, mon in enumerate(battle.team.values()):
        t = 0
        for opp in battle.opponent_team.values():
            try: t += evaluate_matchup(mon, opp)
            except: t += random.random()*5
        scores[i] = t
    team_list = list(battle.team.values())
    for i, mon in enumerate(team_list):
        sp = mon.species.lower() if hasattr(mon,'species') else ""
        for pri, name in enumerate(lead_priorities):
            if name.lower() in sp:
                scores[i] += (len(lead_priorities)-pri)*30; break
    ordered = sorted(scores, key=lambda k: -scores[k])
    return "/team " + "".join(str(i+1) for i in ordered)


# ============================================================================
#  BASIC ENGINE (for testing opponents)
# ============================================================================

def basic_choose(battle):
    actions = Ply.possible_moves(battle)
    if not actions: return Ply.choose_default_move()
    my = battle.active_pokemon; enemy = battle.opponent_active_pokemon
    if my is None or enemy is None: return actions[0]
    try: get_pokemon(my); get_pokemon(enemy)
    except: pass
    best_s, best_a = -99999, None
    for a in actions:
        try:
            if isinstance(a.order, Move):
                s = _hscore_move(a, battle, my, enemy)
            elif isinstance(a.order, Pokemon):
                s = evaluate_matchup(a.order, enemy) - 50
            else: s = -999
        except: s = -998
        if s > best_s: best_s, best_a = s, a
    return best_a if best_a else Ply.choose_default_move()


# ============================================================================
#  AI CLASSES
# ============================================================================

class AIPly1(RPly):
    TEAM = CHARIZARD
    def teampreview(self, battle):
        return charizard_teampreview(battle)
    def choose_move(self, battle):
        return choose_best_action(battle)

class AIPly2(RPly):
    TEAM = BLASTOISE
    def teampreview(self, battle):
        return generic_teampreview(battle, ["alakazam","nidoking","blastoisemega","roserade","rapidash","donphan"])
    def choose_move(self, battle):
        return basic_choose(battle)

class AIPly3(RPly):
    TEAM = VENUSAUR
    def teampreview(self, battle):
        return generic_teampreview(battle, ["scizor","starmie","nidoking","venusaurmega","arcanine","snorlax"])
    def choose_move(self, battle):
        return basic_choose(battle)

class AIPly4(RPly):
    TEAM = PIKACHU
    def teampreview(self, battle):
        return generic_teampreview(battle, ["dragonite","tyranitar","gyarados","arcanine","roserade","pikachu"])
    def choose_move(self, battle):
        return basic_choose(battle)
