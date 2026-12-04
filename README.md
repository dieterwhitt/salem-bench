# Town of Salem simulator

Run a 15-player Classic Ranked game with LangChain agents. The shared system
prompt includes every eligible role card. Each private turn gives the player
their current role name, board state, visible events and phase instructions.
Each turn includes events visible to that seat from the preceding night and
the current day/night cycle so far. For example, Day 3 discussion includes
Night 2 chat and private results, followed by Day 3 dawn and discussion.
Consecutive messages with the same day, phase, audience and channel share a header.

Edit a role's `prompt.md` in [sim/roles](sim/roles) to change its card.
Shared system, player-view and phase templates live in
[sim/common/prompts](sim/common/prompts). A new simulator process reads edits.

### What each model request contains

Every turn starts a fresh conversation with the shared rules, all 31 role cards,
and the turn deadline. The user message contains the seat, role, day, phase,
board, visible events, and the current instruction. The board includes living
seats, public graveyard roles, revealed Mayors, and the player's will, scratch
space and character limits. When applicable it also includes remaining uses,
Mafia teammates, the Executioner's target, doused seats, or the Jailor's prisoner.

| Turn | Instruction and tools supplied with that view |
| --- | --- |
| Chat bid | Room, cycle, speaking order or PASS, and daytime credits when applicable. Can write scratch, update their own will if alive, and use an eligible daytime ability in day chat. |
| Chat speech | Room, cycle, public speaking permission, whisper recipients, and character limit. Send a message, whisper or pass. |
| Nomination | Nominate another living seat or pass. |
| Verdict | Defendant's seat. Vote guilty, innocent or abstain. |
| Dusk | Eligible players can finalize a daytime ability, write notes or update their own will if alive. Finish with an empty response. |
| Night action | Role-specific decision and legal target lists. Two-target roles also see second targets and whether they must differ. Can write scratch and, if alive, update the will. |
| Postgame | The result and postgame announcement appear in history. Regular bid and speech turns include living and dead speakers. Only the final bid or speech tool is offered. |
| Smoke test | One opening bid turn asks the selected seat to write a scratch note and submit a bid. |

The provider also receives the structured response schema for that turn and the
schemas for its available tools. A follow-up after a tool call or an invalid
response includes the original context plus that turn's calls and feedback.
Dawn announcements and timeout notices enter event history without a model call.

## Run

Use Python 3.12 or later and install the locked dependencies with `uv sync`.
Copy `.env.example` to `.env` if you need a new credentials file. Supply the
model base URL and API key there. Choose provider model names in `config.yaml`.

```bash
uv run python -m sim.main --seed 1
uv run python -m sim.main --smoke-test --seed 1
```

After the role draw, the console lists each seat and its role. Enter a seat
number to follow that player, or press Enter for the spectator view. Typing
`spectator` or `0` also selects it. An unattended run with stdin at EOF uses
the spectator view. The menu goes to stderr so stdout contains the chosen view.

The first command runs a full game. The smoke test checks a private scratch
write in one paid bidding turn for the selected player, or Player 1 if you
choose spectator. The seed controls the roster, game effects and bidding ties.
Live model replies can vary.

Every full game prints its results directory at startup.

```text
results/game-<timestamp>-<unique-id>/
  spectator.log
  players/player-01.log ... player-15.log
  stats.json
```

The spectator transcript records the seed, models by seat and each spectator
event as it happens. The player transcripts contain only events visible to
their seat, including anonymous chat and permitted whispers. Dashed headings mark
each day and night. Audience labels identify public events and private
recipients. The spectator transcript lists living seats and their roles at
setup and each dawn. Agents get the current seat numbers in `living_seats`.
The game announces its outcome and winning seats before opening postgame chat.

Both console choices save every transcript. Files are flushed during play
and can be replayed with `python -m sim.logs PATH`.

`stats.json` contains the seed, run status, a game-wide `summary`, and `players`
keyed by seat. It records the engine outcome, winning seats and unique winning
models, original and final roles, and when and how each player died. The
winning faction describes the primary outcome. Winning seats also include
individual winners such as a Jester. A draw has a null winning faction.

- `days_started` includes the opening day and the final dawn. `nights_started`
  counts nights actually entered. `agent_invocations` counts attempted agent
  calls and `turns` counts resolved decisions. `timed_out_turns` counts the
  subset that used the default action after a timeout.
- `model_replies` includes tool follow-ups in returned agent conversations.
  Token totals sum the provider metadata on `replies_with_usage` replies.
- `chats` and `chats_by_channel` count delivered messages, one per whisper.
  `voluntary_pass_bids` counts players opting out at bidding,
  `voluntary_speech_passes` counts passes after taking a speaking slot, and
  `exhausted_chat_cycles` counts seat-cycles blocked by the credit limit.
  `timed_out_chat_bids` and `timed_out_chat_speeches` count timeout defaults.
  `chat_passes` includes both voluntary and timed-out speech passes.
- `teammate_whispers` counts whispers sent within Town or within Mafia.
  `nominations_with_teammate` counts a player's valid nominations where another
  teammate chose the same target on that ballot. Nominations and verdict counts
  give each voter one observation, including the Mayor.
- `graveyard_reveals` compares the published role at death to the actual role.
  `deaths_by_cause` counts each distinct cause in a simultaneous death.

A full run starts with status `running` and writes `completed` at the end.
If it exits on an exception or keyboard interrupt, it writes `incomplete`
with the counts so far. The smoke test exercises one turn separately.

Set `agent_turn_timeout_seconds` in `config.yaml` to set the time limit for
each agent decision. The default is 120 seconds. The system prompt gives agents
this limit, which covers all model calls, tool calls, and retry waits for that
turn. If the deadline expires or the provider reports a timeout, that seat
immediately uses its default. Bids default to `PASS`, chat passes, verdicts
abstain, and nominations and night actions select no target. Completed tool
actions still count. A private notice appears in the affected seat's event history
at the point of the timeout and follows the usual context window. For chat turns,
it names the room and cycle. Spectators can see the notice too.

Other temporary provider errors get up to three retries per model request, including
requests made after a tool runs. Completed tools run only once. Each failed
attempt writes the seat, model, attempt number and provider message to stderr
and, during a full game, to `spectator.log`. The three retries wait 10, 20,
and 40 seconds, plus up to two random seconds to stagger players. A longer
`Retry-After` takes precedence. The total wait for each retry is capped at two
minutes. If the provider requests more than two minutes, tells the sim to stop,
or reports invalid credentials or exhausted quota, the request fails immediately.
If a provider reports that a dictionary has no `reason` attribute while
decoding a reply, the next eligible attempt requests a streamed response
from the same endpoint. It counts toward the same retry limit.

Chat lines have colored channel labels. In official notices, **guilty** and
deaths appear red, **innocent** and acquittals green, and **abstain** and the
start of a trial yellow. The final game outcome appears magenta. Try the
scripted example below, or replace its path with any saved game log.

```bash
uv run python -m sim.logs docs/log-example.txt
```

In the example, everyone sees that Player 3 whispered to Player 1. The cyan
`[Whisper]` line shows the words. The sender, recipient, living Blackmailers
and spectators can read them. The viewer works offline. Set `NO_COLOR=1` for
plain terminal output.

![Spectator log showing night chats, the dawn roster, a public whisper notice and its private text, and trial verdicts](docs/log-preview.png)

A full game can make hundreds of paid model calls. An eligible speaker bids
once per cycle. Only bids of `EARLY`, `MIDDLE` or `LATE` trigger a speaking
turn. Tool use can add requests.
To run the rules and agent-loop tests offline, use
`uv run python -m unittest discover -s tests`.

## Configuration

Edit `config.yaml` or select another file with `--config PATH`. The character
limits apply separately to chat, wills and scratch space. Each phase's cycle
count sets its number of bid-and-speak rounds. Zero skips that phase's chat.
Nominations, verdicts and night actions still run.

Each living player starts each day with `daily_chat_credits` (default 2).
Whenever a nomination succeeds and a trial opens, each living player gains
`additional_chat_credits_per_trial` (default 1). A balance can reach the daily
grant plus one refill (default 3). A delivered town message or whisper costs 1.
Public messages from the defendant are free during defense, judgement and last
words. Passing at either step, voting and using role abilities are free.
At zero credits the game skips the bid and speech unless the defendant can
speak for free. A player with a daytime ability can still take a tool turn.
Night and postgame chat use no credits.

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

### LangSmith tracing

Tracing is off by default. To trace a game or smoke test, add your
`LANGSMITH_API_KEY` to `.env` or the process environment and enable tracing
in `config.yaml`. Set the endpoint and project to the destination you use.

```yaml
langsmith:
  tracing_enabled: true
  endpoint_url: https://api.smith.langchain.com
  project_name: salem-sim
```

Run the usual game command. The selected project receives agent inputs,
responses and tool calls, which can include hidden roles and private notes.

## Game rules

### Chat cycles

Each cycle begins with simultaneous bids. Bid `PASS` to skip speaking, or
`EARLY`, `MIDDLE` or `LATE` to take a turn. Set `chat_speech_mode` in
`config.yaml` to choose how ties work in every room, including postgame.

- `sequential` (default) lets tied speakers act one at a time in seeded order.
  Each sees the preceding messages they can hear, including within a tie.
- `batched_by_bid` lets tied speakers act together. The game delivers
  their messages in seeded order before the next group speaks.

In both modes, separate night rooms run concurrently. The speech
response schema uses `message_char_limit` for public messages, private chat,
and whispers. An overlong response gives the agent a chance to shorten it
during the same turn.

| Phase | Default cycles | Who gets to speak or act |
| --- | ---: | --- |
| Day 1 opening | 1 | The living can speak publicly or whisper, then the game goes to dusk. |
| Dawn, Day 2 onward | 0 | The game announces deaths publicly and lists survivors for spectators. |
| Discussion | 2 | The living can speak publicly or whisper. |
| Voting | 1 per attempt | Open discussion, then each living player nominates another or passes. A candidate needs more than half the living seat count in votes to go on trial. If nobody qualifies, trials end for the day. |
| Defense | 1 | Only the defendant can address the town. Other eligible speakers can whisper or pass. |
| Judgement | 2 | The floor reopens, including to the defendant. After chat, the other living players vote guilty, innocent or abstain. |
| Last words | 1 | If guilty votes outweigh innocent votes, the defendant gets the floor once more before hanging. A tie or innocent majority acquits and voting can reopen. |
| Dusk | 0 | One final chance to use a daytime ability, such as choosing a prisoner. |
| Postgame | 2 | After a win or draw, every player, living or dead, can speak publicly or pass. |

Set `chat_cycles_per_phase.postgame` to `0` to skip the discussion. Postgame
messages label each speaker as `[alive]` or `[dead]` in every transcript and
count under `Postgame chat` in the channel statistics.

A revealed Mayor's nominations and verdicts count triple. A day allows up to
three trials and one hanging. Blackmailed players can vote but cannot chat
during the day. Only living players take daytime chat turns. A dead Medium
can choose a living player at dusk for a private seance that night.

### Who can talk at night

The private rooms run at the same time. Each gets **2 cycles** by default.
A player in two rooms takes one turn at a time across both. Spectator
logs show messages in the order they arrive, with each room labeled. Public town
chat and ordinary whispers are only available during the day.

| Room | Who can talk |
| --- | --- |
| Jailor chat | The Jailor and their prisoner. The prisoner sees the speaker as “Jailor.” |
| Mafia chat | Living, unjailed Mafia, when at least two are available. |
| Dead chat | Opens when at least one player is dead and at least one living Medium is free from jail. All dead players and all unjailed living Mediums participate. Living Mediums speak as “Medium.” |
| Medium seance | A dead Medium and one chosen living player, once per Medium per game. The living player sees “Medium.” |

After the rooms finish, eligible players choose night actions privately and
simultaneously. The game resolves them in role order and advances to dawn.

The graveyard shows the role announced at death, which a Janitor can hide or a
Forger can replace. Scratch space stays private after death. If a Jester hanging
leaves two opponents in a stalemate, the game resolves the haunt and other night
actions before deciding the winner. Two deathless day/night cycles can produce
a draw from day seven onward.

See the [project spec](docs/salem-sim.md) and
[numbered implementation notes](docs/agent-loop-notes.md).
