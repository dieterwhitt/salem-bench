# Town of Salem simulator agent harness

We're gonna be implementing a Town of Salem harness for LLM agents. We'll be
implementing it specifically for ranked mode.

Here are some links of how the game works
gameplay:
https://www.townofsalem.io/gameplay
roles:
https://www.townofsalem.io/roles
wiki.gg
https://townofsalem.wiki.gg
fandom wiki
https://town-of-salem.fandom.com/wiki/Town_of_Salem_Wiki

The wiki pages have more info on specific roles, and edge cases that happen, for
example when multiple people visit the same player, or protection priority, etc.

We will need to implement each of the roles that can appear in ranked mode:

- Jailor
- Town Investigative
- Town Investigative
- Town Protective
- Random Town
- Random Town
- Random Town
- Random Town
- Random Town
- Godfather
- Mafioso
- Mafia Support
- Random Mafia
- Neutral Evil
- Neutral Killing

Each player will have their own private scratch space (size limited), that they
can use to take private notes. Unlike the will, this is never revealed to other
players.

The python program will manage the game state and agent invocations using langchain's
agent harness. We'll need to give the agents access to the appropriate tools like
writing to a will, their private scratch space notes or role-specific one-time actions.

## Project structure

Each role will ahve its unique code in its own directory inside of sim/roles.
This includes role-specific prompts, tools, states, and prompt output schemas.

Role specific prompts shouldn't include any strategies, just instructions on the
faction, goal, and abilities.

Store each role card in its role directory as `prompt.md`. Shared system and
phase prompts have their own Markdown files under `sim/common/prompts/`.

Common utilities like system prompts (game rules, or phase-specific prompts), base
classes, etc. go in sim/common. This is also where common prompt output pydantic
schemas will go.

sim/main.py will start the simulator.

the simulator will log events as they happen. it should be possible to view them
as a global spectator or from the POV of a single player.

Player names will be Player <number 1-15>, with the role in parentheses after.
The role is only shown when spectating, players won't see each other's roles.

## Chat

A big part of the game is the group chat. We'll implement this using a bidding system
partially inspired by this paper on a ismilar game: https://arxiv.org/pdf/2407.13943

Each phase with a chat will have a set amount of chat cycles. The number of cycles
for each phase should be configurable from settings with defaults proportional
to the times of those sections in the real game.

Each chat cycle starts with a bidding round. Each player agent is invoked in parallel with
the current chat and event log of that day/night cycle up to that point. This
includes events/messages that only that player can see, such as whispers. It also
includes the current chat cycle and the total cycles for the phase. (ex. chat cycle 1/5)

Then, each agent response with a bid of either EARLY, MIDDLE, or LATE. Ties are
randommly resolved, then agents are invoked one at a time in order from earliest
to latest. Agents have the option to write a message, whisper to another player, or
pass (no message). Messages and whispers have a character limit, which will be a game
setting, default 150. Each agent's chat message is included in the chat that the
next agent sees.

Once all chat cycles have completed, the phase ends. Chat phases are for chatting
only, and other decisions like voting will require their own phase (ex. after chat),
each agent is prompted in parallel with vote instructions. Chat phases can
be interleaved with decision phases as well.

During any typical bid invocation, the agent will also have tools to update their will, scratch space,
or do any other actions that can typically done at any time.

## Settings

Game settings like max will character length, chat cycles per phase, message
character limit, scratch space character limit, etc. will be loaded from a config.yaml
file into a pydantic settings object.

There will also be settings for choosing which models to use. There will be a town
model, a Mafia model, and a neutral model. There will also be options for a role-specific
override, which re-rolls game roles until that role is in the roster,
and assigns that model to it.

Each model's base URL, API key, and model name are stored together in the
environment. The YAML settings select a model by its profile or model name.
