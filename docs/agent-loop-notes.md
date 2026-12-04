# Implementation plan

Use the 15 slots in [the project spec](salem-sim.md) and the classic Town of Salem role pool. Keep the rules in Python so the same game can run with scripted decisions or live agents.

1. Add YAML settings, model credentials, role cards and a seeded ranked roster. Give each role its own directory and validate model overrides before the draw.
2. Implement player state, audience-filtered events and ordered night resolution. Cover visits, blocks, protection, investigations and competing attacks with deterministic tests.
3. Implement the day and night loop, chat bidding, trials, private channels and win conditions. Exercise complete games with scripted agents.
4. Connect the game to LangChain with phase-specific responses and player-scoped tools. Add the CLI, spectator and player views, and instructions for running it.
5. Run the offline suite and a small live test using the supplied key and GPT-6.2 Sol. Record the observed result and any remaining limits here.

## Change log

1. Reviewed the starter repository and recorded the implementation plan. The ranked slot list in the project spec governs the draw. The initial plan placed all model connection settings in the environment.
2. Added validated YAML settings with explicit character limits and per-phase chat counts. Factions and the role override select environment-backed model profiles. Added tests for configuration errors, credential redaction and profile selection.
3. Added a seeded 15-seat draw and a directory for each of the 31 eligible classic roles. Tested every override and uniqueness across 100 draws. Documented the player's true role separately from the graveyard role announced on death. The slot list matches the publisher's [Classic Ranked announcement](https://store.steampowered.com/news/posts/?appids=334230&enddate=1665439237&feed=steam_community_announcements).
4. Connected the role abilities to ordered night resolution and audience-filtered events. Added deterministic tests for simultaneous visits, redirection, protection, jail, stolen results, and the wills and identities shown at dawn.
5. Added simultaneous bids and ballots, ordered speech, whispers, trials, private night rooms, day abilities, succession and victory checks. Tests exercise private transcripts and 60 seeded games through completion.
6. Connected the CLI to LangChain with player-bound tools and structured responses. A live GPT-6.2 Sol turn used the supplied credentials, saved the requested private note and returned a LATE bid. Added run instructions and documented the inactivity draw used for unresolved duels.
7. Updated every project Python header to put the requested author and creation date on separate lines, including all tests.
8. Verified anonymous jail speech, Mafia succession, and Witch control of the Jailor. Added the classic late-game draw and two-player rulings. A mixed live/scripted match also completed with GPT-6.2 Sol handling speech, a target choice, a daytime tool turn and a verdict.
9. Moved all 31 role cards into their own Markdown files and moved shared system, observation and phase instructions into named Markdown templates. The same whisper rules now generate the prompt's recipient list and validate delivery. Tested that every seat receives the card from its role directory. The final Markdown-based live check saved the private note and returned MIDDLE.
10. Added all eligible role cards to the shared system prompt so every player can interpret claims. Documented whisper visibility and checked that bystanders see the public notice while the text reaches the participants and living Blackmailers.
11. Moved provider model names to YAML for faction and role selections. The client sends that name directly and reads only the base URL and API key from the environment. Models can share credentials or select a separate environment prefix. A live GPT-6.2 Sol turn with the public role guide wrote its scratch note and returned MIDDLE.
12. Added a unique, immediately flushed spectator log per game with its seed and models. Public and private events carry audience labels, and dashed headings mark every day and night. Jail notices now appear under the correct night. Tested two games with the same seed and checked private audiences in the player view.
13. Labeled chat channels and colored event prefixes in the terminal. The offline log viewer uses the same colors for saved transcripts. Tested room membership, anonymous speakers, whispers and plain output for redirected logs.
14. Added the opening roster and a spectator-only survivor list at every dawn. Checked that dead seats drop out, promotions appear under the new role, and player transcripts and model observations omit the list.
15. Added a scripted spectator excerpt and a color preview showing three private channels and the next day's survivors. Verified the viewer against the same excerpt in a terminal and through a pipe.
16. Colored official verdicts, trial notices, deaths and game outcomes in live and replayed logs. Extended the preview with a scripted trial and documented chat cycles and night room membership. Verified terminal colors and plain-text output against the same transcript.
17. Ran night chats concurrently, keeping one turn per player at a time and waiting for every room before night actions. Tested all four rooms speaking together, a Medium sharing two rooms, and cancellation on a failed turn. All 25 offline tests passed. The live GPT-6.2 Sol check reached the provider, which reported an exhausted credit balance.
18. Added opt-in LangSmith tracing for games and smoke tests. YAML selects the endpoint and project, and `LANGSMITH_API_KEY` comes from the environment or `.env`. All 27 tests passed. A CLI smoke test with local endpoints delivered model and tool traces when enabled and sent no traces when disabled.
19. Made the opening and dawn rosters public by seat number, with role labels visible only to spectators. Added a daytime whisper to the log preview showing the public notice and private text. Verified player and spectator views and the colored replay.
20. Added `Game:` to game announcements in live and saved spectator transcripts. Updated the preview and checked player speech, whispers and verdict colors in both log formats.
21. Removed the `Game:` prefix from spectator announcements and restored the matching log preview.
22. Labeled the acting player's card with `Your Role:` on every turn and pointed to that heading from the shared role guide. Checked the private heading and public reference card for every eligible role.
23. Shortened the private role assignment to `Your Role: <name>`. Verified that all 31 full cards appear in the shared system prompt and each private view goes straight from the current role name to the board.
24. Made the setup and dawn survivor summaries spectator-only. Verified that player prompts get the current roster through `living_seats` without a second copy in their event history.
25. Grouped consecutive matching event headers in each agent's visible history. A three-day offline comparison with the configured chat cycles used 24.3% fewer estimated prompt-text tokens across the same 804 turns.
26. Added per-game result directories with spectator and player transcripts and JSON stats for outcomes, usage, votes, teammate whispers and deaths. All 31 offline tests passed. The live usage check requires a populated `MODEL_API_KEY`.
27. Added three retries for temporary model failures and redacted error messages in stderr and the spectator log. All 34 offline tests passed. A local endpoint verified recovery after a tool call and an incomplete game after retry exhaustion.
28. Replaced the player CLI flag with a post-draw menu listing each seat and role. Enter or EOF selects spectator. Verified player and spectator streams against saved logs and checked the menu in an interactive terminal.
29. Shortened every agent turn to the current day/night cycle and the preceding night's visible chat and action results. Tested the cutoff at dawn and through verdicts and night actions.
30. Added a streamed retry for the dictionary `reason` error. A simulated GPT-6.2 Sol endpoint returned the reported error, then delivered a typed bid on the same request with streaming enabled.

31. Skipped daytime and nighttime dead chat when the roster has no Medium, saving both bid and speech calls. Tested both phases with a forged graveyard role and with the only Medium dead.
32. Deferred automatic two-player stalemate wins until a pending Jester haunt resolves. Tested a Transporter and Mafioso endgame with and without a haunt.
33. Removed daytime dead chat and limited the nighttime room to nights when a living, unjailed Medium can hear the dead. Verified that a dead Medium can still choose a living player at dusk for a private seance.
34. Set the default chat cycles to one per nomination attempt, one for defense, and two for judgement in both YAML and the built-in settings.
35. Added three configurable public postgame chat cycles after the result. Every seat, including dead and silenced players, can discuss the game. Messages appear in all transcripts and count under Postgame chat.
36. Labeled postgame speakers as alive or dead in player views and spectator logs.
37. Added the configured character limit to the speech tool schema so agents can revise overlong messages and whispers before delivery. Split the delivery notices for empty and overlong text and tested a retry with a custom limit.
38. Increased provider retry waits to 10, 20, and 40 seconds with up to two seconds of jitter. Tested short and long provider delay hints and the two-minute cutoff.
39. Added a configurable 120-second turn deadline to the system prompt. Timeouts log and count the default action without retrying. A simulated game completed after 30 HTTP 504 responses, one request per turn.
40. Reduced the default postgame chat to two cycles. Each timeout now places a private notice at its original point in the player's event history, naming the missed decision and its fallback.
41. Documented basic defense on the Arsonist, Godfather and Werewolf cards.
    Added the attack and defense tiers to the shared rules.
42. Compared the shared cards with the engine. Missing public rules include
    Sheriff detection, Investigator result groups, Disguiser effects on visit
    reports, role uniqueness, jail retaliation, and two-player endgames.
43. Added those public mechanics to the shared rules and role cards, along
    with trial limits, blackmailed voting and Mafia promotions. Stated faction
    goals once and checked the Investigator card against every reachable result
    group. The shared prompt grew by 143 tokens using the o200k_base estimate.

44. Removed Coven-only poison, cure and trap messages from the Ranked
    Hypnotist action schema and listed the five remaining effects on its card.
45. Each private timeout notice now reminds the agent to skip unneeded tool
    calls and submit sooner on its next turn.
46. Parallelized speech within each bid group. Tied players choose before
    their messages are published in seeded order. Later groups see all earlier
    messages they can hear, including whispers. Chat history and cycle counts
    follow the existing settings.
47. Added `chat_speech_mode` with `batched_by_bid` (default) and `sequential`.
    Both use seeded tie order. The bid prompt describes the selected mode.
48. Documented context for all turn types in the README. In a 2,046-turn
    scripted game, visible history accounted for 50% of estimated input.
    Recounting with only the latest 15 ordinary public messages would save
    13% on total input if applied to bids, or 33% if applied to every turn.
    The measurement used o200k_base, mocked model requests, and no paid calls.
49. Added per-model reasoning effort and configured Sol to request low effort.
    The existing deadline still applies across the entire turn, with a legal
    default when the provider times out or the turn expires.
50. Reverted the reasoning-effort setting. The simulator enforces the same
    turn deadline and fallback for every configured model.
51. Added PASS bids and configurable daily and trial chat credits. Stats
    distinguish voluntary passes, timeouts and exhausted credits. The system
    prompt now says there is no voting on day one.
52. Made sequential speech the default while keeping simultaneous bids and
    parallel night rooms. Aligned Python's defaults with the checked-in
    125-character message limit and two discussion cycles. Scripted games
    completed in both speech modes. The live smoke test lacked a model API key.

## Future LLM game reviewer

Use the saved transcripts to identify who claimed which role and when. For
example, “Sheriff?” could be a question to another player, and “TI here” claims
an alignment without naming a role. Account for quotations and retractions.
Check factual accuracy against the speaker's role at that point in the spectator
log. Assess bluff persuasiveness and coordination from what each listener could
see, citing the exchange and any subsequent response or vote. Leave ambiguous
claims unscored. Literal role-name matches are too narrow for scoring deception.
