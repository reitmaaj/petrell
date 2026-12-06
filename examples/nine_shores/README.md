# The Nine Shores

An open-ended mythological sandbox. The hero, a mighty spear-bearing wanderer,
enters an existing world of five communities, four dangerous creatures and
two shrines. No quest chain, chosen-one prophecy, final boss or victory
condition determines the story. Every actual hero action advances the
seasonal world once. The hero can die; otherwise play may continue without
a fixed turn limit.

## Play

From the repository root:

    python -m examples.nine_shores --presentation symbolic
    python -m examples.nine_shores --presentation llm --conf conf.json
    python -m examples.nine_shores --replay peacemaker --presentation symbolic
    python -m examples.nine_shores --replay raider --presentation symbolic
    python -m examples.nine_shores --replay wanderer --presentation symbolic

The existing LLM configuration works unchanged. The launcher defaults to
a poetic style inspired by Eddic alliteration, Kalevala parallelism and
Homeric epithets. It uses the ordinary Petrell presenter; the game does not
require an LLM. Override the style with `--style "..." `, or choose
`--presentation-mode round` to avoid repeating the state before each menu.
Press s in LLM mode to see the exact symbolic representation. Numbered
menus choose the underlying legal transition, not model-generated actions.
Pass (0) does not advance physical time; choose wait for that. Quit with q.

Replay files contain only named player actions. The launcher checks each
against the actual legal menu and prints hero state and world reports.
That diagnostic replay output is omniscient; player-local model requests
remain private unless spectator mode is explicitly enabled. Seed zero
selects the canonical first tied instance; other seeds randomize ties
within the same rule priority and may make a recorded action illegal.
The recordings describe seed zero.

## Geography

| Place | Inhabitants and features |
| --- | --- |
| Hall of Ash (ash) | Hroth, chief; Svan, champion; Egil, skald |
| Great Ford (ford) | Mael, Lug, Bran |
| Reedlands (reeds) | Aino, Veli, Siofra |
| Fields of Gold (goldfields) | Eochaid, Finn, Orla |
| Thunder Coast (thunder) | Runa, Tor, Niamh; serpent |
| Ironwood (ironwood) | Great boar |
| Crown of Frost (frost) | Giant |
| Barrow (barrow) | Draugr; ancestral shrine |
| Godstone (godstone) | Shrine of the Stormmother |

The undirected road graph has sixteen edges. See the edge facts in both
documents. All nine regions are reachable. Communities occupy five fixed
sites. Chiefs represent their councils, champions their fighting strength,
and skalds their local oral tradition; these fifteen named roles are not
fifteen independent simulated bodies. The four creatures have independent
predation allowances, but fixed lairs. The two spirits are shrine powers,
not autonomous agents. Migration transfers fighting strength between
settlements, not their geographic location.

## World mechanics

Hero vitality 0–8, gold 0–6, provisions 0–8, favour 0–3. Initial values:
8, 2, 2, 0. A settlement tracks food 0–12, fighting strength 0–6,
wealth 0–6, a single current grievance and its oath with the hero.
A grievance represents the latest actionable injury, not an entire
kinship history. All arithmetic is finite lookup-table logic.

Every admitted hero request runs the following phase cycle:

1. **Hero action:** move, wait, rest, forage, hunt, buy, sell, gift,
   compensate, swear, call, honor, break, hospitality, plunder, challenge
   or offer.
2. **Harvest:** each settled region changes stock by season. Ordinary
   regions gain 0, -2, +2, +3 in autumn, winter, spring, summer respectively;
   the Fields of Gold gain one extra up to +3. Stock saturates.
3. **Predation:** each living creature can consume one food from a nearby
   settlement. Killing the creature removes its future predation.
4. **Councils:** one bounded action per settlement. Vengeance, peaceful
   trade, raiding, migration and recruitment become possible according to
   the current grievance, local scarcity, comparative fighting strength
   and neighbouring resources. Otherwise the council remains quiet.
5. **Songs:** each skald can tell one unknown deed learned from a hero
   present there or a nearby settlement where the story is already known.
   Songs spread through routes of up to two edges and affect hospitality.
6. Advance the season; publish one observation; reach quiescence.

The world uses the engine's greedy maximal batches. In each phase,
substantive rules take priority over quiet fallback rules; contention for
a settlement's mutable record can prevent an action from fitting into
the same wave. Rule-order priority plus seed-dependent tie-breaking lives
in the scenario's selector, not in the physical effects. This is not
a fully simultaneous conflict-resolution system: conflicting writes
serialize or select the quiet alternative.

Hero travel consumes one carried provision when available, but does not
inflict hunger damage. Rest consumes a provision and restores one vitality;
forage gains one in wilderness. Hunting deals three damage and costs two
vitality; one unit of divine favour changes these to four and one, consuming
the favour. A kill yields three provisions (capped). Both hunter and beast
can die in the same encounter. Offer one gold at a shrine for one favour.
A living hero may buy two provisions for one gold, sell one for one gold,
gift two, or give one gold to clear a local grievance. An oath can be sworn
in an ungrieved community, called once for two supplies, honoured by
returning two supplies, or broken, creating a grievance against the hero.
Plunder takes two provisions, inflicts up to two wounds on the hero and
removes one local fighting-strength unit. Challenging a local champion
costs one vitality and one local fighting-strength unit, not necessarily
the champion's life. Retaliation can cost another vitality during the
council phase.

Positive deeds (slayer, giver, peace) can open hospitality if the community
has heard no tale of raiding or oath-breaking, has adequate stock, and
holds no grievance against the hero. All seven deed categories are finite
flags, not an unbounded event history. The hero remembers their own deed
flags; each community separately learns songs. The brain receives one
current local observation including season, local stocks, creature,
predation, council report, last action and outcome, local tales, and
personal deed flags. There is no global map of dynamic states in the
brain, and the previous observation is consumed by every physical action.
The public map and actor titles are static knowledge. Death produces a
final observation; the last acknowledgement ends the game.

## Emergence, not plot

A direct counterfactual is available at the initial state. If the hero
waits, the hungry Hall of Ash raids the Great Ford after harvest and
predation. If the hero instead gives two provisions to Ash, the stock
increases beyond its raiding threshold; that raid is not admitted on
the first turn. This is a general interaction between the gift, harvest,
predation and council rules, not a quest trigger.

### The peacemaker — 18 turns

| Turns | Actual state trajectory under canonical arbitration |
| --- | --- |
| 1–2 | Walk to Great Ford, observe Ash's raid, compensate the Ford. |
| 3–5 | Travel to Ironwood, wound and then slay the boar. |
| 6–10 | Forage, return via Ford, bring two provisions to Ash. |
| 11–16 | Swear an oath, journey to Godstone, gather provisions, return. |
| 17–18 | Fulfil the oath and wait through another season. |

The hero ends alive at Ash with vitality 4, one gold and no carried food.
The boar is dead; Ash's oath is fulfilled. Songs of compensation, slaying,
generosity and oath-keeping are known in all five settlements. Other
settlements continue to raid, trade and recruit; the hero has not ended
all conflict. The hero may keep playing.

An original poetic rendering of the recorded events (not an API response):

> Bare were the boards at the Hall of Ash,  
> Hard was the hunger of Hroth's hearth.  
> Across the ford his grievance travelled,  
> Iron words in the mouths of men.  
>   
> Gold the wanderer gave at the waters,  
> Bought no crown, but quieted wrong.  
>   
> Twice the tusker met the spear-point;  
> Twice the spear-man paid with blood.  
> From the wood he brought the burden,  
> Food for hands that held no feast.  
>   
> Word he gave, and word he carried,  
> Word he kept when want returned.  
> Farther than his feet went singing  
> Went the tale from hearth to hearth.

### The oath-breaker — 9 turns

Swear at Ash, break the oath, suffer vengeance, then travel to the Fields
of Gold. Plunder, rest, challenge Finn, travel to Thunder Coast and
plunder again. A final retaliation reduces vitality to zero. The same
world that admitted peaceful trade and oath fulfilment admits this
violent trajectory. Tales of the broken oath and raiding reach all five
settlements, but there is no scripted punishment: damage, grievance
and vengeance rules produce the death.

> Oath he spoke at the ash-grey hall,  
> Oath he shattered ere spring was old.  
>   
> Not the winter, not the wildwood,  
> But the wound he dealt returned.  
> Thunder's shore received his footsteps;  
> There the sea-road took his name.

### The wanderer — 12 turns

Offer gold to the Stormmother, hunt the giant with divine favour, recover
briefly, kill the boar, then fight the draugr in the Barrow. The final hunt
kills both hero and creature. The hero's own slayer and pilgrim flags are
known, but no community has heard them: the wanderer never returns to a
settlement after performing those deeds.

> Storm-mother, stone-crowned, took the gold;  
> Favour went forth with the wanderer's spear.  
>   
> Fell the frost-born; fell the tusker.  
> Still the road lay deep in shadow.  
> At the barrow both lay silent,  
> Spear and shade had spent their strength.  
>   
> No skald yet knew the name of the fallen.

## Implementation and tests

The game uses static `world.pmr` and `brain.pmr` documents (36 world
rewrites, 78 world Horn clauses; 2 brain rewrites with shared legal-action
deduction). Repeated finite arithmetic facts are intentional; all state
evolution takes place in these rules. The Python launcher provides legal
menu selection, priority policy, replay and presentation only.

    python -m unittest discover -s tests -p test_nine_shores.py -v

The new tests cover syntax round-trips, connectivity, a direct gift-versus-
wait counterfactual, oath lifecycle, three recorded histories, death,
local observation equivalence, bounded storage over 64 seasonal turns,
random legal play under three arbitration seeds, and tale propagation.

The recorded trajectories were evaluated by an independent interpreter of
the actual PMR/Horn documents, including resource conflicts, fixed-point
guards and barrier delivery. The actual Petrell Python test suite was not
run in the implementation environment because a Git checkout was unavailable.
The Python regression tests are included for verification. The poems above
are original examples, not measured output from a live LLM. The presentation
adapter's system prompt now explicitly permits nonliteral poetic imagery
while prohibiting invented material events. The launcher supplies its
poetic style through a new generic optional style CLI override.

## Scope of this first version

Nine regions, five autonomous councils, five autonomous skald roles, four
predating beasts, two shrines, seventeen hero action types, finite seasons,
no prewritten plot. Kinship genealogy, independently travelling NPC bodies,
dynastic succession, creature migration, recurring creature birth, advanced
social relationships, multiple simultaneous grievances and full historical
chronicles remain outside this version. Some settlements can suffer long-
lasting depletion and lose all fighting strength; the game does not
guarantee economic equilibrium. Unlimited turn count does not mean every
possible future remains equally interesting. This is a systemic prototype,
not a balanced finished role-playing game.
