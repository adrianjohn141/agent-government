// One small line chart per person: a dashed line for where they started, a solid line for each day since.
const WIDTH = 340, HEIGHT = 150, LEFT = 30, RIGHT = 14, TOP = 12, BOTTOM = 24;

function svg(tag, attributes, text) {
  const node = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [name, value] of Object.entries(attributes)) node.setAttribute(name, value);
  if (text !== undefined) node.textContent = text;
  return node;
}

function niceTop(highest) {
  return [5, 10, 20, 30, 40, 60, 80, 100, 150, 200].find((step) => step >= highest) ?? Math.ceil(highest / 100) * 100;
}

export function lineChart(name, points, label, start) {
  const [first, last] = [points[0], points.at(-1)];
  const top = niceTop(Math.max(start.value, ...points.map((p) => p.value)));
  const span = Math.max(1, last.day - first.day);
  const x = (day) => LEFT + ((day - first.day) / span) * (WIDTH - LEFT - RIGHT);
  const y = (value) => HEIGHT - BOTTOM - (value / top) * (HEIGHT - TOP - BOTTOM);

  const box = document.createElement("div");
  box.className = "chart";
  const head = document.createElement("div");
  head.className = "chart-name";
  const title = document.createElement("strong");
  title.textContent = name;
  const reading = document.createElement("span");
  const showLast = () => { reading.textContent = `Start ${start.value}, now ${last.value}`; };
  showLast();
  head.append(title, reading);

  const picture = svg("svg", { viewBox: `0 0 ${WIDTH} ${HEIGHT}`, role: "img",
    "aria-label": `${name}, ${label}: started with ${start.value} on day ${start.day}, now ${last.value} on day ${last.day}` });
  for (const value of [0, top]) {
    picture.append(svg("line", { class: "grid", x1: LEFT, x2: WIDTH - RIGHT, y1: y(value), y2: y(value) }));
    picture.append(svg("text", { x: LEFT - 8, y: y(value) + 4, "text-anchor": "end" }, value));
  }
  const path = points.map((p, i) => `${i ? "L" : "M"}${x(p.day).toFixed(1)} ${y(p.value).toFixed(1)}`).join("");
  picture.append(
    svg("path", { class: "wash", d: `${path}L${x(last.day)} ${y(0)}L${x(first.day)} ${y(0)}Z` }),
    svg("line", { class: "start", x1: LEFT, x2: WIDTH - RIGHT, y1: y(start.value), y2: y(start.value) }),
    svg("path", { class: "line", d: path }),
    svg("text", { x: LEFT, y: HEIGHT - 6 }, `Day ${first.day}`));
  if (last.day > first.day) {
    picture.append(svg("text", { x: WIDTH - RIGHT, y: HEIGHT - 6, "text-anchor": "end" }, `Day ${last.day}`));
  }
  const cross = svg("line", { class: "cross", y1: TOP, y2: HEIGHT - BOTTOM, visibility: "hidden" });
  const dot = svg("circle", { class: "dot", r: 5, cx: x(last.day), cy: y(last.value) });
  picture.append(cross, dot);

  picture.addEventListener("pointermove", (event) => {
    const area = picture.getBoundingClientRect();
    const day = first.day + (((event.clientX - area.left) / area.width) * WIDTH - LEFT) / (WIDTH - LEFT - RIGHT) * span;
    const near = points.reduce((best, p) => (Math.abs(p.day - day) < Math.abs(best.day - day) ? p : best));
    cross.setAttribute("x1", x(near.day));
    cross.setAttribute("x2", x(near.day));
    cross.setAttribute("visibility", "visible");
    dot.setAttribute("cx", x(near.day));
    dot.setAttribute("cy", y(near.value));
    reading.textContent = `Day ${near.day}: ${near.value}`;
  });
  picture.addEventListener("pointerleave", () => {
    cross.setAttribute("visibility", "hidden");
    dot.setAttribute("cx", x(last.day));
    dot.setAttribute("cy", y(last.value));
    showLast();
  });
  box.append(head, picture);
  return box;
}
