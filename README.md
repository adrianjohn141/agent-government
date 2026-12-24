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
   On days 30, 60, 90 and so on, everyone votes on who holds each post.
2. **Meeting.** The clerk opens. People may propose laws, debate, and rally against whoever is in power. Then they
   decide the way the current law says.
3. **Work.** The work chief, if there is one, may give orders. Each person picks one job and may offer a trade.
4. **Night.** The law collects shares, everyone eats, and the weather hurts whoever is not protected.
5. **Diary.** The secretary, if there is one, rewrites the town record. Each person writes a diary line and may change
   one line of their own `AGENTS.md`.

## Government

A town starts with no law. The agents decide whether to have any of these, who holds them, and what they are called:

| Post | What it can do |
|---|---|
| Leader | Decides the law alone |
| Council | 2 to 5 people decide the law by more than half of their own votes |
| Work chief | Orders up to 3 people a day to do a job. Anyone may refuse, but the town hears it |
| Storekeeper | Says who eats first when the common store is short |
| Secretary | Writes the town record that everyone reads, newcomers too |

**Against a tyrant.** People can rally to the clerk in the debate. If at least two people and a third of the town do,
the clerk judges whether to call a vote. If more than half do, there must be one. More than half of the whole town has
to vote to remove a leader or council; then everyone decides the law again. A failed vote means no rally for 3 days.

Each person's file is in `data/government-agents/<Name>/AGENTS.md`. Only its owner can change it: edits you make
by hand are replaced.

On the page, **Show who died** under the progress charts lists each death: the cause, and what that person did and ate
in their last five days.

## How it fits together

| File | Job |
|---|---|
| `town/world.py` | People, items, laws and counting votes |
| `town/work.py` | Jobs, trades, and what happens each night |
| `town/weather.py`, `town/danger.py` | Seasons and weather, and who needs a warning |
| `town/people.py`, `town/agents_file.py` | Who lives here, newcomers, and each person's `AGENTS.md` |
| `town/prompts.py` | Everything the agents are told |
| `town/government.py`, `town/offices.py` | Who holds which post, elections and rallies, and the turns of each office |
| `town/day.py`, `town/loop.py` | One day from morning to night, and running day after day |
| `town/brain.py`, `town/model_server.py` | Asking the model, and starting and stopping it |
| `town/record.py` | Saves everything to `data/government.db` |
| `town/web.py`, `page/` | The live page |

Why it is built this way: [DESIGN.md](DESIGN.md)
