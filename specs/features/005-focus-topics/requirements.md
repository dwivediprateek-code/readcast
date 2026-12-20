# 005 Focus topics (suggested on demand)

Status: Implementing
Implements: R-002
Devices: both
Capabilities: writing

## Story

As someone turning sources into an episode, I want to see what topics my sources cover and tap the ones to dig into or leave out, so that I can steer the episode without first reading everything or writing a prompt from scratch. When I don't ask for topics, writing is exactly as fast as today.

## Acceptance criteria

Words used below: a **topic** is a short label for something the included sources cover. Its **choice** is neutral, **More** or **Leave out**. An **angle** is a suggested question the episode could answer.

### AC-005.1 Suggest topics, only when asked

- **Given** a signed-in person on the episode's Sources screen, on a phone (touch) or a desktop (keyboard and mouse), with at least one included source that has text
- **When** they press **Suggest topics** next to the Focus label
- **Then** one model call runs as a background job, using the episode's chosen writing model and a skim of the included sources, with the usual working message and **Stop**
- **And** when it finishes, 3 to 10 topics appear as chips under Focus. Each chip shows a label of at most 40 characters and offers a line of at most 140 characters saying what the topic covers and which source(s) it comes from. Up to 3 angles appear below the chips.
- **And** nothing calls a model until the button is pressed: opening an episode, adding a source and pressing **Write the script** without topics make exactly the model calls they make today.
- **Unhappy paths:**
  - No included source with text: the button is disabled and its tooltip reads `Tick a source with text first.`
  - The model fails, times out or returns nothing usable: the job ends with the usual error banner, `Couldn't find topics in these sources. Try again, or type a focus.`, and the Focus box and any earlier topics are untouched.
  - **Stop** ends the job with no topics saved and nothing else changed.
  - A topic that names no included source, an empty or duplicate label, or anything past the tenth is dropped by the server. If fewer than 3 topics remain, the result counts as a failure (message above).
  - Another job is running on the episode: `409` with `This episode is already working.`, as today.
  - A member: each press counts as one **section rewrite** towards the daily limit and is a **heavy job**. Over the limit or with another heavy job running, it is refused with the existing limit messages. The owner has no limits.

### AC-005.2 Choose topics with a tap or a key

- **Given** suggested topics on screen
- **When** the person taps a chip, or focuses it with Tab and presses Enter or Space
- **Then** its choice moves neutral → **More** → **Leave out** → neutral. Each state looks different without relying on colour alone: **More** shows a plus, **Leave out** shows a minus and struck-through text.
- **And** a screen reader announces the label and its choice (for example `Pricing, leave out`). Each chip is at least 44 by 44 pixels on a phone. Chips wrap onto new lines and never scroll sideways at 360 pixels wide.
- **And** choices are saved on the episode straight away and are still there after a reload or on another device.
- **Unhappy paths:**
  - While the episode is working (writing, rewriting, recording or suggesting), chips are disabled, as the Focus box is today.
  - If saving a choice fails, the chip goes back to its last saved choice and the usual error toast shows.

### AC-005.3 Writing follows the choices

- **Given** an episode with at least one topic set to **More** or **Leave out**
- **When** the person presses **Write the script** (with or without **Record it straight away**)
- **Then** the note-taking step is told to take no notes on the **Leave out** topics and fuller notes on the **More** topics. Because the script may only say what is in the notes, left-out topics do not reach the script.
- **And** the script step is told to spend more of the length on the **More** topics.
- **And** **Rewrite section** uses the same choices, applied to the notes the last script was written from. Changing a choice after writing takes full effect on the next **Write the script**.
- **And** the typed Focus text is still sent as today and still holds up to 500 characters. Topic choices are sent next to it and don't use up those 500 characters.
- **And** with no topics, or only neutral ones, the prompts sent are byte for byte what they are today. A test checks this.
- **Unhappy paths:**
  - Leaving out a topic removes the only disagreement: **Debate** behaves as it does today when the notes record no disagreement.
  - The notes come back with no claims because too much was left out: the job fails with today's message (`The notes came back without claims.`), and the earlier script is kept.

### AC-005.4 Use an angle

- **Given** suggested angles on screen
- **When** the person taps or clicks an angle (or focuses it and presses Enter)
- **Then** the angle's text goes into the Focus box and is saved, as typing it would be. If the box already has text, the angle is added on a new line, and the person can edit it like any focus.
- **Unhappy paths:**
  - If adding the angle would pass 500 characters, nothing changes and a toast reads `Focus is full. Shorten it first.`
  - While the episode is working, angles are disabled.

### AC-005.5 Topics stay true to the sources

- **Given** an episode with suggested topics
- **When** a source is added, removed, ticked or unticked
- **Then** the topics, their choices and the angles are cleared, and **Suggest topics** is offered again. Choices made for a different set of sources never reach the writing step.
- **And** pressing **Suggest topics** again (the button reads **Suggest again** once topics exist) replaces the topics and clears their choices. The Focus text is kept.
- **And** topic labels, descriptions and angles come from source text, so the app shows them as plain text and never as HTML.
- **And** episodes from before this feature, with no topics, open and write exactly as today. The share page and the feed show nothing new.

## Non-functional requirements

- **Speed:** the topic call reads a skim, not the full text. Per included source that means its title, headings and the opening of each paragraph, up to 6,000 characters, and up to 24,000 characters across all sources. One call per press, with no retries beyond the provider's own.
- **No new dependencies and no migration.** Topics live in the episode's existing metadata. An episode without them behaves as today.
- **Tests make no network calls.** The model is faked, as in today's script tests.
- **Visual check:** chips, angles and the Suggest button are checked on phone (360 px) and desktop, light and dark.

## Out of scope

- Topics appearing automatically when sources load (the owner chose on demand, D-054).
- Striking out single claims in the Notes list.
- A one-off steer typed when rewriting one section.
- Saved focus presets or a standing default focus per account.
- Topics for **Read word for word** or imported scripts, which don't use the model.
- Showing which topics made it into the finished script.

## Open questions

None.
