# Town of Salem simulator

Run a 15-player Classic Ranked game with LangChain agents. Every agent receives
the public ranked role guide along with its own role card, legal decisions,
private notes and filtered event history.

Edit a role's `prompt.md` in [sim/roles](sim/roles) to change its card.
Shared system, player-view and phase templates live in
[sim/common/prompts](sim/common/prompts). A new simulator process reads edits.

## Run

Use Python 3.12 or later and install the locked dependencies with `uv sync`.
Copy `.env.example` to `.env` if you need a new credentials file. Supply the
model base URL and API key there. Choose provider model names in `config.yaml`.

```bash
uv run python -m sim.main --smoke-test --player 1 --seed 1
uv run python -m sim.main --seed 1
uv run python -m sim.main --player 7 --seed 1
```

The first command runs one paid bidding turn and checks a private scratch write.
The second streams a full game as a spectator. The third starts a new game from
Player 7's perspective. The seed controls
the roster, game effects and bidding ties. Live model replies can vary.

Every game writes its own UTF-8 transcript under `logs/game-*.log` in the
working directory and prints the path at startup. The file records the seed,
models by seat, and each spectator event as it happens. Dashed headings mark
each day and night. Audience labels identify public events and private
recipients. Spectators see the living seats and their current roles on day one
and after each night's deaths and promotions. A completed game ends with its
outcome and winning seats.

With `--player`, the terminal shows that player's view and the file still
contains the full spectator transcript, including whispers and role assignments.
Redirect stdout to save the player view separately.

Chat lines identify their channel, including Jailor chat, Mafia chat, Dead chat,
Medium seances and whispers. At night a living Medium speaks in Dead chat.
The terminal colors phase, audience and channel labels. Try the scripted
example below, or replace its path with any saved game log.

```bash
uv run python -m sim.logs docs/log-example.txt
```

The viewer works offline. Set `NO_COLOR=1` for plain terminal output.

![Spectator log showing Jailor chat, Mafia chat, a Medium seance and the dawn roster](docs/log-preview.png)

A full game can make hundreds of paid model calls. In each chat cycle, every
eligible speaker gets a bid turn and a speaking turn. Tool use can add requests.
To run the rules and agent-loop tests offline, use
`uv run python -m unittest discover -s tests`.

## Configuration

Edit `config.yaml` or select another file with `--config PATH`. The character
limits apply separately to chat, wills and scratch space. Each phase's cycle
count sets its number of bid-and-speak rounds. Zero skips that phase's chat.
Nominations, verdicts and night actions still run.

Enter provider model names under `models.town`, `models.mafia` and
`models.neutral`. These share `MODEL_BASE_URL` and `MODEL_API_KEY` by default.
A role override rerolls the roster until the named role appears and gives one
matching seat its model. In the example below, the Jailor uses a second endpoint
with `MODEL_ALT_BASE_URL` and `MODEL_ALT_API_KEY` from the environment or `.env`.

```yaml
models:
  town: gpt-6.2-sol
  mafia: gpt-6.2-sol
  neutral: gpt-6.2-sol
  override:
    role: Jailor
    model: my-local-model
  credential_env_prefixes:
    my-local-model: MODEL_ALT
```

## Game rules

The simulator uses the classic role pool and the slot list in the project spec.
The first day has discussion only. Later days can have up to three trials and
one hanging. Night decisions resolve together. The graveyard displays the role
announced at death, which a Janitor can hide or a Forger can replace. Scratch
space stays private after death.

Game time advances in rounds. Players submit one nomination per ballot. When
competing factions remain, the engine resolves ranked two-player stalemates.
Two deathless day/night cycles can produce a draw from day seven onward.

See the [project spec](docs/salem-sim.md) and
[numbered implementation notes](docs/agent-loop-notes.md).
