# dieter whittngham
# 12/03/2026
from collections import defaultdict
from dataclasses import dataclass

from sim.common.actions import Pair, Target
from sim.common.game import Game
from sim.common.role import Role
from sim.roles import Arsonist, Framer, Jester, Werewolf
from sim.roles.forger import Forge


@dataclass(frozen=True)
class Attack:
    """A pending hit, applied after visits and defenses are established."""

    attacker: int
    target: int
    power: int # basic 1, powerful 2, unstoppable 3
    cause: str # public cause, which can conceal the individual killer
    direct: bool # whether a bodyguard can intercept this attack


class Night:
    """Resolve one simultaneous decision round before publishing dawn deaths."""

    def __init__(self, game: Game, choices: dict[int, Target]):
        self.game = game
        self.actions: dict[int, Target] = {} # working copies for redirection
        self.visitors: dict[int, list[int]] = defaultdict(list) # house to visitors
        self.blocked: set[int] = set() # canceled night abilities
        self.controllers: dict[int, int] = {} # controlled seat to witch
        self.raised: dict[int, int] = {} # corpse to retributionist
        self.disguises: dict[int, int] = {} # mafia seat to apparent identity
        self.examined: set[int] = set() # frames expire after all investigations
        self.healers: dict[int, list[int]] = defaultdict(list)
        self.guards: dict[int, list[int]] = defaultdict(list)
        self.defense = {s: p.role.defense for s, p in game.players.items()}
        self.attacks: list[Attack] = [] # simultaneous, including retaliation
        self.executed: int | None = None # prevents a jailed killer retaliating
        self.bloody: set[int] = set() # wills lost to serial killer retaliation
        self.cleaners: dict[int, list[int]] = defaultdict(list)
        self.forgeries: dict[int, Forge] = {}
        self.bugs: dict[int, int] = {} # spy to observed house
        self.feedback: dict[int, list[str]] = defaultdict(list) # bug-visible events
        for s, p in game.players.items():
            role = p.role
            haunting = isinstance(role, Jester) and role.haunt
            if role.schema and (p.alive or haunting):
                action = choices.get(s, role.schema())
                if not isinstance(action, role.schema) or not role.check(game, s, action):
                    raise ValueError(f"Illegal night choice by Player {s}")
                self.actions[s] = action.model_copy()

    def info(self, seat: int, text: str) -> None:
        """Deliver an ability result to its controller or original owner."""
        owner = self.controllers.get(seat, self.raised.get(seat, seat))
        self.game.emit(text, {owner})

    def notice(self, seat: int, text: str) -> None:
        """Deliver feedback to the target and record it for a spy bug."""
        self.game.emit(text, {seat})
        self.feedback[seat].append(text)

    def transport(self, first: int, second: int) -> None:
        """Swap destinations of later, redirectable abilities."""
        swap = {first: second, second: first}
        for seat, action in self.actions.items():
            role = self.game[seat].role
            if role.name in {"Transporter", "Jailor", "Jester", "Veteran"}:
                continue
            if action.target != seat:
                action.target = swap.get(action.target, action.target)
            if isinstance(action, Pair):
                action.second = swap.get(action.second, action.second)
        for s in swap:
            self.notice(s, "You were transported.")

    def control(self, witch: int, seat: int, destination: int) -> None:
        """Steal information and redirect one eligible ability."""
        role = self.game[seat].role
        self.info(witch, f"Player {seat} is {role.name}.")
        self.notice(seat, "You were controlled.")
        if role.control_immune or seat not in self.actions:
            return
        self.controllers[seat] = witch
        action = self.actions[seat]
        if role.name == "Jailor":
            # control can only execute the selected prisoner
            legal = role.targets(self.game, seat)
            action.target = destination if destination in legal else None
        elif isinstance(action, Pair):
            if action.second is not None:
                action.target = destination
        elif role.charges != 0 or (
            role.name in {"Bodyguard", "Doctor"} and destination != seat
        ):
            action.target = destination

    def block(self, blocker: int, seat: int) -> None:
        """Cancel the target's action or trigger its roleblock reaction."""
        role = self.game[seat].role
        if role.block_immune:
            self.notice(seat, "Someone tried to roleblock you. You were immune.")
            if role.name == "Serial Killer" and not self.actions[seat].cautious:
                self.attack(seat, blocker)
                self.bloody.add(blocker)
        else:
            self.notice(seat, "You were roleblocked.")
            self.blocked.add(seat)

    def mafia_order(self, godfather: int, target: int) -> None:
        """Delegate the single faction kill to an available mafioso."""
        for s in self.game.living:
            if self.game[s].role.name == "Mafioso" and s not in self.blocked:
                if s != self.game.prisoner:
                    self.actions[s].target = target
                    return
        self.visitors[target].append(godfather)
        if target != self.game.prisoner:
            self.attack(godfather, target, cause="Mafia")

    def apparent(self, seat: int, detect_douse: bool = False) -> Role:
        """Choose the identity seen by a sheriff or investigator."""
        if self.game[seat].framed:
            return Framer()
        if detect_douse and self.game[seat].doused:
            return Arsonist()
        return self.game[self.disguises.get(seat, seat)].role

    def attack(self, actor: int, target: int, power: int = 1, *,
               cause: str | None = None, direct: bool = True) -> None:
        """Queue damage without suppressing the victim's simultaneous action."""
        self.attacks.append(Attack(actor, target, power,
                                   cause or self.game[actor].role.name, direct))

    def prepare(self, seat: int) -> bool:
        """Record visits and determine whether the ability can resolve."""
        role = self.game[seat].role
        action = self.actions[seat]
        if seat == self.game.prisoner or seat in self.blocked:
            action.target = None
            return isinstance(role, (Arsonist, Werewolf))
        targets = [action.target]
        if role.visits == 2:
            targets.append(action.second)
        houses = [s for s in targets[:role.visits] if s is not None]
        for target in houses:
            if target != seat:
                self.visitors[target].append(seat)
        if self.game.prisoner in houses:
            self.info(seat, "Your target was in jail.")
            if isinstance(role, Arsonist):
                action.target = None
            return isinstance(role, (Werewolf, Arsonist))
        return action.target is not None or role.passive

    def run(self) -> None:
        """Resolve redirects, blocks, visits, abilities, attacks and deaths."""
        game = self.game
        game.phase = "night actions"
        for s in game.living:
            game[s].silenced = False
            if getattr(game[s].role, "guilty", False):
                self.attack(s, s, 3, cause="guilt", direct=False)
        # early roles can create or redirect actions that later roles will visit
        for priority in range(5):
            for s in sorted(self.actions):
                role = game[s].role
                if role.priority == priority and self.prepare(s):
                    role.apply(self, s, self.actions[s])
        ready = [s for s in self.actions
                 if game[s].role.priority >= 5 and self.prepare(s)]
        for s in sorted(ready, key=lambda n: game[n].role.priority):
            game[s].role.apply(self, s, self.actions[s])
        prisoner = game.prisoner
        if prisoner and prisoner != self.executed:
            role = game[prisoner].role
            wolf = isinstance(role, Werewolf) and game.full_moon
            stab = role.name == "Serial Killer" and not self.actions[prisoner].cautious
            if wolf or stab:
                jailor = next(s for s in game.living if game[s].role.name == "Jailor")
                self.attack(prisoner, jailor, 2 if wolf else 1)
                if stab:
                    self.bloody.add(jailor)
        for s in self.examined:
            game[s].framed = False
        self.resolve_attacks()
        game.prisoner = None

    def resolve_attacks(self) -> None:
        """Settle protection and publish all casualties together at dawn."""
        game = self.game
        deaths: dict[int, list[str]] = defaultdict(list)
        for hit in self.attacks:
            target = hit.target
            if not game[target].alive:
                continue
            guards = self.guards[target]
            if hit.direct and guards:
                guard = guards.pop(game.rng.randrange(len(guards)))
                self.attack(guard, hit.attacker, 2, direct=False)
                self.attack(hit.attacker, guard, 2, cause="guard duty", direct=False)
                self.notice(target, "You were protected by a Bodyguard.")
                continue
            defense = self.defense[target]
            if healers := self.healers[target]:
                defense = max(defense, 2)
                for doctor in healers:
                    self.info(doctor, f"Player {target} was attacked.")
            if hit.power > defense:
                deaths[target].append(hit.cause)
                self.notice(target, f"You were fatally attacked by {hit.cause}.")
                if hit.cause == "Vigilante" and game[target].role.faction == "Town":
                    game[hit.attacker].role.guilty = True
            else:
                self.info(hit.attacker, "Your target survived the attack.")
                self.notice(target, "You were attacked and healed." if healers
                            else "Your defense stopped an attack.")
            if game[target].role.name == "Witch":
                game[target].role.defense = 0
        for spy, target in self.bugs.items():
            for message in self.feedback[target]:
                self.info(spy, f"Bug on Player {target}: {message}")
        game.begin_period("dawn")
        for seat, causes in deaths.items():
            player = game[seat]
            role, will = player.role.name, player.will
            if cleaners := self.cleaners[seat]:
                for cleaner in cleaners:
                    game.emit(f"Player {seat} was {role}. Will: ", {cleaner},
                              content=will)
                role, will = "Cleaned", ""
            elif forge := self.forgeries.get(seat):
                role, will = forge.role, forge.will
            if seat in self.bloody:
                will = ""
            game.death(seat, causes, role, will)
        game.succession(deaths.keys())
        game.show_living()
