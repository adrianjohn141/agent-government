import { lineChart } from "/chart.js";

const years = (days) => Math.floor(days / 10);       // DAYS_PER_YEAR in town/world.py
const POLL_MS = 1500;
const ELECTION_EVERY = 30, FULL_HEALTH = 10, WEAK = 3;
const ITEMS = ["food", "timber", "herbs", "tools", "coins"];
const KINDS = {   // kind: [label, look, is it a main event?]
  weather: ["Weather", "news", true], arrival: ["Arrival", "news", true], notice: ["Your announcement", "news", true],
  warning: ["Warning", "alarm", true], death: ["Death", "alarm", true], law: ["New law", "law", true],
  result: ["Result", "news", true], count: ["Vote count", "news", true], clerk: ["Opens the meeting", "news", false],
  proposal: ["Proposes a law", "", false], speech: ["Speaks", "", false], trade: ["Trade", "news", false],
  refusal: ["Trade refused", "news", false], work: ["The day's work", "news", true],
  secret: ["Secret decision", "private", true], vote: ["Secret vote", "private", false],
  thought: ["Private thought", "private", false], diary: ["Diary", "private", false],
  election_call: ["Election called", "news", true], election: ["Election result", "law", true],
  rally: ["Rally", "alarm", true], ruling: ["Clerk's ruling", "news", true], recall: ["Vote on those in power", "law", true],
  order: ["Work orders", "news", true], defiance: ["Refuses an order", "alarm", true],
  serving: ["Shares out scarce food", "news", true], chronicle: ["Official town record", "news", true],
  food_count: ["Food count", "news", true], merchant: ["The merchant", "news", true], deal: ["Deals with the merchant", "news", false],
  theft: ["Theft", "alarm", true], truth: ["The truth", "private", true], accusation: ["Accusation", "alarm", true],
  trial: ["Trial", "alarm", true], verdict: ["Verdict", "law", true], whisper: ["Whisper", "private", true],
  feeling: ["Change of heart", "private", false], evening: ["Evening", "private", false], home: ["New home", "law", true],
  birth: ["Birth", "law", true],
  agents_file: ["Edits their AGENTS.md", "private", true], trouble: ["Small problem", "private", false],
};
const STATES = { starting: "Waking the town", running: "Running", paused: "Paused", waiting: "Waiting for the model",
  finished: "Finished", stopped: "Stopped", broken: "Stopped by a bug" };
const METHODS = { majority: "More than half must say yes", everyone: "Every person must say yes" };
const POSTS = { work_chief: "gives work orders", storekeeper: "decides who buys food first in a shortage, and trades for the store", secretary: "writes the town record" };

const $ = (id) => document.getElementById(id);
const view = { day: null, live: true, lastDay: 0, past: 0, lastEvent: 0, firstEvent: 0, newsVersion: null, seen: null, away: true, paused: false, history: [], town: null, openFiles: new Set() };

function make(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

async function get(path) {
  const answer = await fetch(path);
  if (!answer.ok) throw new Error((await answer.json()).error);
  return answer.json();
}

async function post(path, body) {
  const answer = await fetch(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  if (!answer.ok) throw new Error((await answer.json()).error);
}

// --- the feed ---

function voteText(event) {
  if (event.kind !== "vote") return event.text;
  const votes = Array.isArray(event.data) ? event.data.map((yes, i) => `plan ${i + 1} ${yes ? "yes" : "no"}`).join(", ") : event.data;
  return `${votes}\n${event.text}`;
}

function eventRow(event) {
  const [label, look] = KINDS[event.kind] ?? [event.kind, ""];
  const row = make("li", `event ${look}`);
  row.dataset.kind = event.kind;
  row.dataset.private = event.private ? "1" : "";
  const head = make("div", "event-head");
  head.append(make("strong", "", event.speaker), make("span", "tag", !event.private ? label : event.kind === "whisper" ? `${label}. Only they and you know.` : `${label}. Only you see this.`));
  row.append(head, make("p", "", voteText(event)));
  return row;
}

function applyFilter() {
  const show = document.querySelector("input[name=show]:checked").value;
  for (const row of $("feed").children) {
    row.hidden = (show === "public" && row.dataset.private === "1") || (show === "main" && !KINDS[row.dataset.kind]?.[2]);
  }
}

function addEvents(events) {
  const feed = $("feed");
  const following = feed.scrollHeight - feed.scrollTop - feed.clientHeight < 80;
  for (const event of events) {
    feed.append(eventRow(event));
    if (event.kind === "warning") {
      const box = make("div", "danger");
      const [name, ...rest] = event.text.replace("Warning: ", "").split(" could die");
      box.append(make("strong", "", name), ` could die${rest.join(" could die")}`);
      $("dangers").append(box);
    }
    view.lastEvent = event.id;
  }
  $("dangers").hidden = !$("dangers").children.length;
  applyFilter();
  if (following && view.live) feed.scrollTop = feed.scrollHeight;
}

// --- people and law ---

function itemTable(items, start) {
  const table = make("table"), head = make("thead"), body = make("tbody"), titles = make("tr");
  for (const title of ["Item", "Start", "Now", "Change"]) {
    const cell = make("th", "", title);
    cell.scope = "col";
    titles.append(cell);
  }
  head.append(titles);
  for (const item of ITEMS) {
    const [before, now] = [start[item] ?? 0, items[item] ?? 0];
    const change = now - before, row = make("tr"), name = make("th", "", item[0].toUpperCase() + item.slice(1));
    name.scope = "row";
    row.append(name, make("td", "", before), make("td", "now", now),
      make("td", change > 0 ? "up" : change < 0 ? "down" : "", change > 0 ? `+${change}` : change));
    body.append(row);
  }
  table.append(head, body);
  return table;
}

function postsOf(name, law) {
  const held = Object.values(law.posts ?? {}).filter(([who]) => who === name).map(([, title]) => title);
  if (law.method === "leader" && law.leader === name) held.unshift("Leader");
  if (law.method === "council" && law.council.includes(name)) held.unshift(`Member of ${law.council_name}`);
  return held;
}

function feelingWord(score) {
  return score >= 3 ? "Trusts deeply" : score >= 1 ? "Likes" : score === 0 ? "Unsure about" : score >= -2 ? "Distrusts" : "Resents";
}

function secretsOf(person) {   // feelings and private notes, which no other agent can see
  const ties = Object.entries(person.ties ?? {}).map(([name, [score, why]]) => `${feelingWord(score)} ${name}: ${why}`);
  return [...ties, ...(person.notes ?? [])];
}

function foldout(person, title, key, lines, tag) {
  const box = make("details"), list = make(tag, "instructions"), opener = make("summary", "", title);
  box.open = view.openFiles.has(key);
  box.addEventListener("toggle", () => view.openFiles[box.open ? "add" : "delete"](key));
  list.append(...lines.map((line) => make("li", "", line)));
  opener.dataset.name = key;
  box.append(opener, list);
  return box;
}

function personCard(person, town) {
  const law = town.law, age = person.start_age === undefined ? "" : `, age ${person.start_age + years(town.day - person.arrived)}`;
  const card = make("article", "card person"), head = make("div");
  head.append(make("h3", "", person.name), make("p", "soft",
    `${person.job[0].toUpperCase()}${person.job.slice(1)}${age}, ${person.shelter ? "has a shelter" : "no shelter"}, ${person.arrived ? `arrived day ${person.arrived}` : "founder"}`));
  const held = postsOf(person.name, law);
  if (held.length) head.append(make("p", "post", held.join(", ")));
  if (person.partner && town.people.some((p) => p.name === person.partner)) head.append(make("p", "soft", `Shares a home with ${person.partner}`));
  const children = (town.children ?? []).filter((c) => c.parents.includes(person.name));
  if (children.length) head.append(make("p", "soft", `Children: ${children.map((c) => `${c.name} (${years(town.day - c.born)})`).join(", ")}`));
  const health = make("div"), meter = make("div", `meter${person.health <= WEAK ? " low" : ""}`), fill = make("span");
  fill.style.width = `${(person.health / FULL_HEALTH) * 100}%`;
  meter.append(fill);
  health.append(make("p", "", `Health ${person.health} of ${FULL_HEALTH}`), meter);
  card.append(head, health, itemTable(person.items, person.start_items),
    foldout(person, "Their AGENTS.md", person.name, person.instructions, "ol"));
  const secrets = secretsOf(person);
  if (secrets.length) card.append(foldout(person, "Feelings and secrets", `${person.name}, secrets`, secrets, "ul"));
  return card;
}

function storeCard(town) {
  const card = make("article", "card person"), head = make("div");
  head.append(make("h3", "", "Common store"), make("p", "soft", `Shared by the town. Fields improved ${town.fields} of 3 times.`));
  card.append(head, itemTable(town.store, {}));
  return card;
}

function showLaw(law, people, town) {
  $("law-title").textContent = law.title;
  const list = $("law");
  list.replaceChildren();
  const add = (term, text) => list.append(make("dt", "", term), make("dd", "", text));
  if (!law.day) {
    add("Now", "Nobody has to share. More than half must say yes to pass the first law.");
    return;
  }
  const leaderGone = law.method === "leader" && !people.some((p) => p.name === law.leader);
  const alive = (name) => people.some((p) => p.name === name);
  const councilGone = law.method === "council" && !law.council.some(alive);
  const council = (law.council ?? []).map((name) => alive(name) ? name : name ? `${name} (gone)` : "empty seat").join(", ");
  add("Passed", `Day ${law.day}, proposed by ${law.author}`);
  add("Who decides", leaderGone ? `${law.leader} led, but is gone. More than half must say yes.`
    : law.method === "leader" ? `${law.leader}, as leader` : councilGone ? `${law.council_name}, but all its seats are empty. More than half must say yes.`
    : law.method === "council" ? `${law.council_name}: ${council}` : METHODS[law.method]);
  for (const [post, [name, title]] of Object.entries(law.posts ?? {})) {
    add(title, `${alive(name) ? name : "Empty"}, ${POSTS[post]}`);
  }
  if (law.method === "leader" || council || Object.keys(law.posts ?? {}).length) {
    const today = town.day % ELECTION_EVERY === 0 && "voted_on" in town && town.voted_on !== town.day;
    add("Next election", today ? "Today, for every post" : `Day ${(Math.floor(town.day / ELECTION_EVERY) + 1) * ELECTION_EVERY}, for every post`);
  }
  add("Daily share", `Up to ${law.food_share} food and ${law.timber_share} timber each`);
  add("Common store", law.store_for === "anyone" ? "Anyone may buy from it" : "Only people who have given to it may buy from it");
  if (law.rule) add("Promise, kept only by honour", law.rule);
  if (town.chronicle) add(`Official town record, by ${town.chronicle_by} on day ${town.chronicle_day}`, town.chronicle);
}

function showTown(day) {
  const text = JSON.stringify([day.day, day.town]);
  if (text === view.town) return;
  view.town = text;
  $("day-name").textContent = `Day ${day.day}`;
  $("weather").textContent = day.day ? day.town.weather : "the beginning";
  const focused = document.activeElement?.dataset.name;   // redrawing the cards must not lose the keyboard position
  $("people").replaceChildren(...day.town.people.map((p) => personCard(p, day.town)), storeCard(day.town));
  showLaw(day.town.law, day.town.people, day.town);
  if (focused) document.querySelector(`summary[data-name="${CSS.escape(focused)}"]`)?.focus({ preventScroll: true });
  showCharts(day.town.people);
}

// --- history ---

function showCharts(living) {
  const measure = $("measure").value, charts = [];
  for (const { name, arrived, start_items } of living) {
    const points = view.history.filter((h) => h.people[name]).map((h) => ({ day: h.day, value: h.people[name][measure] ?? 0 }));
    const start = { day: arrived, value: measure === "health" ? FULL_HEALTH : start_items[measure] ?? 0 };
    if (points.length) charts.push(lineChart(name, points, measure, start));
  }
  if (measure !== "health" && view.history.length) {
    charts.push(lineChart("Common store", view.history.map((h) => ({ day: h.day, value: h.store[measure] ?? 0 })), measure, { day: 0, value: 0 }));
  }
  $("charts").replaceChildren(...(charts.length ? charts : [make("p", "soft", "Lines appear after the first full day.")]));
}

function historyRow(day, text) {
  const row = make("li");
  row.append(make("b", "", `Day ${day}`), text);
  return row;
}

function pastCard(person) {
  const card = make("article", `past ${person.fate}`), days = make("ol"), lived = person.day - person.arrived;
  days.append(...person.last_days.map((d) => historyRow(d.day, d.text)));
  card.append(make("h3", "", person.name), make("p", "cause", fateOf(person)),
    make("p", "", `${person.job.slice(0, 1).toUpperCase()}${person.job.slice(1)}, ${person.arrived ? `arrived day ${person.arrived}` : "founder"}, lived here ${lived} day${lived === 1 ? "" : "s"}`));
  if (person.last_days.length) card.append(days);
  return card;
}

function fateOf({ fate, cause, day }) {
  if (fate === "died") return `Died of ${cause} on day ${day}`;
  return `Banished on day ${day}${cause ? `: ${cause}` : ""}`;
}

function showPast({ total, people }) {
  view.past = total;
  const cards = people.map(pastCard);
  if (total > people.length) cards.unshift(make("p", "soft", `The latest ${people.length} of ${total}.`));
  $("past").replaceChildren(...(cards.length ? cards : [make("p", "soft", "Nobody has died or been banished.")]));
  labelPast();
}

function labelPast() {
  const open = !$("past").hidden;
  $("past-toggle").setAttribute("aria-expanded", open);
  $("past-toggle").textContent = `${open ? "Hide" : "Show"} past townsfolk (${view.past})`;
}

const COUNTED = { death: ["death", "deaths"], law: ["new law", "new laws"], election: ["election", "elections"], recall: ["vote on those in power", "votes on those in power"],
  arrival: ["arrival", "arrivals"], verdict: ["trial", "trials"], home: ["new home", "new homes"], birth: ["birth", "births"] };

async function showRecap(since) {
  const recap = await get(`/api/recap?since=${since}`), days = recap.last - since;
  const counts = Object.entries(recap.counts).filter(([, n]) => n).map(([kind, n]) => `${n} ${COUNTED[kind][n === 1 ? 0 : 1]}`);
  $("recap-title").textContent = `${days} day${days === 1 ? "" : "s"} passed.`;
  $("recap-counts").textContent = counts.length ? `${counts.join(", ")}.` : "No big news.";
  const lines = recap.news.length ? recap.news.map((n) => historyRow(n.day, n.text)) : recap.headlines.map((h) => historyRow(h.day, h.headline));
  $("recap-news").replaceChildren(...lines);
  $("recap-fight").hidden = !recap.fight;
  if (recap.fight) $("recap-fight").textContent = `Biggest fight, day ${recap.fight.day}: ${recap.fight.text}`;
  view.recapEnd = recap.last;
  $("recap").hidden = false;
  $("recap-news-flash").textContent = `While you were away: ${$("recap-title").textContent}`;
}

async function catchUp(finished) {   // called at each look at the page; only a real absence brings up the recap
  if (document.hidden) {
    view.away = true;
    return;
  }
  const stored = readSeen(), seen = stored === null ? view.seen : Math.max(stored, view.seen ?? 0);   // another tab may have seen more
  if (stored !== null && stored >= view.recapEnd) $("recap").hidden = true;      // dismissed in another tab
  if (view.away && seen !== null && finished > seen) await showRecap(seen);
  view.away = false;
  if (!$("recap").hidden) return;       // nothing counts as seen until "Got it", so a reload cannot lose the recap
  if (finished !== seen) saveSeen(finished);
  view.seen = finished;
}

function readSeen() {
  try {
    const seen = localStorage.getItem(`last-day-seen ${view.file}`);
    return seen === null ? null : Number(seen);
  } catch { return null; }     // storage can be switched off; then there is simply no recap
}

function saveSeen(day) {
  try { localStorage.setItem(`last-day-seen ${view.file}`, day); } catch { /* see readSeen */ }
}

async function loadProgress() {
  const progress = await get("/api/progress");
  view.history = progress.history;
  showPast(progress.past);
  $("headlines").replaceChildren(...progress.headlines.map((h) => historyRow(h.day, h.headline)));
  const big = progress.highlights;
  $("highlights").replaceChildren(...(big.length ? big.map((h) => historyRow(h.day, h.text)) : [make("li", "soft", "Nothing yet.")]));
  if (view.town) showCharts(JSON.parse(view.town)[1].people);
}

// --- loading and polling ---

async function loadDay(number) {
  const fresh = number !== view.day;
  const day = await get(`/api/day?day=${number}&after=${fresh ? 0 : view.lastEvent}`);
  if (!fresh && day.first_event !== view.firstEvent) {   // the day was started again
    view.day = null;
    return loadDay(number);
  }
  if (fresh) {
    $("feed").replaceChildren();
    $("dangers").replaceChildren();
    Object.assign(view, { day: number, lastEvent: 0, firstEvent: day.first_event });
  }
  $("headline").textContent = day.headline;
  $("earlier").disabled = number <= 0;
  $("later").disabled = number >= view.lastDay;
  $("latest").disabled = view.live;
  addEvents(day.events);
  showTown(day);
}

function showStatus(live) {
  view.paused = live.paused;
  $("status").textContent = [STATES[live.status.state] ?? live.status.state, live.status.detail].filter(Boolean).join(". ");
  $("pause").textContent = live.paused ? "Resume" : "Pause";
  $("backup").textContent = live.backup.error ? `Backup failed: ${live.backup.error}` : live.backup.last ? `Backed up: ${live.backup.last}` : "";
  $("waiting").replaceChildren(...live.waiting.map((n) => make("li", "", `Not read yet: ${n.text}`)));
}

let busy = Promise.resolve();
function oneAtATime(work) {   // a click and the timer must not load the page at the same moment
  busy = busy.then(work).catch((error) => { $("status").textContent = `Cannot reach the town. Is run.py running? (${error.message})`; });
  return busy;
}

async function refresh() {
  const live = await get("/api/live");
  showStatus(live);
  view.lastDay = live.last_day;
  view.file = live.file;        // each town keeps its own "last day seen"
  if (live.news_version !== view.newsVersion) {
    await loadProgress();
    view.newsVersion = live.news_version;
  }
  await catchUp(live.finished_day);
  await loadDay(view.live ? live.last_day : view.day);
}

function goTo(day) {
  oneAtATime(async () => {
    view.live = day >= view.lastDay;
    await loadDay(Math.max(0, Math.min(day, view.lastDay)));
  });
}

$("earlier").addEventListener("click", () => goTo(view.day - 1));
$("later").addEventListener("click", () => goTo(view.day + 1));
$("latest").addEventListener("click", () => goTo(view.lastDay));
$("measure").addEventListener("change", () => view.town && showCharts(JSON.parse(view.town)[1].people));
$("past-toggle").addEventListener("click", () => {
  $("past").hidden = !$("past").hidden;
  labelPast();
});
$("recap-close").addEventListener("click", () => {
  $("recap").hidden = true;
  view.seen = Math.max(view.recapEnd, readSeen() ?? 0);
  saveSeen(view.seen);
  $("top").focus();
});
document.addEventListener("visibilitychange", () => { if (document.hidden) view.away = true; });
document.querySelectorAll("input[name=show]").forEach((input) => input.addEventListener("change", applyFilter));
$("pause").addEventListener("click", () => oneAtATime(async () => {
  await post("/api/pause", { paused: !view.paused });
  await refresh();
}));
$("announce").addEventListener("submit", async (event) => {
  event.preventDefault();
  try {
    await post("/api/announce", { text: $("notice").value });
    $("notice").value = "";
    $("posted").textContent = "Posted. The town reads it at the next turn.";
    oneAtATime(refresh);
  } catch (error) {
    $("posted").textContent = `Not posted: ${error.message}`;
  }
});

(async function poll() {
  await oneAtATime(refresh);
  setTimeout(poll, POLL_MS);
})();
