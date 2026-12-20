"use strict";
/* Readcast focus topics: the Focus field with its Suggest button, the topic chips and the angles.
   Loaded before sources.js and app.js. It uses the app's shared state (ep) and helpers (api, h, busy, fail, toast, poll) when it runs.
   Everything it shows from the sources is set as text, never as HTML. */

const NEXT_CHOICE = { "": "more", more: "out", out: "" };
const CHOICE_WORD = { "": "neutral", more: "more", out: "leave out" };
const CHOICE_MARK = { "": "", more: "+", out: "\u2212" };
const FOCUS_MAX = 500;
let topicSaves = Promise.resolve();   // chip saves go out one at a time; flush() waits for them before anything that reads the server's choices

/* Press Suggest: one background job, then the chips appear. */
async function suggestTopics(form) {
  try {
    if (!await flush()) return;
    ep = await api("/api/episodes/" + ep.id + "/topics", "POST", { model: form.model });
    clock = null;
    drawEpisode();
    scrollTo(0, 0);   // the working banner with Stop, and a failure banner later, are at the top
    poll();
  } catch (err) { fail(err); }
}

function topicsField(e, form) {
  const locked = busy(e);
  const hasText = e.sources.some((s) => s.included && s.word_count > 0);
  const found = e.topics && e.topics.items.length ? e.topics : null;
  const saved = new Map((found ? found.items : []).map((item) => [item.id, item.choice]));
  const area = h("textarea", { id: "focus", maxLength: FOCUS_MAX, value: form.focus, disabled: locked, placeholder: "Who it is for, what to answer, what to skip",
    oninput: (event) => { form.focus = event.target.value; },
    onchange: () => api("/api/episodes/" + e.id + "/sources", "PUT", { focus: form.focus }).catch(fail) });
  const hint = h("p", { class: "topic-hint small soft", "aria-live": "polite" }, "Select a topic once for More, twice to Leave out, a third time to clear it.");

  const paint = (chip, item) => {
    chip.className = "topic " + (item.choice || "neutral");
    chip.setAttribute("aria-label", item.label + ", " + CHOICE_WORD[item.choice]);
    chip.firstChild.textContent = CHOICE_MARK[item.choice];
  };
  const explain = (item) => {
    const from = (item.source_titles || []).join(", ");
    hint.textContent = (item.about || item.label) + (from ? " From: " + from + "." : "");
  };
  const save = async (chip, item) => {
    const wanted = item.choice;
    if (wanted === saved.get(item.id)) return;
    try {
      await api("/api/episodes/" + e.id + "/topics", "PUT", { id: item.id, choice: wanted });
      saved.set(item.id, wanted);
    } catch (err) {
      if (item.choice === wanted) { item.choice = saved.get(item.id); paint(chip, item); }   // no newer tap: back to the last saved choice
      fail(err);
    }
  };
  const choose = (chip, item) => {
    item.choice = NEXT_CHOICE[item.choice];
    paint(chip, item);
    explain(item);
    topicSaves = topicSaves.then(() => save(chip, item));   // each turn sends the choice as it is then, so a later tap is never lost
  };
  const chips = found ? found.items.map((item) => {
    const chip = h("button", { type: "button", disabled: locked, onclick: () => choose(chip, item), onfocus: () => explain(item), onmouseenter: () => explain(item) },
      h("span", { class: "mark", "aria-hidden": "true" }), h("span", { class: "label" }, item.label));
    paint(chip, item);
    return chip;
  }) : [];

  const useAngle = (angle) => {
    const have = form.focus.replace(/\s+$/, "");
    const next = have.trim() ? have + "\n" + angle : angle;
    if (next.length > FOCUS_MAX) { toast("Focus is full. Shorten it first."); return; }
    form.focus = next;
    area.value = next;
    api("/api/episodes/" + e.id + "/sources", "PUT", { focus: next }).catch(fail);
  };
  const angles = found && found.angles.length ? h("div", { class: "angles" }, h("p", { class: "small soft" }, "Angles to try"),
    h("ul", {}, found.angles.map((angle) => h("li", {}, h("button", { type: "button", class: "angle", disabled: locked, onclick: () => useAngle(angle) }, angle))))) : null;

  return h("div", { class: "focus-field" },
    h("div", { class: "focus-head" },
      h("label", { class: "lab", htmlFor: "focus" }, "Focus ", h("span", { class: "soft", style: "font-weight:400" }, "(optional)")),
      h("button", { class: "quiet", type: "button", disabled: locked || !hasText, title: hasText ? null : "Tick a source with text first.", onclick: () => suggestTopics(form) },
        found ? "Suggest again" : "Suggest topics")),
    area,
    found ? h("div", { class: "topics" }, h("div", { class: "chips", role: "group", "aria-label": "Topics" }, chips), hint) : null,
    angles);
}
