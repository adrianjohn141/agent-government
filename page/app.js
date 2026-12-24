import { lineChart } from "/chart.js";

const POLL_MS = 1500;
const FULL_HEALTH = 10, WEAK = 3;
const ITEMS = ["food", "timber", "herbs", "tools", "coins"];
const KINDS = {   // kind: [label, look, is it a main event?]
  weather: ["Weather", "news", true], arrival: ["Arrival", "news", true], notice: ["Your announcement", "news", true],
  warning: ["Warning", "alarm", true], death: ["Death", "alarm", true], law: ["New law", "law", true],
  result: ["Result", "news", true], count: ["Vote count", "news", true], clerk: ["Opens the meeting", "news", false],
  proposal: ["Proposes a law", "", false], speech: ["Speaks", "", false], trade: ["Trade", "news", false],
  refusal: ["Trade refused", "news", false], work: ["The day's work", "news", true],
  secret: ["Secret decision", "private", true], vote: ["Secret vote", "private", false],
  thought: ["Private thought", "private", false], diary: ["Diary", "private", false],
  agents_file: ["Edits their AGENTS.md", "private", true], trouble: ["Small problem", "private", false],
};
const STATES = { starting: "Waking the town", running: "Running", paused: "Paused", waiting: "Waiting for the model",
  finished: "Finished", stopped: "Stopped", broken: "Stopped by a bug" };
const METHODS = { majority: "More than half must say yes", everyone: "Every person must say yes" };

const $ = (id) => document.getElementById(id);
const view = { day: null, live: true, lastDay: 0, lastEvent: 0, firstEvent: 0, newsVersion: null, paused: false, history: [], town: null, openFiles: new Set() };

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
  head.append(make("strong", "", event.speaker), make("span", "tag", event.private ? `${label}. Only you see this.` : label));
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

function personCard(person) {
  const card = make("article", "card person"), head = make("div");
  head.append(make("h3", "", person.name), make("p", "soft",
    `${person.job[0].toUpperCase()}${person.job.slice(1)}, ${person.shelter ? "has a shelter" : "no shelter"}, ${person.arrived ? `arrived day ${person.arrived}` : "founder"}`));
  const health = make("div"), meter = make("div", `meter${person.health <= WEAK ? " low" : ""}`), fill = make("span");
  fill.style.width = `${(person.health / FULL_HEALTH) * 100}%`;
  meter.append(fill);
  health.append(make("p", "", `Health ${person.health} of ${FULL_HEALTH}`), meter);
  const file = make("details"), lines = make("ol", "instructions");
  file.open = view.openFiles.has(person.name);
  file.addEventListener("toggle", () => view.openFiles[file.open ? "add" : "delete"](person.name));
  lines.append(...person.instructions.map((line) => make("li", "", line)));
  const opener = make("summary", "", "Their AGENTS.md");
  opener.dataset.name = person.name;
  file.append(opener, lines);
  card.append(head, health, itemTable(person.items, person.start_items), file);
  return card;
}

function storeCard(town) {
  const card = make("article", "card person"), head = make("div");
  head.append(make("h3", "", "Common store"), make("p", "soft", `Shared by the town. Fields improved ${town.fields} of 3 times.`));
  card.append(head, itemTable(town.store, {}));
  return card;
}

function showLaw(law, people) {
  $("law-title").textContent = law.title;
  const list = $("law");
  list.replaceChildren();
  const add = (term, text) => list.append(make("dt", "", term), make("dd", "", text));
  if (!law.day) {
    add("Now", "Nobody has to share. More than half must say yes to pass the first law.");
    return;
  }
  const leaderGone = law.method === "leader" && !people.some((p) => p.name === law.leader);
  add("Passed", `Day ${law.day}, proposed by ${law.author}`);
  add("Who decides", leaderGone ? `${law.leader} led, but is dead. More than half must say yes.`
    : law.method === "leader" ? `${law.leader}, as leader` : METHODS[law.method]);
  add("Daily share", `Up to ${law.food_share} food and ${law.timber_share} timber each`);
  add("Common store", law.store_for === "anyone" ? "Open to anyone in need" : "Only for people who have given to it");
  if (law.rule) add("Promise, kept only by honour", law.rule);
}

function showTown(day) {
  const text = JSON.stringify([day.day, day.town]);
  if (text === view.town) return;
  view.town = text;
  $("day-name").textContent = `Day ${day.day}`;
  $("weather").textContent = day.day ? day.town.weather : "the beginning";
  const focused = document.activeElement?.dataset.name;   // redrawing the cards must not lose the keyboard position
  $("people").replaceChildren(...day.town.people.map(personCard), storeCard(day.town));
  showLaw(day.town.law, day.town.people);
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

async function loadProgress() {
  const progress = await get("/api/progress");
  view.history = progress.history;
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
  if (live.news_version !== view.newsVersion) {
    await loadProgress();
    view.newsVersion = live.news_version;
  }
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
