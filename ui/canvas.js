// The canvas: cards that light up as the request travels, driven only by events from the agent.
//
// Events arrive in bursts (a tool call takes a few hundred milliseconds), too fast to read. Every
// event that changes the page, including answer text, goes through one ordered queue and is
// played with a minimum time on screen. The order is never changed and nothing is invented: the
// canvas runs slightly behind the agent, never ahead of it.
(function () {
  const DWELL = { active: 520, done: 140, error: 900, edge: 320 };
  const root = document.querySelector("#canvas");
  const cards = new Map();
  const edges = new Map();
  let svg = null;
  let queue = [];
  let playing = false;
  let idle = [];

  function element(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text;
    return node;
  }

  function buildCard(card) {
    const node = element("article", `card ${card.built ? "" : "is-off"} ${card.half ? "is-half" : ""}`.trim());
    node.dataset.card = card.id;
    node.style.gridColumn = `${card.col} / span ${card.half ? 1 : 2}`;
    if (card.row) node.style.gridRow = String(card.row);
    node.append(element("h3", "card-name", card.name));
    node.append(element("p", "card-role", card.role));
    node.append(element("span", "card-tech", card.tech));
    if (card.code) node.append(element("code", "card-code", card.code));
    const live = element("p", "card-live");
    live.setAttribute("aria-live", "polite");
    node.append(live);
    cards.set(card.id, { node, live });
    return node;
  }

  function build() {
    if (!root) return;
    svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    svg.classList.add("canvas-edges");
    svg.setAttribute("aria-hidden", "true");
    root.append(svg);
    for (const band of window.CANVAS_BANDS) {
      const section = element("section", "band");
      section.dataset.band = band.id;
      section.append(element("h2", "band-label", band.label));
      const grid = element("div", "band-grid");
      for (const card of window.CANVAS_CARDS.filter((item) => item.band === band.id)) grid.append(buildCard(card));
      section.append(grid);
      root.append(section);
    }
    for (const [from, to] of window.CANVAS_EDGES) {
      const path = document.createElementNS("http://www.w3.org/2000/svg", "path");
      path.classList.add("edge");
      path.addEventListener("animationend", () => path.classList.remove("is-travelling"));
      svg.append(path);
      edges.set(`${from}>${to}`, { path, from, to });
    }
    layoutEdges();
    new ResizeObserver(layoutEdges).observe(root);
    window.addEventListener("resize", layoutEdges);
  }

  // Draw each edge between the facing sides of its two cards.
  function layoutEdges() {
    if (!svg) return;
    const box = root.getBoundingClientRect();
    svg.setAttribute("width", String(root.scrollWidth));
    svg.setAttribute("height", String(root.scrollHeight));
    for (const edge of edges.values()) {
      const a = cards.get(edge.from)?.node.getBoundingClientRect();
      const b = cards.get(edge.to)?.node.getBoundingClientRect();
      if (!a || !b) continue;
      const ox = -box.left + root.scrollLeft;
      const oy = -box.top + root.scrollTop;
      let d;
      if (b.top - a.bottom > 12) {
        const x1 = a.left + a.width / 2 + ox, y1 = a.bottom + oy;
        const x2 = b.left + b.width / 2 + ox, y2 = b.top + oy;
        const mid = (y1 + y2) / 2;
        d = `M ${x1} ${y1} C ${x1} ${mid}, ${x2} ${mid}, ${x2} ${y2}`;
      } else {
        const leftToRight = b.left >= a.right;
        const x1 = (leftToRight ? a.right : a.left) + ox, y1 = a.top + a.height / 2 + oy;
        const x2 = (leftToRight ? b.left : b.right) + ox, y2 = b.top + b.height / 2 + oy;
        const mid = (x1 + x2) / 2;
        d = `M ${x1} ${y1} C ${mid} ${y1}, ${mid} ${y2}, ${x2} ${y2}`;
      }
      edge.path.setAttribute("d", d);
    }
  }

  function setCard(id, state, text) {
    const card = cards.get(id);
    if (!card) return;
    card.node.classList.remove("is-active", "is-visited", "is-error");
    if (state) card.node.classList.add(`is-${state}`);
    card.live.textContent = text || "";
  }

  // Apply one event from the agent to the canvas.
  function apply(event) {
    if (event.type === "edge") {
      const edge = edges.get(`${event.from}>${event.to}`);
      if (!edge) return;
      edge.path.classList.remove("is-lit", "is-travelling");
      void edge.path.getBoundingClientRect(); // restart the animation
      edge.path.classList.add("is-lit", "is-travelling");
      return;
    }
    if (event.type !== "node") return;
    if (event.state === "active") {
      // A card that was active when a later one takes over has done its part.
      for (const [id, card] of cards) {
        if (id !== event.node && card.node.classList.contains("is-active")) {
          card.node.classList.replace("is-active", "is-visited");
        }
      }
      setCard(event.node, "active", event.text);
    } else if (event.state === "done") {
      setCard(event.node, "visited", event.text);
    } else if (event.state === "error") {
      setCard(event.node, "error", event.text);
    }
  }

  function dwell(event) {
    if (event.type === "edge") return DWELL.edge;
    return DWELL[event.state] ?? 0;
  }

  async function play() {
    if (playing) return;
    playing = true;
    while (queue.length) {
      const { run, wait } = queue.shift();
      try {
        run();
      } catch (error) {
        console.error(error);
      }
      if (wait) await new Promise((resolve) => setTimeout(resolve, wait));
    }
    playing = false;
    for (const resolve of idle.splice(0)) resolve();
  }

  // Queue something that changes the page. `wait` is how long it stays before the next item.
  function enqueue(run, wait = 0) {
    queue.push({ run, wait });
    void play();
  }

  function enqueueEvent(event) {
    enqueue(() => apply(event), dwell(event));
  }

  // Resolves once everything queued so far has been played.
  function drain() {
    if (!playing && !queue.length) return Promise.resolve();
    return new Promise((resolve) => idle.push(resolve));
  }

  // Back to rest, before a new request goes out.
  function reset() {
    queue = [];
    for (const id of cards.keys()) setCard(id, null, "");
    for (const edge of edges.values()) edge.path.classList.remove("is-lit", "is-travelling");
  }

  // The run failed: whatever was still working did not finish.
  function failActive(text = "Run failed") {
    let marked = false;
    for (const [id, card] of cards) {
      if (card.node.classList.contains("is-active")) {
        setCard(id, "error", text);
        marked = true;
      }
    }
    return marked;
  }

  // The page reloaded a conversation from the session store.
  function restored(count) {
    setCard("sessions", "visited", `${count} message${count === 1 ? "" : "s"} restored`);
  }

  build();
  window.Canvas = { apply, enqueue, enqueueEvent, drain, reset, failActive, restored, layoutEdges };
})();
