# Psyche — three minds in a heroic hall

Run from the repository root:

```sh
python -m examples.psyche --human hero
python -m examples.psyche --human mael
python -m examples.psyche --human none --turns 30 --seed 7
python -m examples.psyche --human hero --presentation llm --conf conf.json
python -m examples.psyche --human none --presentation llm --turns 30 --seed 7
python -m unittest discover -s tests -p test_psyche.py
```

All three characters use the same brain rules. Only static profiles and selection
differ. The world owns bodies, food and committed public deeds. A brain receives
one private body observation and three public action reports per turn. Its
mandatory local pipeline updates homeostasis, decays emotions, processes reports
in fixed actor order, resolves confirmed goals, reinforces values after three
consistent value-relevant deeds, then offers up to two voluntary thoughts and
exactly one outward action. The 24-wave budget exceeds the 18-wave worst case.
The last choice is an identity for the presentation and selection policies, not
an extra physical action.

The psychology uses bounded slots (0–5) for emotions, relationships, memory
salience, credence, needs, values and commitments. A distinct credence slot
derives a signed belief with confidence; affective trust is independent.
Witnesses, recipients and the actor appraise the same report differently.
Memories summarize experience rather than claiming to preserve every episode.
Appraisal consumes each report exactly once. Forgiveness changes anger, not
historical injury or belief; questioning adjusts confidence, not the world.
Goal adoption and abandonment consume a thought; only a successful confirmed
deed fulfills the corresponding goal. An apology is an attempt at amends, not
automatic reconciliation. All figures and effect tables are authored game
mechanics, not validated models of human psychology.

Reasons remain separate positive and negative relations. The NPC policy ranks proposed purposes and their pursuit steps, then sums
each distinct reason and samples within the highest applicable tier; impulse
changes the temperature. A human can choose any enabled transition, regardless
of reasons. The interactive launcher shows only the human's private brain; public actions
remain visible to everyone. LLM presentation is optional and cannot change
admissibility or consequences. In autonomous LLM mode, five turns form one narrative scene by default. The
editorial projection uses confirmed deeds, selected thoughts, actual mental
changes and a bounded history of earlier pivotal deeds. Routine upkeep is
aggregated, not narrated as a checklist. No generated narration feeds back
into the game. Interactive decisions retain private, character-local
presentation; their outcomes use single-turn public scenes. If the LLM fails,
the standard presenter displays the symbolic scene evidence.

This small sandbox deliberately lacks geography, death, dialogue generation,
multi-step planning and hidden public actions. It establishes a reusable
psychological pattern; integrating it into Nine Shores requires generalizing
that example's single-hero world protocol. The roster and message count are fixed
at three in this demonstration. No core calculus changes or external libraries
are required for symbolic play.

## Rival holdings and inward conflict

The hall now contains a contested crown, scarce wealth, fighting strength and
irreplaceable heirlooms. Venture, arm, prepare, duel, raid, claim and protect
change authoritative resources. A raid may destroy an heirloom; a claim may
fail or transfer the crown. Admissible requests remain distinct from success.
Wrath, grief, regret, doubt, hubris and despair supplement the original affect
slots. Grief and despair persist until processed or relieved. Scheme adopts a
crown goal; active crown and revenge goals derive gather/strike/obsolete plans
from the observed state. Preparation and arming can advance a plan across turns.
Brooding, mourning, reconsideration and rationalization consume thought slots.
Emotional support and opposition remain independent. Social gestures remain
possible but receive situational motivations rather than unconditional rewards.

For an omniscient saga of chosen thoughts and actual motives (the default
when no human controls a character and LLM presentation is selected):

```sh
python -m examples.psyche --human none --minds all --presentation llm --turns 30 --seed 7
```

Use a character name instead of all for a restricted viewpoint, or
`--minds none` for public deeds only. In symbolic mode, minds are omitted by
default and individual turns remain unchanged. Set `--scene-turns 1` for a
per-turn LLM passage, or choose 2–10 to change scene length. The narrator never
selects actions. The plans are small declarative pursuit strategies, not
a general lookahead planner. The game has material loss and defeat but no death.

## Purpose-directed deliberation

Each brain has one foreground focus. Adopting a goal occupies that focus;
fulfillment or explicit abandonment frees it. New goals include consolidating
a reign, rebuilding a holding and securing an ally. These finish on observed
state conditions rather than the mere performance of a deed. Datalog derives
proposal priorities, pursuit steps, maintenance and reconsideration triggers.
NPCs select the highest applicable tier, using bounded stochastic preference
only among equal-tier admissible options. Severe needs interrupt action, not
commitment; obsolete or contradicted goals can be explicitly abandoned.
Equal nonzero strength permits either contest result (world scheduler choice);
NPCs prepare until stronger or maximally equipped. No plot director or
narrator selects outcomes. Human players use the same transitions and can
choose an unrelated action or abandon their purpose. The purpose planner is a
small declarative policy, not arbitrary search over future worlds.
