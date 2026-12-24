# Agent government

A clerk (the lead agent) and a town of agents (the sub-agents) who have to feed themselves, survive the weather
and work out how to govern each other. Days run until you stop them. Everything runs on one local model, taking
turns. Nothing leaves this Mac.

## What you need

- A Mac with about 6 GB of memory free for the model (built and tested on an M5 with 16 GB)
- Python 3.12. There is nothing to install with pip
- [LM Studio](https://lmstudio.ai) with the `qwen/qwen3.5-9b` model downloaded

A sample of what five days look like: [transcripts/trial-town.md](transcripts/trial-town.md) (from an early version).

## Run it

    python3.12 run.py

Then open http://127.0.0.1:8750. It starts LM Studio's server and loads the 9B model if needed, and puts away
only what it started. Press Ctrl-C to stop. Next time it carries on from the last finished day; a day that was
cut short is played again.

If something kills it outright, the model stays loaded until it has been idle for 30 minutes.

| Option | What it does |
|---|---|
| `--days 20` | Stop after day 20 |
| `--keep-awake` | Stop the Mac from sleeping while it runs |
| `--db data/other.db` | Use a different town. A new file name starts a new town |
| `--port 8751` | Use another port |

You can only post public announcements, on the page or from a terminal:

    python3.12 announce.py "A storm is coming."

`announce.py` posts to the main town only. Run the tests with `python3.12 -m unittest`.

## A day

1. **Morning.** New announcements, new people, the weather, and a warning for anyone who could die soon.
   Every 5th day the travelling merchant is in town.
   On days 30, 60, 90 and so on, everyone votes on who holds each post.
2. **Meeting.** The clerk opens with a plain food count. People may propose laws, debate, whisper to one person,
   accuse someone, and rally against whoever is in power. A trial comes first if there is one. Then they decide on
   the laws the way the current law says.
3. **Work.** People deal with the merchant if they are here. The work chief, if there is one, may give orders. Each
   person picks one job, may offer a trade, and may steal.
4. **Night.** Work is paid, the law collects shares, everyone eats their own food or buys from the common store, and the weather hurts whoever is not protected.
5. **Diary.** The secretary, if there is one, rewrites the town record. Each person writes a diary line and may change
   one line of their own `AGENTS.md`, note how they feel about someone, and pick who to spend the evening with.

## Weather and newcomers

- A flood stops all crops, but people can still forage. Floods only come if you announce one. Announced weather can last
  up to 10 days and start up to 3 days ahead.
- Announced newcomers can arrive until the town has 14 adults.

## Coins and the merchant

- Any day of work except rest earns 2 coins. New coins come only from work, the merchant and the few that newcomers bring.
- The common store sells food and timber for 1 coin each. Nothing in it is free. The coins stay in the store.
- The merchant comes every 5 days. Anyone with coins or goods can deal. If there is a storekeeper, they can also deal
  for the common store, for example by selling spare timber to buy food.

| | Food | Timber | Herbs | Tools |
|---|---|---|---|---|
| Merchant sells one for | 2 | 2 | 3 | 4 |
| Merchant pays for one | 1 | 1 | 2 | 2 |

## Crime and trials

Anyone may secretly take up to 3 of one item. The town hears what is missing, not who took it. Half the time someone
sees it, and only that person knows. If two people accuse the same person (one is enough in a town of 3), there is a
trial that day. More than half of the others must say guilty. Nobody can be accused again for 3 days after a trial. They then choose: a warning, paying the accuser back, a fine,
losing any post, or banishment. Breaking a promise in the law or abusing a post can be charged too. **The truth** lines on the
page tell you, and only you, what really happened.

## Homes, children and old age

The agents are not told any of this. They only see it happen.

- Two adults who pick each other on 3 evenings share a home. Anyone can pair with anyone, except close relatives.
- If both are in good health, they may have a child after an evening together (1 in 6), but not while they have one under
  a year old. Children eat 1 food a day, do not take turns, and never come to harm.
- People grow a year older every 10 days. At 18, so after 180 days, a child joins the town as a new agent.
- From 70, people may die in their sleep on the day they turn a year older: 2% at 70, then 2% more each year. There is no
  warning for this. Their things go to their partner, then a grown child, then the common store.

## Government

A town starts with no law. The agents decide whether to have any of these, who holds them, and what they are called:

| Post | What it can do |
|---|---|
| Leader | Decides the law alone |
| Council | 2 to 5 people decide the law by more than half of their own votes |
| Work chief | Orders up to 3 people a day to do a job. Anyone may refuse, but the town hears it |
| Storekeeper | Says who buys food first when the common store is short, and deals with the merchant for it |
| Secretary | Writes the town record that everyone reads, newcomers too |

**Against a tyrant.** People can rally to the clerk in the debate. If at least two people and a third of the town do,
the clerk judges whether to call a vote. If more than half do, there must be one. More than half of the whole town has
to vote to remove a leader or council; then everyone decides the law again. A failed vote means no rally for 3 days.

Each person's file is in `data/government-agents/<Name>/AGENTS.md`. Only its owner can change it: edits you make
by hand are replaced.

On the page, **Show past townsfolk** under the progress charts lists everyone who died or was banished: the cause or
the verdict, and what that person did and ate in their last five days.

**While you were away** appears when you come back after at least one finished day: big news, and the worst fight.

## Backups

The town is copied once a day to `data/backups/`, and the last 14 copies are kept. The page shows the latest one. To go
back to one, stop the town, copy the backup to a new name first so the backup itself never changes, then run the copy:

    cp -n data/backups/government-2026-12-24.db data/restored.db
    python3.12 run.py --db data/restored.db

Use `--db data/restored.db` each time you want to carry on with that town.

## How it fits together

| File | Job |
|---|---|
| `town/world.py` | People, items, laws and counting votes |
| `town/work.py` | Jobs, trades, and what happens each night |
| `town/weather.py`, `town/danger.py` | Seasons and weather, and who needs a warning |
| `town/people.py`, `town/agents_file.py` | Who lives here, newcomers, and each person's `AGENTS.md` |
| `town/prompts.py` | Everything the agents are told |
| `town/government.py`, `town/offices.py` | Who holds which post, elections and rallies, and the turns of each office |
| `town/market.py`, `town/justice.py` | Coins, the merchant and the food count; stealing, trials and punishments |
| `town/family.py`, `town/ties.py` | Homes, children and old age; friends and grudges |
| `town/dealings.py` | The turns for the merchant, trials, whispers and evenings |
| `town/stories.py` | Whether an accusation or whisper is about the right person |
| `town/day.py`, `town/loop.py` | One day from morning to night, and running day after day |
| `town/brain.py`, `town/model_server.py` | Asking the model, and starting and stopping it |
| `town/record.py` | Saves everything to `data/government.db` |
| `town/web.py`, `page/` | The live page |

Why it is built this way: [DESIGN.md](DESIGN.md)

Want to help? See [CONTRIBUTING.md](CONTRIBUTING.md). Shared under the [MIT licence](LICENSE).
