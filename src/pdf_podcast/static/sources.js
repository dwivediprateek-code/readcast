"use strict";
/* Readcast sources screen: the plan form (sources, format, length, focus, voices) and reading a source word for word, and the voice samples.
   Loaded before app.js; it uses the app's shared state (ep, form) and helpers when it runs. */

/* ---------- sources ---------- */

const KINDS = { pdf: "PDF", page: "Web page", transcript: "Video captions", text: "Text" };

function drawSources(root) {
  const locked = busy(ep);
  const unavailable = ep.cards.length > 0 && !ep.debate_ready;
  const several = ep.sources.filter((s) => s.included).length > 1;
  const formats = [
    ["brief", "Brief", "One voice, only the essentials.", [["h", 3]]],
    ["deep", "Deep dive", several ? "Two hosts connect your sources." : "One host goes through it properly. Add a second source for two hosts.", several ? [["h", 5], ["g", 3], ["h", 4], ["g", 5], ["h", 3]] : [["h", 6], ["h", 4], ["h", 7]]],
    ["discussion", "Discussion", "Two people talk it through together. No sides, no arguing.", [["h", 4], ["g", 4], ["h", 1], ["g", 5], ["h", 4], ["g", 1]]],
    ["debate", "Debate", unavailable ? "These sources do not disagree on anything." : "Two hosts argue a disagreement in your sources.", [["h", 3], ["g", 3], ["h", 2], ["g", 2], ["h", 3], ["g", 3]]],
  ];
  const length = h("output", {}, form.minutes + " min");
  const voices = h("div", {});
  const putVoices = () => voices.replaceChildren(voiceFields(planDuo(), putVoices), h("details", { class: "more", style: "margin-top:16px" }, h("summary", {}, "Pace and music"), h("div", { class: "in" }, soundFields())));
  putVoices();
  const submit = h("button", { class: "btn main wide", type: "button", disabled: locked, onclick: write });
  const nameSubmit = () => { submit.textContent = (ep.script ? "Write a new script" : "Write the script") + (form.straight ? " and record it" : ""); };
  nameSubmit();

  root.append(h("div", { class: "plan" },
    h("div", {},
      h("h1", { class: "title-edit" }, ep.title),
      h("section", { class: "block" }, h("h2", {}, "Sources"),
        ep.sources.map((s) => h("label", { class: "src" + (s.included ? "" : " out") },
          h("input", { type: "checkbox", checked: s.included, disabled: locked, "aria-label": "Use " + s.title, onchange: (event) => includeSource(s, event.target) }),
          h("span", {}, h("strong", {}, s.title), h("small", {}, (KINDS[s.kind] || "Source") + ", " + count(s.word_count, "word") + (s.source && s.source !== s.title ? ", " + s.source : "")),
            s.warnings.map((w) => h("small", { class: "warn" }, w))),
          locked ? null : h("button", { class: "quiet", type: "button", title: "Use these exact words, without writing a new script", onclick: () => useScript(s) }, s.is_script ? "Use as the script" : "Read word for word"))),
        locked ? null : composer(ep)),
      ep.cards.length ? h("section", { class: "block" }, h("h2", {}, "Notes"),
        h("p", { class: "soft", style: "margin-bottom:22px" }, "The script can only say what is in these notes."),
        ep.cards.map((card) => h("div", { class: "claims" }, h("h3", {}, card.title || "Source"),
          h("ul", {}, (card.claims || []).map((c) => h("li", {}, c.text, c.status ? h("b", { class: /^confirm/i.test(c.status) ? "yes" : null }, named(c.status.toLowerCase())) : null))),
          card.does_not_say ? h("p", {}, h("b", {}, "Not covered: "), card.does_not_say) : null,
          card.disagreement ? h("p", {}, h("b", {}, "Disagreement: "), card.disagreement) : null))) : null),
    h("aside", { class: "panel" },
      h("fieldset", { class: "formats", disabled: locked }, h("legend", { class: "lab" }, "Format"), formats.map(([id, label, says, shape]) => {
        const blocks = shapeBlocks(shape);
        return h("label", {}, h("input", { type: "radio", name: "job", value: id, checked: form.job === id, disabled: id === "debate" && unavailable, onchange: () => { form.job = id; if (id === "brief" && form.minutes > 5) setLength(3); else if (id !== "brief" && form.minutes < 6) setLength(14); keep(); putVoices(); } }),
          strip(blocks, blocks[blocks.length - 1].end), h("span", {}, h("b", {}, label), h("small", {}, says)));
      })),
      h("div", {}, h("label", { class: "ranged lab", htmlFor: "minutes" }, "Length", length),
        h("input", { id: "minutes", type: "range", min: 2, max: 30, value: form.minutes, disabled: locked, oninput: (event) => setLength(Number(event.target.value)) })),
      topicsField(ep, form),
      voices,
      h("details", { class: "more" }, h("summary", {}, "Writing model"), h("div", { class: "in" },
        h("select", { "aria-label": "Writing model", onchange: (event) => { form.model = event.target.value; keep(); } }, options.models.map((m) => h("option", { value: m.id, selected: m.id === form.model }, m.label))))),
      h("div", { style: "display:grid;gap:14px" },
        h("label", { class: "check" }, h("input", { type: "checkbox", checked: form.straight, onchange: (event) => { form.straight = event.target.checked; keep(); nameSubmit(); } }),
          h("span", {}, "Record it straight away", h("small", {}, "Skip reading the script first."))),
        submit,
        ep.script ? h("p", { class: "small soft" }, "Your current script is kept under Earlier scripts.") : null))));

  function setLength(n) { form.minutes = n; length.textContent = n + " min"; $("minutes").value = n; keep(); }
}

/* Read a source as it stands: no notes, no model. */
const useScript = (source) => once(() => api("/api/episodes/" + ep.id + "/script/import", "POST", { source_id: source.id }), (data) => {
  const had = !!ep.script;
  adopt(data, "script");
  history.replaceState({}, "", urlOf(ep.id, tab));
  scrollTo(0, 0);
  toast(data.message + (had ? " The script it replaced is under Earlier scripts." : ""));
});

/* ---------- hearing a voice ---------- */

let sample = null;
let hearing = 0;   // the last sample asked for: an earlier one that arrives late is not played
function hush() { hearing += 1; if (sample) sample.pause(); sample = null; }
async function hear(id, button) {
  hush();
  const mine = hearing;
  audio.pause();
  button.classList.add("busy");
  button.disabled = true;
  try {
    const response = await request("/api/preview-voice", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ voice: id, speed: form.speed }) });
    if (!response.ok) throw new Error((await response.json().catch(() => ({}))).error || "Could not play that voice.");
    const sound = await response.blob();
    if (mine === hearing) {
      const url = URL.createObjectURL(sound);
      sample = new Audio(url);
      sample.addEventListener("ended", () => URL.revokeObjectURL(url), { once: true });
      await sample.play();
    }
  } catch (err) { if (err.name !== "AbortError") fail(err); }
  button.classList.remove("busy");
  button.disabled = false;
}

const hearButton = (id, cls) => h("button", { class: "hear " + (cls || ""), type: "button", "aria-label": "Hear " + voiceOf(id).name, html: ICON.play, onclick: (event) => hear(id, event.currentTarget) });
