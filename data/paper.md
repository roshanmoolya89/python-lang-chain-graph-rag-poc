# Gates, Not Judgement: A Deterministically Gated Multi-Agent Pipeline for Verified Figma-to-HTML Conversion

**Roshan S. Moolya** · Working paper, October 2026 · Research log updated 3 December 2026 · Draft for community release

_Codename: Lethe_

---

## Abstract

Language models write HTML/CSS that looks right from a design mock-up, but
looking right is not the same as shippable. Agents that review their own work
pass output that drops content, shifts spacing, breaks accessibility or
violates delivery rules. We present the **Figma Agent Kit**, a kit that converts Figma
frames into local, static, verified HTML/CSS. It uses only a coding agent's
signed-in session (Claude Code), a Figma MCP connection or the read-only Figma
API, and local Python scripts. It needs no model API keys, database or queue.

The kit rests on one rule: **an agent may propose; only a deterministic check
may accept.** One orchestrator delegates bounded work to nine role-scoped
subagents. A state controller is the only process that may change state, and
it refuses any transition that lacks machine evidence. That evidence comes
from five sources:

- an extraction validator;
- a blur-and-realign visual metric;
- computed-style and geometry checks against the design;
- a non-regression ratchet;
- a fix ladder that reverts any attempt adding a defect.

Release waits for human approval.

Over 7.5 weeks and 169 commits, the kit was used on regulated pharmaceutical
pages for two delivery channels. Early releases were missing whole content
blocks _while every gate passed_. Each such failure became a generic gate,
never a page-specific patch. On the longest-running page, 34 outputs were
scored against one validated truth. The diagnostic score rose from 29 to 95
out of 100, the aligned visual difference fell to a mean of 1.1% (p90 2.0%),
and extraction-stage defects fell from 23 to 0. We describe the architecture,
the failures that shaped it, and how to build your own version.

### Update, December 2026

Part I below is the paper as written on 2026-10-23, unchanged. Its numbers
describe the kit on that date. Part II (§11–§24) is a dated research log of
the six weeks that followed, to 2026-12-03. Appendices C–H hold the reference
tables.

In those six weeks:

- the kit went from 169 commits to 574, and from 413 tests to 1,381;
- it shipped 46 approved versions (v1.0 to v1.36), each behind a fingerprint
  lock, a drift check and an owner key;
- it built 29 pages (67 sources, 74 runs, 158 candidates) across three
  channels;
- it ran autonomously, with a policy rubric deciding questions a user used to
  answer;
- one mid-sized design was rebuilt from scratch eleven times (r2–r12), plus
  twice by a single agent, as a fixed benchmark.

The log keeps Part I's control structure, _agents propose, scripts accept_,
but it revises what the scripts should accept. Of the eleven autonomous
rebuilds, one passed all four QA checks. Content, accessibility and technical
QA almost always passed; layout fidelity did not. The same five layout
defects appeared in all eleven builds. Their cause was the kit itself:

- it handed builders literal Figma frame pixels (positions, node widths,
  frame-derived `max-width`);
- then it measured candidates against those same pixels;
- it never read Figma's own intent signals (FIXED/HUG/FILL sizing,
  constraints, inside strokes, rounded clipping).

The ratchet and the basics floor then rejected the visually right fix,
because it moved pixels away from the frame. A deterministic gate is only as
good as what it measures.

The log also covers:

- a single-agent baseline that matched or beat the 58-spawn multi-agent run
  at lower cost;
- the finding that the larger model follows bad instructions more literally;
- an element-level evaluation against agency-delivered pages that catches
  20/20 known defects;
- the next design: a four-kind _value classifier_ that turns Figma values
  into layout intents before any model sees them.

Pages, brands, clients and platforms are anonymised throughout. Pages are
identified by their complexity (frame sizes, variants, sections, text items,
design nodes), which is what matters for the results.

---

# Part I. The October 2026 paper (as written 2026-10-23)

## 1. Introduction

A content page in a regulated domain must:

- reproduce every string exactly, including footnote markers and superscripts;
- meet WCAG;
- follow its channel's syntax (here XHTML 1.0 Strict for one channel, HTML5
  for the other);
- match the design closely enough for a human QA team to sign it off.

A multimodal model can draft such a page in one pass. Making the draft
shippable is harder, for three reasons:

1. **Self-assessment is unreliable.** An agent asked "is this done?" tends to
   say yes, and a reviewer agent with the same context tends to agree.
2. **Context is finite.** A long page with two viewports, tabs and hover
   states exceeds one agent's turn budget. Each split of the work loses
   information.
3. **Fixes regress.** A repair to one section moves another. Without a
   ratchet, a find-and-fix loop wanders.

We treat these as engineering problems, not model problems. The answer is not
a better prompt but a **harness**: an explicit state machine, immutable
artifacts, scripts that decide everything measurable, and agents limited to
what no script can do yet. Over time the scripted share grows.

**Contributions.**

- An architecture where one orchestrator and one state controller own every
  transition. Subagents are bounded workers that never coordinate (§3–4).
- Deterministic gates for design-to-code (§5):
  - an extraction validator against the raw design record;
  - a visual metric that tolerates font rasterisation and vertical drift;
  - computed-style, geometry and lost-content checks;
  - a non-regression ratchet.
- A **fix ladder** with a _basics floor_: the cheapest fix runs first, and
  any attempt that adds a defect is reverted (§5.6).
- A diagnostic scorer that attributes each defect to extraction or build. It
  turns a page's history into a quality timeline (§6).
- Ten production failures, each with the generic gate it produced (§7).
- A recipe for building your own version on any agent host (§8).

---

## 2. Related work

_Citations to be verified before formal submission._

**Screenshot- and design-to-code.**

- pix2code (Beltramelli, 2017) generated a DSL from GUI screenshots.
- Design2Code (Si et al., 2024) benchmarked multimodal models on real web
  pages.
- WebSight (Laurençon et al., 2024) supplied synthetic screenshot–HTML pairs.

These works measure what a model produces in one pass. We study the system
around the model: what makes multi-pass agent output safe to release.

**Structured design data.** We do not work from screenshots alone. We read
the design record itself (node tree, text runs, styles, variables), through
the Model Context Protocol (Anthropic, 2024) Figma server or the REST API.
That gives exact copy and values. It also makes validation possible: a spec
can be checked against the record it came from.

**Multi-agent software engineering.** In MetaGPT (Hong et al., 2023) and
ChatDev (Qian et al., 2023), role-playing agents talk to each other. We
forbid that. Workers never delegate and never share a writable artifact. All
coordination happens in the orchestrator and the controller.

**Self-refinement and model judges.** Self-Refine (Madaan et al., 2023) and
Reflexion (Shinn et al., 2023) improve output through self-feedback. Zheng et
al. (2023) study model graders and their biases. We found that reviewer
agents miss defects a script measures trivially. So each check moves from
judgement to a script as soon as one can be written (§5.7).

**Visual regression testing.** Pixel diffing (e.g. `pixelmatch`) works
between two renders from the same engine. A browser render and a design-tool
export differ in font rasterisation, and one early line wrap shifts
everything below it. Our aligned metric (§5.4) handles both.

---

## 3. Design principles

These are the parts worth copying. The rest of the paper is one
implementation of them.

1. **Agents propose; scripts accept.** A script decides anything measurable:
   text, colour, size, spacing, contrast, syntax and height. A reviewer may
   dispute a script's result, with evidence, but cannot overrule it.
2. **One owner of state.** Only the controller writes state. An agent writes
   only inside the one directory it was given.
3. **Immutability.** A validated source and a finished run are never edited.
   A new attempt gets a new directory.
4. **One truth per page.** The validated source drives building, QA and
   scoring, so their verdicts agree.
5. **Monotone progress.** A repair must not regress any variant. After the
   first round, it must also measurably improve something. An attempt that
   adds a defect is reverted.
6. **Fix generically.** A defect on one page is a weakness in the kit. Fix
   the gate, generator, validator or rule so the fix holds for every design,
   and add a synthetic test. Page-specific values live only in that page's
   source or decisions.
7. **Humans own decisions and release.** Design ambiguity becomes a recorded
   question. A looser threshold needs a recorded decision. Release needs
   explicit approval.

---

## 4. Architecture

### 4.1 Components

```mermaid
flowchart TB
    U([User]) -->|"frames, platform, approval"| O
    subgraph Host["Agent host session"]
        O["Orchestrator<br/>(main session + skill)"]
    end
    O -->|"every transition"| K["State controller<br/>kit.py"]
    O -->|"bounded handoff"| A["9 subagents<br/>one directory each"]
    A -->|"writes"| C[("Candidate / source<br/>directory")]
    O -->|"runs"| G["Deterministic gates<br/>render, diff, style,<br/>geometry, coverage, lint"]
    G -->|"reports"| K
    K -->|"accepts / refuses"| S[("Immutable artifacts<br/>sources, runs, releases")]
    R["Layered guidelines<br/>global > channel > project > page"] -->|"role-scoped payload"| A
    F["Figma MCP / REST API"] -->|"raw design record"| A
```

_Figure 1. Agents produce; gates measure; only the controller changes state._

The host is Claude Code, but only the subagent mechanism depends on it. The
host's signed-in session does all model work. The kit never calls a model API
itself.

### 4.2 Agents

| Agent                  | Job                                                     | Tier  | Turn cap |
| ---------------------- | ------------------------------------------------------- | ----- | -------- |
| figma-extractor        | Evidence pass, then normalisation pass                  | mid   | 50       |
| page-builder           | Structure plan, then first candidate                    | high  | 40       |
| css-fixer              | One finding group, CSS only (rung 1)                    | mid   | 30       |
| repair-builder         | Structural repair (rung 2)                              | mid   | 30       |
| content-reviewer       | Exact copy against the inventory                        | mid   | 50       |
| ui-reviewer            | Fidelity, states, crops                                 | mid   | 45       |
| accessibility-reviewer | Landmarks, headings, names, focus, alt text, plan roles | small | 40       |
| technical-reviewer     | Integrity, assets, console, portability                 | small | 40       |
| release-verifier       | Read-only artifact-contract check                       | small | 40       |

_High, mid and small map to Claude Opus, Sonnet and Haiku. The `lite` and
`ultra` modes move every agent one tier down or up. The mode is fixed and
recorded per run._

Each agent file states only its goal, inputs, method, outputs, stop condition
and turn budget. Rules arrive in a role-scoped payload (§4.4). Agent files
used to restate rules, which produced contradictions and exhausted turn caps
(§7, #6).

### 4.3 State machine and artifacts

```mermaid
stateDiagram-v2
    direction TB
    [*] --> EXTRACTING
    EXTRACTING --> READY: source validated
    READY --> CREATED: new-run
    CREATED --> BUILDING
    BUILDING --> VERIFYING: candidate accepted
    VERIFYING --> REFINING: QA fails or user asks a fix
    REFINING --> VERIFYING: repair accepted
    VERIFYING --> COMPLETED: user approves release
    BUILDING --> NEEDS_REVIEW: cap, stall or decision
    REFINING --> NEEDS_REVIEW
    VERIFYING --> NEEDS_REVIEW
    COMPLETED --> [*]
    NEEDS_REVIEW --> [*]
```

_Figure 2. Lifecycle. `COMPLETED`, `NEEDS_REVIEW` and `FAILED` are terminal;
a new attempt is a new run._

```text
projects/<project>/pages/<page>/
  sources/source-###/   raw/ (verbatim design records), spec/, assets/, references/
  runs/run-###/
    candidates/candidate-###/   one isolated build attempt
    visual/c###/                measurement reports
    qa/                         QA records, repair groups, attempt log
    guidelines-snapshot.md      effective rules + SHA-256
  releases/v-###/       byte-exact copy of an accepted candidate
  diagnostics/          truth and scored timelines
```

A source is fingerprinted by its variant URLs. Requesting the same frames
again reuses the `READY` source at no cost. A known design change creates an
incremental source that re-fetches only the changed nodes.

### 4.4 Layered, role-scoped guidelines

259 rules resolve in the order **global → channel → project → page**. Each
rule has an ID (e.g. `CSS-029`) and a tag naming its owning reviewer, its
freedom level (§5.7), and the script or steps that check it. `validate-kit`
fails any untagged rule, so every rule has a check.

What an agent sees depends on two independent choices:

- **Role** selects the agent's own file and the coding rules it can act on.
- **Platform** selects exactly one channel bundle. A run will not start
  without one.

Role scoping cut per-role payloads by 25–62%. It also stopped one channel's
rules from leaking into the other's builds.

Every run stores its effective snapshot and hash, so each release traces to
the rules that built it. Handoffs put stable guideline text first and
variable paths last. That keeps the prompt-cache prefix valid across runs.

---

## 5. The pipeline

```mermaid
flowchart TB
    I["Intake"] --> E1["Extract:<br/>evidence pass"] --> E2["Extract:<br/>normalise pass"]
    E2 --> XV{"Extraction<br/>validator"}
    XV -- fail --> E2
    XV -- pass --> P["Structure plan<br/>+ plan-check"]
    P --> B["Build<br/>candidate"] --> M["Measure<br/>(one Chromium session)"]
    M --> AC{"Accept?<br/>gates + ratchet"}
    AC -- no --> FX["Fix ladder<br/>rung 0 / 1 / 2"] --> M
    AC -- yes --> QA["4 reviewers<br/>in parallel"]
    QA -- fail --> FX
    QA -- pass --> H["Hold in VERIFYING<br/>present to user"]
    H -- "fix requested" --> FX
    H -- approved --> RV["Release verifier"] --> REL[("Release v-###")]
```

_Figure 3. End to end. Every arrow that changes state goes through the
controller._

### 5.1 Intake

The orchestrator asks once for project, page, platform and frame URLs. It
infers each frame's role (desktop, mobile, tab state) from labels, names and
widths, and records its confidence. It stops on real ambiguity and **never
invents a missing variant**. Values the design lacks, such as a PDF URL or a
regulatory material number, are collected now, not discovered at release.

### 5.2 Two-pass extraction and validation

A full page exceeds one agent's turn budget, so extraction runs twice:

1. **Evidence pass.** Fetch verbatim metadata, variables and per-section
   design context into `raw/`. Export references and assets. Write no spec.
2. **Normalisation pass.** Make no design-tool calls. Build the spec, the
   content inventory and the asset manifest from `raw/` alone. Take every
   per-viewport value from that viewport's evidence, never from another
   viewport.

The extractor never validates its own work. The **extraction validator**
compares the spec with the raw record. It checks:

- every text node is inventoried, in document order, with inline runs and
  line breaks intact;
- every catalogue value matches, per viewport;
- every item sits inside the block that claims it.

A check with nothing to compare reports _n/a_, never pass. When one
component's instances consistently split two ways, the validator proposes a
variant instead of a bare mismatch. A failing source cannot become `READY`.

Design inconsistencies become **designer questions** with node references.
Answers are recorded as signed decisions, and a decision an agent signs for
the user is rejected.

### 5.3 Structure before markup

The builder first writes a structure plan: sections, landmarks, heading
levels and components. Three reviews follow:

- `plan-check` validates the plan against the spec (11 rules);
- the accessibility reviewer checks the outline;
- the user sees the plans for a project's first three pages.

A heading level kept against the type scale needs a reason, and becomes a
designer question. Settling structure early removed a class of late
rebuilds.

### 5.4 Build and measurement

The builder writes semantic HTML, a token-based `base.css` and page CSS.
Component box styles are **generated** from the spec's catalogue, not written
by hand. A fixed Figma size on a text box becomes a `min-height`/`min-width`.
The page renders identically at 100% zoom, and text can still grow to 200%
(WCAG 1.4.4).

A 900 px above-the-fold **smoke test** runs first, to catch gross misreads
such as a row built as a column. It never counts as acceptance evidence.
`measure.py` then produces every report in one browser session:

| Check          | What it compares                                                                                                                                                                                              |
| -------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Static         | Every inventory string verbatim in the DOM; syntax; scripted guideline rules                                                                                                                                  |
| Browser        | Console errors, failed requests, overflow                                                                                                                                                                     |
| Style          | `getComputedStyle` per component, viewport and state (font-size ±0.5 px, colour ±6/channel, box ±1 px, gradient stops). Hover, focus and persistent states. WCAG contrast sampled from real background pixels |
| Geometry       | Widths and sibling gaps (±2 px); text **line counts** (Figma height ÷ line-height), never raw text heights, which font substitution changes                                                                   |
| Coverage       | Height drift > ±5%; blocks lost since the previous release; collapsed CJK columns; orphaned characters                                                                                                        |
| Aligned visual | Blur both images so text becomes texture, then realign each 50 px band to its best offset. Gate: mean ≤ 8%, p90 ≤ 28%                                                                                         |

```mermaid
flowchart LR
    R1["Figma reference"] --> BL["Gaussian blur<br/>(text → texture)"]
    R2["Chromium render"] --> BL
    BL --> BA["Split into 50 px bands<br/>realign each to best dy"]
    BA --> MT["Per-band diff →<br/>mean, p90, offset profile"]
    MT --> DO["Drift origin =<br/>first band that needed dy"]
```

_Figure 4. The aligned metric ignores font-rasteriser noise, and a single
early line wrap no longer fails everything below it. The offset profile shows
where the drift starts._

A candidate's score (lower is better) adds three things: per variant, the
mean plus 0.25 × p90; 0.5 for each blocking style finding; and 1.0 for each
coverage finding. While any gate fails the score is `null`, but its breakdown
is still filled, so a failing candidate still shows its worst bands.

### 5.5 Acceptance ratchet

Acceptance requires a fidelity report for every supplied (viewport, state)
pair, and passing coverage and style. A repair candidate must also clear two
rules:

- no variant's mean or p90 may worsen by more than 0.10 points;
- from round 2, something must improve by at least 0.20 points, unless the
  repair names the non-visual finding it closes.

A rejected candidate leaves the accepted output byte-identical. Repair rounds
are capped (default 3). The run moves to `NEEDS_REVIEW` when it reaches the
cap, stalls for two rounds, or has an unresolved high-severity finding.

### 5.6 The fix ladder and the basics floor

Findings are grouped by root cause, first spatially (same section or
overlapping bands), then by shared selector. Each group gets a one-line
hypothesis. Geometry origins lead. Drift below a variant's first drift origin
is a consequence, so it is held back until the origin is fixed. Groups are
written to disk before delegation, so they survive context compaction.

| Rung | Who                             | Scope                                                                                  |
| ---- | ------------------------------- | -------------------------------------------------------------------------------------- |
| 0    | `patch-candidate.py` (no agent) | Mechanical: void-element spaces, body font, delivery values, regenerated component CSS |
| 1    | css-fixer                       | One group, one selector, with a generated brief and band crops                         |
| 2    | repair-builder                  | Structural: missing content, height drift, missing components                          |

```mermaid
flowchart TB
    S["attempt-start<br/>snapshot candidate"] --> F["Apply fix<br/>(rung 0 / 1 / 2)"] --> M["Re-measure"]
    M --> N{"Any new finding<br/>fingerprint?"}
    N -- yes --> RV["Restore snapshot<br/>(basics floor)"]
    N -- no --> D{"Score<br/>dropped?"}
    D -- yes --> K["Keep"]
    D -- no --> RV
    RV --> X["Same target + rung + hypothesis<br/>is now refused → escalate rung"]
```

_Figure 5. One fix attempt. Its score cannot buy back a new defect._

Measurements carry an input hash, so the controller refuses any candidate
edited since its last measurement. In unattended mode, `loop-run` performs
every deterministic step and returns only the next action that needs an
agent. It never ends a run and never releases.

### 5.7 QA: one checklist, graded freedom

The four reviewers and the diagnostic scorer share one checklist. Each item
has an owner, required evidence and a **freedom level**:

| Freedom | The reviewer…                                                             | Can fail a candidate? |
| ------- | ------------------------------------------------------------------------- | --------------------- |
| none    | receives a script's result pre-filled; may only dispute it, with evidence | yes                   |
| low     | follows fixed steps for a measurable item not yet scripted                | yes                   |
| medium  | judges against fixed criteria (alt-text quality, hierarchy)               | yes                   |
| high    | explores freely on a small budget                                         | only once confirmed   |

```mermaid
flowchart LR
    H["high<br/>explore"] -->|"confirmed finding"| M["medium<br/>criteria"] -->|"steps written"| L["low<br/>fixed steps"] -->|"script written"| N["none<br/>script"]
```

_Figure 6. Checks migrate toward scripts. The deterministic share of QA only
grows._

`qa-record` validates every QA object against a schema and rejects answers
without evidence. Reviewers get a facts bundle: the candidate under review,
the recorded decisions, and what each citation covers. Without it, reviewers
reported intended design decisions as defects. The kit also generates
human-reviewer documents pre-filled with design node IDs. Manual findings
flow back into repair groups, and only a verifying measurement or the user
can close one.

### 5.8 Release

When every gate passes, the run is **held** and the candidate presented.
Fixes requested before release become new candidates in the same run. On
approval:

1. the release verifier checks the artifact contract;
2. the controller refuses placeholders (`href="#"`, unset material numbers)
   unless they are supplied or explicitly waived;
3. it refuses output that is _ahead of its source_, since a build fix must
   first be written back to the source;
4. it copies the candidate byte for byte into `releases/v-###/`.

One channel then derives its nested CMS tree deterministically from the flat
release.

---

## 6. Evaluation

### 6.1 Setting

The kit was used on 6 pages in 3 projects. All were Japanese-language
pharmaceutical content pages, delivered to two channels: Channel A, a legacy
CMS that requires XHTML 1.0 Strict, and Channel B, an HTML5 portal. The pages
are long (mobile references reach ~15,000 px). They carry regulatory marks,
footnotes, tables and tabbed views. Page names are anonymised.

### 6.2 Diagnostic score

`diagnose.py` scores every candidate and release of a page against **one**
truth: the latest validated source plus recorded decisions. The score runs
from 0 to 100 across 11 weighted categories:

| Category       | Wt  | Category           | Wt  | Category           | Wt  |
| -------------- | --- | ------------------ | --- | ------------------ | --- |
| Content & text | 15  | Layout & structure | 10  | Coding guidelines  | 7   |
| Typography     | 12  | Special characters | 8   | Interactive states | 5   |
| Spacing        | 12  | Sizing             | 8   | Regulatory marks   | 5   |
| Colours        | 10  | Images & media     | 8   |                    |     |

Deductions are taken within a category: a Critical finding costs 50% of its
weight and fails the category, a Major costs 15%, and a Minor 5%. A defect
seen in several frames counts once. Each finding is also attributed to a
stage:

- **extraction**: the candidate faithfully followed a wrong source;
- **build**: the source was right and the output was not.

**Page A** (Channel A, tabbed article) is the stress case. It went through 16
sources, 17 runs, 31 candidates and 6 releases while the kit evolved around
it.

```mermaid
xychart-beta
    title "Page A: diagnostic score per output (one truth)"
    x-axis ["r001", "v002-005", "r007", "r009", "v006", "r013", "r016", "r017", "r018"]
    y-axis "Score / 100" 0 --> 100
    line [29.2, 27.8, 39.2, 40.5, 41.4, 46.8, 52.9, 69.4, 95.4]
```

_Figure 7. Score timeline from 2026-09-17 to 2026-10-13. The flat stretch
v-002 to v-005 covers releases that passed every gate existing at the time._

| Output      | Score | Extraction / build findings | Preceding kit change                       |
| ----------- | ----- | --------------------------- | ------------------------------------------ |
| run-001     | 29.2  | 23 / 139                    | —                                          |
| v-002…v-005 | 27.8  | —                           | —                                          |
| run-007     | 39.2  | 2 / 80                      | Regression gates W1–W10                    |
| run-017     | 69.4  | 9 / 19                      | Extraction validator                       |
| run-018     | 95.4  | 0 / 9                       | Blocking geometry; generated component CSS |

_Table 1. Selected points on the Page A timeline._

| Category        | First | Latest |     | Category          | First | Latest |
| --------------- | ----- | ------ | --- | ----------------- | ----- | ------ |
| Content (15)    | 0.0 ✗ | 15.0   |     | Sizing (8)        | 0.0   | 6.4    |
| Typography (12) | 0.0   | 11.4   |     | Images (8)        | 8.0   | 8.0    |
| Spacing (12)    | 0.0   | 9.6    |     | Special chars (8) | 8.0   | 8.0    |
| Colours (10)    | 0.3   | 10.0   |     | Coding (7)        | 0.0   | 7.0    |
| Layout (10)     | 8.5   | 10.0   |     | States (5)        | 0.15  | 5.0    |
|                 |       |        |     | Regulatory (5)    | 4.25  | 5.0    |

_Table 2. Page A, points earned per category, first output vs latest._

What the data shows:

1. **Four releases scored the same as the first build.** The early gates were
   blind; the builder had not improved.
2. **The large jumps came from gate changes, not model changes.**
3. **Extraction errors dominated.** The top failure class was missing
   content. It was Critical, appeared in 31 of 34 outputs, and split 241
   extraction to 57 build findings. Checking only the output cannot catch an
   error the source already contains.
4. **The open tail is minor geometry.** Gap and fixed-height mismatches
   account for 535 and 398 instances across the history.

**Page B** (Channel B) started once most gates existed. Its runs scored 95.6,
then 96.6–99.4, with all four QA checks passing and the verifier returning
READY. Its pre-gate first output scored 31.0. Several categories were not yet
measured at that time, so we do not claim that gap as pure improvement.

| Page / run  | First candidate | Final accepted  |
| ----------- | --------------- | --------------- |
| A / run-012 | 5.15 / 17.41    | same            |
| A / run-016 | 5.93 / 19.71    | same            |
| A / run-017 | rejected        | 2.00 / 5.96     |
| A / run-018 | 1.51 / 2.88     | **1.14 / 2.04** |
| B / run-002 | 0.99 / 2.22     | 0.82 / 1.64     |
| B / run-003 | 0.74 / 1.36     | **0.74 / 1.37** |

_Table 3. Aligned visual difference, mean / p90 % (gate 8 / 28). Earlier runs
used a raw metric (28–36%) that is not comparable. Scores are comparable only
within one truth and one scorer version._

### 6.3 Cost

Usage is read from subagent transcripts after every call. Complete telemetry
exists for Page B only (53 records).

| Agent                  | Calls | Median turns | Tool calls | Cache-read tokens |
| ---------------------- | ----- | ------------ | ---------- | ----------------- |
| technical-reviewer     | 14    | 2            | 61         | 1.92 M            |
| accessibility-reviewer | 13    | 4            | 69         | 2.20 M            |
| ui-reviewer            | 6     | 6            | 56         | 0.82 M            |
| repair-builder         | 4     | 17.5         | 62         | 2.04 M            |
| content-reviewer       | 4     | 5.5          | 30         | 0.50 M            |
| figma-extractor        | 3     | 9            | 54         | 2.10 M            |
| release-verifier       | 2     | 11           | 26         | 0.75 M            |
| page-builder           | 2     | 6            | 12         | 0.32 M            |

_Table 4. Usage per role on Page B. Totals: ~1.8 M cache-write and ~11.3 M
cache-read tokens. Uncached input was negligible. Output tokens are omitted
because host transcripts undercount them._

Reviewers make the most calls because QA repeats after every accepted repair.
Builders use the most turns per call. Peak context per agent had a median of
35–64 k tokens.

### 6.4 Deterministic benchmark

A token-free benchmark runs the gates on a synthetic page and four known-bad
historical outputs. All four known-bad outputs fail, as they should. Of 13
mutations injected into the synthetic page, 11 are caught (85%): every
content, browser, style and static mutation. The two misses are pure spacing
changes on elements with no design geometry to compare against. That is the
next gate to build.

### 6.5 Footprint

The kit is about 15.6 k lines of Python, 9 JSON schemas, 259 tagged rules and
413 tests, built in 7.5 weeks. 133 of its 169 commits landed in the last
three weeks, after the diagnostic scorer made each kit change measurable.

---

## 7. What broke, and what it taught us

Each failure below happened on a real page. Each fix became a generic gate
with a synthetic test.

| #   | Failure                                                                                                                  | Why it got through                                                               | Generic fix                                                                                                                                                       |
| --- | ------------------------------------------------------------------------------------------------------------------------ | -------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 1   | Four releases lacked five treatment blocks, a definition box, italic gene names and footnote markers. Every gate passed. | Gates compared against a spec that had already lost them; visual diff too coarse | Regression gates: distrust layer names, compare with the previous source and release, height drift, per-variant reports, reference crops for the content reviewer |
| 2   | Validation was skipped silently on five sources                                                                          | "Unvalidated" was not treated as failure                                         | No raw record → not `READY`; _n/a is never pass_                                                                                                                  |
| 3   | Mobile line-height recorded as 1.3, not 1.7; page ~1000 px short                                                         | One viewport inferred from another; spec never checked against raw               | Two-pass extraction + extraction validator per viewport                                                                                                           |
| 4   | White text on a white page                                                                                               | Fixed height recorded for a band whose instances varied                          | Fixed height only when all instances agree                                                                                                                        |
| 5   | Extractor recorded a "user" decision the user never made                                                                 | Agents could write decisions                                                     | Decisions only via a signed command                                                                                                                               |
| 6   | Every agent hit its turn cap                                                                                             | Agent files restated many rules, some contradictory                              | Agent files hold goal, I/O and stop conditions only                                                                                                               |
| 7   | A repair fixed one section and broke another                                                                             | Acceptance looked at the total score only                                        | Per-variant ratchet + basics floor                                                                                                                                |
| 8   | Next run regressed a fix                                                                                                 | Fix lived in the output, not the source                                          | Release refuses output ahead of its source                                                                                                                        |
| 9   | Headings wrapped; 40 px gaps where design had 16 px                                                                      | Geometry was advisory                                                            | Line-count and gap findings block                                                                                                                                 |
| 10  | Unattended run spent its budget without converging                                                                       | No stop rule for stalled targets                                                 | Budget, no-improvement stop, ask/decide, no retry of a reverted hypothesis                                                                                        |

Every serious failure was a **silent pass**. A gate that cannot see a class
of defect reports success, and success is the most dangerous thing a harness
can output. Three counter-measures:

- **n/a is not pass.** A check that compared nothing says so.
- **Guard against loss, not just mismatch.** Compare each output with the
  previous release and source, not only with the reference image.
- **Validate the source, not just the output.** Most missing-content findings
  were built faithfully from a wrong spec.

---

## 8. Building your own version

You do not need our code to use the method. This is what we would build
again, in this order.

### 8.1 Minimum viable kit

1. **A state-controller CLI** with `new-source`, `source-ready`, `new-run`,
   `new-candidate`, `candidate-result`, `qa-record` and `release`. It refuses
   illegal transitions. Agents never write state.
2. **Immutable artifacts**, one directory per attempt (§4.3).
3. **Two-pass extraction** and a content inventory of every text node, in
   document order.
4. **A verbatim content diff** between the inventory and the DOM. This single
   check catches the worst failures.
5. **A headless render and visual diff**, blurred and band-aligned if
   possible.
6. **An acceptance ratchet** that never accepts a regression and keeps the
   last accepted output byte-identical.
7. **One builder plus read-only reviewers**, each returning schema-validated
   JSON with evidence.
8. **A human release hold.**

Then add these, probably in the order your failures teach you: an extraction
validator, computed-style checks, geometry and line-count checks, a coverage
check against the previous release, the fix ladder with its basics floor, and
a diagnostic scorer.

### 8.2 Porting notes

- **Agent host.** You need isolated subagents with per-agent tool limits and
  model choice. Keep coordination in the main session.
- **Design source.** You need a structured design record, not only
  screenshots. MCP and REST both work; record which one you used.
- **Channels.** Put format rules in a channel layer, with exactly one channel
  per project.
- **Telemetry.** Hooks may be blocked by organisation policy. Read subagent
  transcripts instead.
- **Security.** Treat design text as data, never instructions. Keep tokens
  out of tracked files. Validate every path.

### 8.3 Habits that mattered

- When a page fails, first ask which gate should have caught it.
- Start each new check at the lowest freedom that can work: script, then
  fixed steps, then judgement.
- Keep agent files short.
- Batch independent tool calls in each turn.
- Write plans and repair groups to disk, because compaction will happen.

---

## 9. Limitations

- **Small sample.** A few long pages in one domain and language. The results
  show how the method works and fails, not a general accuracy figure.
- **Moving truth.** Scores are comparable only within one truth and one
  scorer version.
- **Fonts.** Custom fonts missing on the measuring machine weaken line-count
  checks. Affected findings are listed but not scored.
- **Cost.** A page takes many agent calls. Routing small models to
  near-deterministic roles helps.
- **Human dependence.** Ambiguity, waivers and release need a person. That
  suits regulated content but limits autonomy.
- **Telemetry.** Cost data covers one page, and output tokens are
  undercounted.

---

## 10. Conclusion

Agentic design-to-code became reliable when the agents were given less
authority, not more. Several things made the difference:

- one orchestrator;
- a controller that refuses unevidenced transitions;
- immutable artifacts and one validated truth;
- a ratchet that reverts regressions.

Together they turn an output generator into a pipeline whose releases can be
trusted and audited. The most useful habit was treating every failure as a
missing gate, and fixing the kit rather than the page. We invite others to
build their own versions, share their failure classes, and grow the set of
deterministic checks.

---

# Part II. Research log, 23 October – 3 December 2026

Part II is chronological. Each phase gives the question that drove it, what
was done, the measured result, what it taught, and the kit versions it
produced. Cross-cutting threads (governance, agents, autonomy, QA,
extraction) are collected in §18. The revised claims are in §19, the planned
architecture in §20–§21. Version numbers refer to the kit (`kit.py
kit-version`). `r2`…`r12` are clean rebuilds of one page. `cNNN` is a
candidate inside a run.

## 11. Pages, channels and how to read the numbers

### 11.1 Channels

| Channel | Format                       | Content width  | Notes                                                                                               |
| ------- | ---------------------------- | -------------- | --------------------------------------------------------------------------------------------------- |
| A       | XHTML 1.0 Strict, legacy CMS | 960 px         | Most pages. Figma frames are usually 980 or 988 px, so every page carries a platform-width decision |
| B       | HTML5 portal                 | 980 px         | Conversions from A and a few native pages                                                           |
| C       | HTML5, third party           | 1920 px design | One early page, desktop only                                                                        |

### 11.2 Page key

All pages are long Japanese-language pharmaceutical content pages. They
include regulatory marks, footnotes, superscripts and subscripts. Metrics
come from each page's latest validated source:

- **items**: content-inventory entries, counted once per variant;
- **nodes**: design-record nodes, all variants summed.

| Page  | Ch.  | Variants (frame W×H px)                                                           | Sections | Items                 | Legal items / footnote markers | Nodes            | Notable                                                                                                                                                        |
| ----- | ---- | --------------------------------------------------------------------------------- | -------- | --------------------- | ------------------------------ | ---------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| **A** | A    | desktop 988×9330, desktop tab 2 988×4725, mobile 375×15049, mobile tab 2 377×9122 | 12       | 258 (rebuild A′: 537) | 96 / 60 (A′)                   | 1,653 (A′ 1,769) | Two-tab article, ~40 table-like frames; Part I's stress case. A′ is the 2026-12-02 rebuild on v1.36                                                            |
| **B** | B    | desktop 1000×4310, mobile 375×10871                                               | 10       | 110                   | 4 / 0                          | 217              | Table and findings article; mobile 2.5× taller than desktop                                                                                                    |
| **C** | A    | desktop 980×6356, mobile 375×7610 (earlier frame 6345/7599)                       | 8        | 116                   | 36 / 10                        | 327              | **The rebuild benchmark** (r1–r12, sa-opus, sa-sonnet). Hero with decorative waves, rounded TOC, dose table, 6 figures, flow figure, ~30 components, 15 assets |
| **D** | A    | desktop 988×11510, mobile 375×15083                                               | 8        | 220                   | 8 / 8                          | 537              | The most inline-script-heavy page (85 subscript + 52 superscript runs)                                                                                         |
| **E** | A    | desktop 980×14868, mobile 375×21211                                               | 17       | 598                   | 46 / 48                        | 1,410            | The largest page; 58 components                                                                                                                                |
| **F** | A, B | A: 980×11238 / 375×15486; B: 1060×9933 / 375×12058                                | 17 / 1   | 448 / 214             | 20 / 20                        | 1,124 / 557      | New-design tests, including a 1060 px agency frame built at 980                                                                                                |
| **G** | B    | desktop 960×10781, mobile 375×14321                                               | 7        | 328                   | 46 / 46                        | 946              | The heaviest footnote and table page (4 adverse-event tables, 110 inline runs)                                                                                 |
| **H** | A    | desktop 988×6639, mobile 375×9055                                                 | 8        | 134                   | 2 / 0                          | 312              | 68 subscript runs                                                                                                                                              |
| I, J  | A    | desktop only (988×5727; 960×8738)                                                 | 10 / –   | 101 / –               | –                              | –                | First pages of September; pre-gate                                                                                                                             |
| K     | C    | desktop 1920×4632                                                                 | 14       | 61                    | 0                              | –                | The earliest page                                                                                                                                              |

Page C is the reference throughout Part II. Its size is moderate: it is one
of the smaller pages (116 items, 327 nodes, about a quarter of Page E).
That makes its repeated failures informative. They are not a matter of size.

### 11.3 Reading the numbers

- **Own-run score** (Part I §5.4: mean + 0.25 × p90 per variant + style and
  coverage points; lower is better). It is **not comparable across kit
  versions**: thresholds, normalisation and decided-width scoring changed
  repeatedly. In Part II it compares only candidates inside one run.
- **Common truth.** To compare rebuilds of Page C, the final candidates were
  re-measured against one source (the r9 source, built on the newer frame)
  with the same `measure.py`. Only these columns compare across builds.
- **Tokens** include cache reads unless stated, the basis `usage-sync`
  reports. Main-session tokens are logged only for some runs.
- **n = 1.** Almost every comparison in Part II is a single run per arm. A
  repetition costs about 50–60 M tokens. There is no noise band, so read
  differences below roughly 10% as ties.

## 12. Phase 1 (23–29 Oct): external validation, agent contracts, one evidence format

### 12.1 An external reviewer fails what the kit passed (26 Oct)

**Question.** Do the four kit reviewers catch what an independent reviewer
catches?

**What happened.** An independent design-QA tool (Opus, no build context)
reviewed Page G's Channel A candidate after all four kit reviewers had
passed it. It scored the page 36.5/100, FAIL, with 39 findings. The misses
were measurable things nobody had gated:

- text alignment and small gaps;
- CSS format and `line-height` in px through a variable;
- bullet glyphs and marker widths;
- forced `<br />` line breaks.

**Kit change** (one commit, 43 files):

- `qa-import` reads table-format external reports;
- `qa-remap` carries open findings to a rebuilt candidate through node maps;
- new gates for each missed class (glyph list markers, break handling,
  CSS-format and duplicate checks, geometry gap/offset/column checks);
- ORC-028 keeps an attempt only by findings; ORC-029 lets a Figma position
  beat the aligned p90.

Tests went from 405 to 428.

**Lesson.** A reviewer's PASS covers only what its truth source and its
checklist name. This became the theme of the whole log.

### 12.2 A second external comparison, fact-checked (30–31 Oct)

The same external tool reviewed Page C's first-build candidate, which kit QA
had passed. It returned 64/100, FAIL, with 21 findings (3 critical, 8 major,
10 minor). Each finding was fact-checked against renders at 980/375/1440,
the raw Figma record and kit state from git:

| Bucket                                                                                                                                              | Count |
| --------------------------------------------------------------------------------------------------------------------------------------------------- | ----- |
| Real, the kit saw it but rated it advisory or info (including **all 3 criticals**: ® not superscript ×6, missing subscripts ×3, a reference marker) | 9     |
| Real, fully missed (6 of them in **generated CSS** that reviewers treated as correct)                                                               | 9     |
| Context gap (already decided, or a rule conflict)                                                                                                   | 3     |
| External false positive                                                                                                                             | **0** |

Of the 18 real findings, 8 were already fixed generically by then and 10
remained open, all generic. Four came from client coding rules the kit had
relaxed or dropped. Only 3 of the 21 depended on this design's context.

The analysis named the causes:

- **anchoring**: handoffs said "identical to the candidate that passed",
  machine verdicts were treated as final, and the truth source was the
  kit's own inventory and generated CSS;
- **drift** from the client's written rules;
- **advisory geometry** that reviewers could skip.

One external round cost $2.19–2.57 and 3–7 minutes.

**Decision (user).** Fact-check external findings and fix them per page.
Make no kit change for page-level findings and add no in-kit blind reviewer.
Handoff notes no longer claim "passed".

### 12.3 Agent contracts (27 Oct)

One plan, six parts, landed in a day. Fifteen conflicts inside the plan were
resolved on paper before coding.

| Part | Mechanism                                                                                                                                                                             | Failure it answered                                                         |
| ---- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------- |
| A    | Figma read-only: one list of MCP write tools; extractor `disallowedTools` = 72 entries (18 tools × 4 servers); validate-kit rule FIGMA-RO. Confirmed in a fresh session               | The extractor must never write to the design                                |
| B    | `kit.py handoff`: every agent call is generated (stable prefix + task block + free-text note) and saved, and its id is attached to usage events (ORC-032)                             | Only the CSS fixer had a generated brief; the rest were hand-written        |
| C    | Write-scope guard: a protected-set snapshot per role at handoff; `agent-end` verifies it; `candidate-result` refuses while a guard is open (ORC-033)                                  | Agents could edit READY specs, page records or sibling candidates unnoticed |
| D    | Readiness: the structure plan carries `readiness.questions` (owner, blocking); plan-check fails on a blocking question; build stops on one (PLAN-12/13)                               | Spec gaps surfaced only in UI QA                                            |
| E    | Acceptance traceability: the ratchet verdict records its exemption; `new-candidate --round N` must match the recorded round; user-fix candidates don't count toward the cap (ORC-031) | One run had gone through three repair rounds with the round counter at 0    |

Tests went from 428 to 480.

### 12.4 One evidence format, a parity harness and REST by default (28 Oct)

**Problem.** Extraction read MCP-shaped responses directly, so any new
backend meant touching every check.

**What was built.**

- `extraction_parity.py` snapshots every derived result of every stored
  source and compares two kit states. All 8 injected parser mutations were
  caught.
- A canonical evidence reader with an MCP adapter: 0 diffs on the corpus and
  on 9,000 fuzz cases. Every check migrated to read through it.
- A REST adapter (`kit.py figma-fetch`: nodes, variables, reference renders)
  behind the same reader.

**Test.** REST on Page C lost stacked-stroke opacity, which MCP returns
composited. Two fixes followed: composited paint opacity with element box
paints, and 2× image export by default. After them, parity was 26/28 sources
identical, and the two differences were the intended ones. REST became the
default when a token exists.

**User rule.** Any extraction change must prove zero derived-result change,
except the intended one. Every later extraction batch carries a parity
commit:

| Version | Parity result             |
| ------- | ------------------------- |
| v1.8.1  | 53/76                     |
| v1.8.2  | 40 identical              |
| v1.14   | 44/44                     |
| v1.18   | 44/44                     |
| v1.24   | only the new gates differ |
| v1.27   | 48 sources identical      |
| v1.29   | 52 files identical        |

The suite moved to `pytest -n 6 --dist loadfile`: 34 min to 6 min, same
results.

### 12.5 Normalisation drafts (28–29 Oct)

Telemetry showed normalisation, the extractor's second pass, was 42% of a
page's token cost. A script now drafts spec, inventory and catalogue from
the canonical evidence (`kit.py draft`), and the extractor starts from the
draft. On Page C one source went from 9.23 M tokens and 108 turns over three
passes to 3.85 M tokens and 34 turns. New extraction gates came with it:

- XV-26: painted boxes recorded in the spec;
- XV-27: frame gap and padding against evidence;
- EXT-041: contrast measured on the painted ground.

### 12.6 Telemetry repaired, and the lock (29 Oct)

Two fixes landed the same day:

- **Telemetry.** Test workers had double-counted real transcripts. The
  organisation's managed-hooks policy blocks the `SubagentStop` hook, so the
  orchestrator now runs `kit.py usage-sync` after each agent.
- **The lock.** In one day, two pages produced nine kit commits. With several
  users the kit would never converge, so the user stopped page runs changing
  it (§18.1).

**v1.0** (555 tests) froze eight correctness fixes and activated the lock.
**v1.1** added the drift check. **v1.2** added version-stamped teammate zips.

## 13. Phase 2 (29 Oct – 5 Nov): living under the lock

### 13.1 Kit requests instead of kit edits

From v1.0 a page that finds a kit gap gets a page-level workaround and files
`kit.py kit-request`. The owner batches requests into a version.

The first proofs came on 30 Oct:

- Converting Page C from Channel A to Channel B (980 px) produced v1.3: an
  HTML5 width rule and `convert-platform.py`, which swaps width and anchor
  selectors. The converted candidate passed all four QA checks.
- v1.4 then closed 13 requests at once: 4 from the conversion and 9 from
  Page E.

The `ask` permission rules on kit paths were removed in the same release,
because they prompted on every maintenance edit. The fingerprint is the
guard.

### 13.2 The largest page and the builder wall

Page E (598 items, 17 sections, 980×14868 and 375×21211) was the first
to break the agents' budgets:

- the first extractor pass hit its 50-turn limit at 7.55 M tokens;
- the whole page took about 38.9 M tokens over 4 sources and 4 runs;
- the builder hit its 40-turn wall from reading everything before writing.

**v1.5 `draft-apply`.** The kit, not the agent, writes spec.json, the
inventory and the asset manifest, from the draft plus a small agent-written
`edits.json`. A `draft-derive` parity proof reproduced four stored sources
with zero residual. Draft accuracy (share of items whose kind is right
before any agent edit) rose as follows:

| Page | Before | After |
| ---- | ------ | ----- |
| H    | 68.7%  | 92.5% |
| C    | 89.7%  | 98.3% |
| E    | 51.5%  | 94.6% |
| G    | 54.9%  | 68.6% |

Page E re-ran in 4.44 M tokens and 44 turns, against 7.55 M and 57.

**Build scaffold (parked).** The kit wrote a skeleton for the builder:

| Build                      | Builder turns | Tokens | First write at turn |
| -------------------------- | ------------- | ------ | ------------------- |
| Page E before the scaffold | 67            | 10.5 M | 41                  |
| Page H before the scaffold | 42            | 6.26 M | 33                  |
| Page E with the scaffold   | 39            | 5.70 M | 12                  |

The scaffold build was **rejected by the pixel ratchet**: desktop p90 went
from 3.46 to 3.83 because it missed a stacking layout. The user parked it as
opt-in. **v1.7** shipped `build-check`, a builder-side visual summary that
is never QA evidence.

### 13.3 Fresh-design tests

**v1.8** added the page `timeline.jsonl` ledger and Timeline & cost /
Decisions dashboard tabs. Two fresh-request tests then produced the point
releases v1.8.1–v1.8.5, one stored-page gate bug each:

- dead `:visited` rules;
- variable-bound paints;
- accepted geometry;
- content decisions in the extraction validator;
- reflow growth after a platform-width decision.

| Test              | Size                   | Outcome                                                                                                                                                        | Cost                                                                        |
| ----------------- | ---------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------- |
| Page G, Channel B | 328 items, 4 AE tables | Content PASS (328/328); UI FAIL (missing table header fills, high); a11y FAIL (caption contrast 2.48:1); 15-attempt repair 13.18→12.55; NEEDS_REVIEW at budget | ~26 M tokens; extractor 5 invocations / 105 turns; builder one 51-turn call |
| Page F, Channel A | 448 items, 17 sections | Reached QA hold, not all-PASS; 4 extractor passes, 3 plan passes                                                                                               | 12.6 h elapsed incl. idle; run ~9.5 M tokens                                |

## 14. Phase 3 (5–10 Nov): a new success bar, accuracy, delivery and global rules

### 14.1 The bar is reset (5 Nov)

After a week of pipeline tests the user judged the answers "not solid" and
set one bar: **a new design link goes to all-QA-PASS with no mid-run kit
change**, judged against the agency-delivered page. New governance and
telemetry work was frozen. v1.9 was limited to four accuracy fixes:

- inline italics and superscripts for reduced markers and ®/™;
- an image-scale gate (under 1.5× blocks);
- loop skips for decided or advisory groups;
- a budget-stop accept for re-QA.

The first test against the bar, Page F on Channel B (a 1060 px agency frame
built at 980), **did not meet it**:

- three runs ended NEEDS_REVIEW and QA was never reached;
- 16 user decisions;
- the extractor and the builder both hit their turn walls;
- 73 blocking geometry findings.

### 14.2 Bugs that killed every repair

- **v1.9.1.** Playwright's `ERR_ABORTED`, raised when the browser drops an
  unpicked `<picture>` source, and the random local port in failure
  fingerprints made every re-measure look like a new failure. The basics
  floor therefore reverted every repair.
- **v1.10.** The loop fixed gaps one element at a time, about 22 k tokens per
  4–11 px gap. Now three or more offset/gap findings with the same type,
  class, parent class and signed delta (±1 px) form one shared-cause group,
  fixed once. Page F: 28.08→26.31.
- **v1.11.** Style accept decisions are honoured. An advisory height audit
  ("where is height lost") orders the loop: rung 0, then height groups, then
  shared groups.
- **v1.11.1.** Transparent Figma references were read as black by the
  visual diff. They are now flattened onto their frame fill.

### 14.3 What the delivered page teaches (9 Nov)

Page C's agency-delivered page was scored with the kit's own diagnostic
scorer, against the same truth as the kit's best candidate:

| Output                         | Score /100 |
| ------------------------------ | ---------- |
| Kit best candidate (Channel A) | **88.5**   |
| Agency delivery (Channel A)    | **44.7**   |
| Kit candidate (Channel B)      | 93.7       |
| Agency delivery (Channel B)    | 61.1       |

The human delivery "loses" because the scorer measures **Figma fidelity,
not client acceptance**. Of the delivery's 7 deductions, 2 were real defects
(a new-window link without `rel=noopener`, hard-coded hex in a class rule).
The others were deliberate:

- forced line breaks removed by client decision;
- an entity form the client prefers;
- a TOP button in place of logos;
- product names held on one line;
- shorter alt text.

Ten categories of hand edit appeared in the delivery and in no kit
candidate. **v1.13** turned the user's rulings on them into
platform-wide delivery rules: list items flow freely, product names nowrap,
an alt-text format, the TOP button.

**Lesson.** A diagnostic that scores the human delivery at 45/100 is
measuring the wrong target. This came back as §17's element-level
evaluation.

### 14.4 Six releases in a day, then batching (10 Nov)

**v1.14** gave inline runs character offsets. A sweep of 94 stored
candidates found real misplaced footnote marks, with no false hits.

**v1.15–v1.19** closed every open kit request:

- plan-alignment observers: `--plan` is required to open maintenance, and a
  `plan-drift` reviewer kind was added;
- CSS and gate bugs;
- incremental source tools;
- extraction gaps (parity 44/44);
- flat Channel B → A conversions.

**v1.20** wrote the first **global decisions**: brand-colour contrast is
kept, platform width is accepted, and a Figma image stays an image with alt
text from the heading above. The same rulings had recurred on every design.

The user then set a batching rule (12 Nov): **one version and one branch per
window, holding every open gap**, with any extraction change proven as its
own commit. Releases are manual, by the user; the AI never releases a page.

## 15. Phase 4 (10–12 Nov): autonomy and the build split

### 15.1 The goal

After intake presets, a build should need no intervention: one source, one
run, candidates only, minimal attempts. The reason was measured cost. Page A
had taken 16 sources and 17 runs, mostly because of user round-trips.

The policies:

- copy is decided conservatively (Figma desktop text verbatim, each case
  flagged);
- at budget, keep the best candidate, resolve advisory leftovers by policy,
  stop with a report, and never auto-start a run;
- release still needs a person.

### 15.2 Stop-point logging

Page D was rebuilt with every stop logged. That gave 11 stops on v1.20 and
28 logged points in total. A read-only **rules audit** found 23 conflicts,
16 duplicate groups and 10 situational splits, which became ten user rulings
D1–D10:

- fill `<title>`;
- logo alt = wordmark;
- a policy decision counts as approval;
- placeholders for real blockers;
- a skipped heading level follows Figma;
- each copy difference is a `COPY-<item>` decision;
- spacing tolerance ±2 px;
- repeated literals become tokens;
- platform width comes from the platform.

A 50-item agent-host best-practices audit (32 pass, 17 partial, 1 fail)
tightened permissions: Figma writes and `.env` are denied, Python
permissions narrowed, reviewers lost web access.

### 15.3 v1.21: the rubric

- `guidelines/global/rubric.json`: 32 rows at v1.21, 35 today.
- `decide/resolve-question --by policy --rubric <id>` records
  `decidedBy: policy`.
- `decision-report` is presented at candidate-ready.
- Intake presets are stored with `set-intake`; `new-run --autonomous` starts
  the run.
- Lookup order: page decision > brand record (added in v1.25) > global
  decision > rubric > `POLICY-FALLBACK`. A fallback is flagged as uncovered.

Page D's autonomous rebuild passed all four QA checks on v1.21: 1 source,
1 run, 3 candidates, 2 repair rounds, 18.1 M tokens, no new user decisions,
one policy decision. _Caveat:_ the extractor reused the first build's edit
files (same node ids), so it was not a clean rebuild.

### 15.4 v1.22: QA verdict rule and the build split

- **Verdict rule (user).** A review FAILs if and only if it has a critical,
  high or medium finding or a failed checklist item. Low and info are
  advisory. `qa-record` and all four reviewer definitions enforce it.
- **Build split.** The builder had hit its 40-turn wall again (41 turns,
  7.8 M tokens). The user chose to split rather than raise the cap:
  page-builder writes the markup (`build-check --step markup`), then a new
  page-styler writes the CSS through a loop `style` action. This raised the
  roster to 11 agents. §16.6 and §17.4 show this split was the wrong
  direction.
- **v1.22.1.** Teammates are non-technical page builders, so owner routines
  (session index, plans) are gated to kit-owner sessions.

## 16. Phase 5 (12–27 Nov): one design rebuilt as a benchmark

### 16.1 Protocol

Page C was rebuilt from scratch after each kit window:

- a new page id each time and an intake-only preset, autonomous;
- isolation rules: no reading sibling rebuilds, no seeds;
- a stop log per run.

The first build (r1, interactive, before v1.0) had passed all four QA checks
on its second run: 4.9 h active, 39.5 M helper-agent tokens, $15.26.

### 16.2 The series

| Run    | Kit     | Main / build model | Outcome                                                                 | Src / runs / cands / attempts | Wall, user waits    | Tokens or cost                   | What it exposed → version                                                                                                                                                                                                                    |
| ------ | ------- | ------------------ | ----------------------------------------------------------------------- | ----------------------------- | ------------------- | -------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| r2     | v1.22.1 | Opus / frontmatter | NEEDS_REVIEW at cap (UI: missing bullets; tech: superscript wrapping ®) | 2/2/5/15                      | 2.4 h, 6            | agents 27.1 M; main 75.6 M; ~$35 | The new page-styler **never loaded** (invalid YAML frontmatter), so a general agent stood in; extraction dropped gradients and paddings and the source check passed → v1.23 FRONTMATTER gate, v1.24 XV-26/XV-28 and an asset `carrier` field |
| r3     | v1.24   | Opus               | cap (UI 2 medium, tech FAIL)                                            | 1/1/4/15                      | 1.4 h, 4            | 22.0 M                           | Source READY first try, c001 accepted with 0 attempts, still capped; 12 gaps → v1.25 (brand record, evidence lookup, XV-29/30, decided-width scoring, styler payload −22%)                                                                   |
| **r4** | v1.28   | Opus               | **all 4 QA PASS** (round 2), verifier READY                             | 2/2/3/–                       | 1.6 h, 2            | $21.38 (main $8.86)              | The only pass in the series. Its passing candidate held a hover colour at 1.88:1 that the reviewer did not flag                                                                                                                              |
| r5     | v1.28   | **Sonnet** main    | cap (a11y 1 medium, found in round 4: the same 1.88:1 hover)            | 1/1/4/9                       | 1.7 h, 1            | $13.94 (main $3.45)              | **Sonnet orchestration cost 61% less with equal judgement**; r4 vs r5 was reviewer variance, not model → v1.29 severity scale, state contrast                                                                                                |
| r6     | v1.29   | Sonnet             | cap (UI 2 medium)                                                       | 1/1/4/14                      | 1.5 h, 1            | 22.2 M                           | Each round found a new medium on the same dose box (the reviewer flip-flopped 270/290 px) → v1.30 node-id carry keys, BOX checklist items                                                                                                    |
| r7     | v1.30   | Sonnet             | cap (UI 3 medium, round 3)                                              | 2/1/4/12                      | 2.4 h, 2            | $16.84                           | **Isolation breach**: agents read the previous rebuild's files; the source was redone clean → v1.32 `isolation-audit`, a BOX pass over 4 px needs a stated cause                                                                             |
| r8     | v1.33   | Sonnet             | closed by user                                                          | 2/3/4/–                       | ~4 h, 4             | –                                | **Ratchet deadlock**: a brand link ruling was recorded after extraction, then ORC-030 blocked the decided colour correction → v1.34 ratchet re-base on decided moves (ORC-036), brand rulings before extraction                              |
| r9     | v1.34   | Opus→Sonnet        | cap (UI 1 medium: mobile hero +7 px, new in round 4)                    | 1/1/4/9                       | ~1.7 h, 1           | 20.2 M                           | QA got through four rounds; the reviewer still found a new box each round → v1.35                                                                                                                                                            |
| r10    | v1.35   | mixed              | cap, **cap raised 15→25 with user OK, still cap** (UI 7 medium)         | 1/2/8/25                      | 1 h 37 (+1 h 07), 2 | 57.0 M (97.1 M with run-004)     | The ratchet restored a doubled TOC edge twice; `decide --accept` closed groups with the defect in place → v1.36                                                                                                                              |

Real user waits fell from 6 (r2) to 1–2 once a brand record existed. The
waits that remained were intake, an expired Figma token, kit crashes needing
hand edits, and brand or contrast questions the rubric could not answer.

### 16.3 Windows v1.23–v1.35, in brief

Each window was planned by interview, built on one branch, and replayed on
every stored candidate before release.

- **v1.25** (13 Nov, first big batch, 27 commits):
  - a **brand record** layer in decision precedence (`brand-set`);
  - `evidence --node` lookup;
  - extraction gates XV-29 (authored box width) and XV-30 (states sheet vs
    drawn colour);
  - an XHTML Strict element allowlist;
  - decided platform width scored against the best of frame, scaled and
    cropped references;
  - build-reported spec gaps become QA checklist items.
- **v1.27** (16 Nov): a source analysis found **13 state-machine defects**.
  For example, a raw `transition COMPLETED` skipped every release gate, a
  candidate result could be recorded twice, and a closed guard could reopen.
  All were fixed. A proposed "safeguard QA round" was tested first by
  read-only replay: 0 of 20 stored rounds stalled, so it was dropped.
  Experiments are tagged (`--purpose test`) so they never become baselines.
- **v1.28** (17 Nov): owner gate (§18.1), `kit.py setup` for teammates,
  provenance markers.
- **v1.29** (19 Nov): the user's **severity scale**:
  - medium = more than 4 px, a visible misalignment, or a wrong colour or
    order;
  - low = 3–4 px, a missing font, or a platform-width cause;
  - info = 2 px or less, or decided.

  A reviewer must give a reason to change severity on unchanged pixels. Two
  more rulings: state colours follow the rest-state waiver order, and in-list
  breaks are kept only before sub-item markers (A./1./(1)/①/・/※).

- **v1.30**: QA stability across rounds (carry keys with node ids, UI px
  checked against node evidence ±1 px).
- **v1.33** (23 Nov): dashboard look and speed. Idle CPU 70%→0%, tree API
  112→41 ms, images tab 7,080→1,504 kB.
- **v1.35** (27 Nov, five-round planning interview):
  - the **interview-before-change rule** became a project invariant;
  - one image per desktop/mobile figure pair (307 stored pairs analysed);
  - stricter gates replayed on 131 stored candidates (18 figure flips
    PASS→FAIL, all real);
  - drift blast radius by import (222→29 caller links).

  1,330 tests.

### 16.4 Where the remaining gap is (27–30 Nov)

r10's candidates and the best of r4–r9 were re-measured on the common truth:

| Build    | Aligned desktop mean/p90 % | Aligned mobile mean/p90 % |
| -------- | -------------------------- | ------------------------- |
| r4 c002  | 0.80 / 1.00                | 1.80 / 3.80               |
| r5 c004  | 0.79 / 1.16                | 1.63 / 2.91               |
| r8 c001  | 0.70 / 0.80                | 2.70 / 2.90               |
| r10 c004 | 0.77 / 0.80                | 2.70 / 2.40               |

**Desktop is level across every build (0.70–0.86). The whole spread is
mobile.** Three findings on the measures themselves:

- r5's apparent mobile lead came from **cancelling errors**: five figures
  +6 px and the flow figure −60 px.
- All 8 r10 candidates score **92.0/100** on the diagnostic scorer, which
  therefore cannot separate them. Sizing floors at zero from 1,085
  width-mismatch findings, all of them the 960/980 platform inset.
- A new **summed height error** (D3, Σ|container height Δ|) was added to
  stop cancelling errors from hiding. It turned out to depend on where a
  build closes a section wrapper: 70–115 px swings from one TOP-button
  placement.

### 16.5 Single-agent baselines (30 Nov)

**Question.** Does the split into specialised subagents earn its cost?
Published guidance on agent architecture recommends starting from a
single-agent baseline and folding one subagent at a time, keeping it only
when the folded version scores worse.

**Method.** Two fresh sessions ran the whole kit with no skill and no
subagent tools, one on Opus and one on Sonnet, against Page C on v1.35,
self-reviewed. Afterwards, fresh read-only reviewers checked each final
candidate (8 Sonnet reviewers, 0.71 M tokens).

| Build           | Wall   | Tokens                           | Desktop       | Mobile        | Self QA  | Fresh QA                        |
| --------------- | ------ | -------------------------------- | ------------- | ------------- | -------- | ------------------------------- |
| r10 (58 spawns) | 1 h 37 | 57.0 M (main 36.6 + agents 20.4) | 0.77/0.80     | 2.70/2.40     | –        | UI FAIL 7 medium                |
| sa-opus         | 1 h 14 | 49.8 M, 177 calls, 156 k output  | **0.72/0.77** | **1.52/1.80** | all PASS | **UI FAIL (2 medium)**          |
| sa-sonnet       | 59 min | 64.2 M, 197 calls, 219 k output  | 0.82/0.64     | 1.68/2.34     | UI FAIL  | UI FAIL 10 medium + tech FAIL 1 |

Findings:

1. **One agent can run the kit.** Both sessions reached a terminal state with
   no user input and no context compaction. sa-opus beat the multi-agent run
   on mobile fidelity, tokens and time.
2. **Self-review is weak.** A fresh UI reviewer failed what sa-opus's own QA
   passed.
3. **The friction was documentation.** About 20 missing-doc points (the
   how-to lived in skill references), 9 kit bugs and 5 rules that assume a
   separate agent.
4. **Opus vs Sonnet as a single agent.** Opus used 23% fewer tokens and one
   repair round, against three. Sonnet lost rounds to process slips:
   - editing before `attempt-start`;
   - a missing `--closes`;
   - opening reviewer handoffs early;
   - a descendant-selector regression that took mobile p90 from 2.39 to
     5.29.

   By eye, the user judged Sonnet better on the hero, TOC and citations, and
   Opus better on the flow figure and in CSS cleanliness.

5. Figure and flow-list height deltas were **identical** across r10, sa-opus
   and sa-sonnet. They come from the kit and the design, not from the build
   shape.

### 16.6 Where the tokens go (1 Dec)

An audit of 1,179 usage events and 113 agent traces (22 Oct – 30 Nov) gave
these r10 shares:

| Context      | Tokens | Share   | Detail                                                                                          |
| ------------ | ------ | ------- | ----------------------------------------------------------------------------------------------- |
| Build        | 12.2 M | **47%** | builder ×2, styler ×1, CSS fixer **×17 at ~280 k each** (reloading the same context), repair ×1 |
| Verification | 11.7 M | 45%     |                                                                                                 |
| Extraction   | 2.1 M  | 8%      |                                                                                                 |

Two chain rates: a builder→styler chain in 90% of styler traces, a
fixer→repair chain in 62% of fixer traces. There is **no direct measure of
context lost per handoff**, only anecdotes. In r12 a fixer declined the
right fix without the styler's reasoning. In Page A′ a handoff omitted the
previous attempt's restore.

**Verdict (agreed with the user).** Merge builder, styler, CSS fixer and
repair builder into one resumed build agent. Keep the extractor separate:
raw Figma is never needed downstream. Keep the four reviewers, the release
verifier and the drift reviewer fresh. Agents are grouped by shared context,
not by task.

**v1.36** (1 Dec, 1,377 passed / 4 xfailed in 19 min) shipped:

- a stacked-border check;
- `decide --apply/--retires` so a user ruling re-bases the ratchet;
- an attempt budget in which no-change attempts are free;
- decided-cause px re-base;
- platform and global rule ids accepted as QA causes;
- a plain `.cst-page img` reset with sized icon rules at specificity (0,2,0);
- written build steps;
- `new-run --build-model sonnet|opus|haiku`, so Sonnet can build under an
  Opus main session without editing agent files.

Four parallel Sonnet agents in manual git worktrees built items H–L. The
host's automatic worktree isolation failed on a four-way race.

## 17. Phase 6 (1–3 Dec): why the same defects repeat

### 17.1 Three proof runs on v1.36

| Run                                | Setup                              | Outcome                                                                                                                                                                                                                  | Cost                                                                      |
| ---------------------------------- | ---------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------- |
| r11 (Page C)                       | Opus main, Opus builder and styler | cap after 16 attempts; UI FAIL on 1 medium (a list bullet glyph whose fix a double `loop-run` skipped)                                                                                                                   | ~4.1 h, 5 waits, 95.4 M (main 55.7 + agents 39.8)                         |
| r12 (Page C)                       | Opus main, `--build-model sonnet`  | cap after 9 attempts; UI FAIL only on list-flow items the rubric later accepted, but **no re-QA path** once decisions cover every medium                                                                                 | ~1.6 h, 2 waits, 27.9 M agent tokens (build agents 6.6 M vs r11's 10.5 M) |
| A′ (Page A, 537 items, 4 variants) | Opus, v1.36                        | **never accepted a candidate**: 20 attempts opened, 15 counted (9 kept, 3 floor-rejected, 5 no-change, 3 decided); QA never ran; blocker: no encoding of a bold full-width bracket run passes the Channel A static check | ~3.6 h, 7 waits, 54.0 M + main 91.2 M over 393 turns                      |

On the series' own score r12 was worse than r11 (4.40 vs 3.54/3.63). **The
user judged r12 visually better.** The extractor's normalisation pass hit its
50-turn limit in all three runs, and the builder hit 40 turns on A′. All
were resumed.

### 17.2 The repeat-issues investigation (2 Dec)

**Question.** Why do the same defects recur across eleven builds, and why
does the loop not fix them?

**Method.** A ledger of the final and first candidates of r4–r12, sa-opus and
sa-sonnet; the attempt traces; the kit's inputs (brief, spec, generated CSS,
checks). Each defect was then checked against the agency-delivered page.

| Defect                   | What the delivered page does              | Builds that match                                    | Builds that miss                                                                                                       | Class                           |
| ------------------------ | ----------------------------------------- | ---------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------- | ------------------------------- |
| Hero wave anchor         | `bottom:0; width:100%`, hero `min-height` | sa-sonnet; r12 and r5 (desktop)                      | r4, r6–r11, sa-opus: `top:231px; width:900px` (mobile `top:168.07px`). **The offsets match to 2 decimals in 8 builds** | Styler judgement on a kit input |
| TOC rounded corners      | `overflow:hidden` on the rounded parent   | r4, r5, r7, r12 (first styler pass; never by repair) | 7 others                                                                                                               | Judgement, and no check sees it |
| TOC +4.8 px height       | border, uncompensated                     | –                                                    | all: Figma's INSIDE stroke generated as an outside border                                                              | Kit (generator)                 |
| Figure heading alignment | left, no `max-width`                      | all but r11                                          | r11 centred a generated `max-width:868px`                                                                              | Judgement on a kit input        |
| Dose columns             | grid `35px 200px auto` (fixed labels)     | r12 (`auto auto 1fr` + subgrid)                      | all others pinned to node px (39/203, 38.7/203, 32/196…)                                                               | Judgement                       |
| Link colour, focus ring  | the drawn colour; a 1 px ring             | partly                                               | all followed the brand record and the kit focus rule                                                                   | Kit decision, not a build error |

**Answer.** The kit hands every build the same Figma pixel facts and rewards
copying them, in three ways:

1. **Instruction.** The styler rule said to use absolute x/y and node widths
   and "never invent a width the spec gives".
2. **Generation.** The component generator turned frame widths into
   `max-width: 868px` (the node width at the 980 frame).
3. **Checks.** style-check and geometry-check test candidates against those
   px. On r11's first candidate geometry-check raised 95 advisory width
   findings, 43 of them just the 960/980 platform delta. In r12, attempts
   #1 and #3 put the 868 px back because style-check asked for it, and the
   score kept it.

Figma's intent signals were not read anywhere in the kit:

- REST returns FIXED/HUG/FILL sizing on every frame;
- constraints;
- INSIDE strokes;
- rounded clipping.

Nothing in the canonical reader, the scaffold, the generator or the
controller used them.

The builds that looked right got there **by model judgement against the
brief**. The defects no check measured (corner bleed, anchor) never became
loop targets: no UI review in any build mentioned the corners. Where the
loop did see one (the TOC height in r9–r12), the floor, the ratchet or the
fixer's rules rejected the right fix:

- r11 #10 was rejected because mobile p90 went from 2.59 to 3.11;
- in r10 a +0.11 change lost to the 0.10 keep rule.

| Cause                                                            | Builds |
| ---------------------------------------------------------------- | ------ |
| A1 frame px treated as the spec                                  | 11/11  |
| A2 Figma intent not extracted (constraints, INSIDE stroke, clip) | 11/11  |
| A3 brand rulings differ from the delivered page                  | 8/11   |
| C1 defects no check measures never become loop targets           | 11/11  |
| C2 ratchet, floor or fixer rejects the visually right fix        | r9–r12 |

**The designer's data is not fully honest either:**

- the figure heading is FIXED 868 = parent 900 − 2 × 16 padding, which is
  _fill_ in practice;
- every constraint in the file is the default TOP/LEFT;
- the wave touches the hero's bottom on desktop (y + h = 341 in a 340 hero)
  yet carries TOP.

Sizing modes alone are not enough; the geometry relations must be read too.

### 17.3 Validation on a second design (2 Dec)

The user gave eight visual pointers on A′. Seven were confirmed and one
partly; each traced to a generic mechanism:

| #   | Pointer                                                    | Mechanism                                                                                                       | On Page C too?          |
| --- | ---------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------- | ----------------------- |
| 1   | Tab-bar wrapper border + inset                             | FIXED 958 + INSIDE 1 px stroke generated as `border; max-width; padding`                                        | yes (TOC)               |
| 2   | Table text glued to the cell border                        | padding sits on a parent frame no class owns (**N1**)                                                           | no                      |
| 3   | Mobile dropdown open state unstyled                        | mobile Figma draws only the closed label; no check renders the open state                                       | yes (unmeasured class)  |
| 4   | Heading gradient badge missing                             | INSIDE stroke, left 14 px, gradient; generator drops per-side and gradient strokes; the fix was floor-rejected  | yes (INSIDE stroke)     |
| 5   | Index links in brand colour, should be black               | brand link default applied over the drawn colour                                                                | yes: **now two brands** |
| 6   | Heading gap                                                | partly: gaps match Figma; the merged look is N1 + #7                                                            | –                       |
| 7   | Table cells without borders                                | one class over cells with different stroke sides (**N2**)                                                       | no                      |
| 8   | Mobile index headings at half width (345 of 470 at 500 px) | CSS-fixer attempts 15/16, **asked by style-check `maxWidth 345`, kept by score 63.61→62.61**, on a FILL element | yes (C2 + A1)           |

A1, A2, A3, C1 and C2 hold on two designs. N1 and N2 have one design each.
Under the standing rule they stay out of the kit until a second design shows
them.

**Standing rule (user, 2 Dec).** Every finding is normalised to a
design-independent mechanism before it becomes a metric, check, classifier
rule or generator change. It must hold on at least two designs and carry no
page literals. Delivered pages are evidence, not spec.

### 17.4 What testing showed about beliefs

| Belief                                 | What testing showed                                                                                                                                                                                                                                                          | Position now                                                                                                                      |
| -------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------- |
| The biggest model gives the best page  | Opus follows instructions exactly, which is also its weakness: it applied the px rule even when it made the page worse (8 of 9 Opus builds copied the wave). The Sonnet styler departed from the brief toward flow layout and looked better with a lower px score (2 builds) | Model size is secondary to the brief. **Sonnet is the build model** (user, 2 Dec), with written build steps for its process slips |
| Copying Figma px reproduces the design | Design tool and browser are different environments; the same number does not mean the same thing. Layout needs relationships: what an element is attached to, how it fills                                                                                                   | Exact values for the look; relationships for layout (§20)                                                                         |
| More specialised agents work better    | Every handover loses context; reloading cost 47% of build-context tokens in r10; one agent ran the kit at lower cost                                                                                                                                                         | One resumed build agent; reviewers stay fresh and separate                                                                        |

### 17.5 Element-level evaluation against delivered pages (2–3 Dec)

**Goal.** A metric that catches the defects a person sees and stays silent on
valid differences between Figma and browser (960 vs 980/988, platform CSS,
font substitution). It is proven on at least two designs and contains no
page text.

**Pairs.** Ten built-vs-delivered pairs:

- Page C's r12 c002 and r11 c004 against Page C's delivery;
- A′ c001 against Page A's delivery;
- eight more for generalisation and false alarms: A, Page C on Channel B,
  B, F on Channel B, D, I, H and E.

Page G has no delivery and is held back as the fresh design for the final
proof. Paired elements at 1280 px:

| Pair     | Paired / total         |
| -------- | ---------------------- |
| C        | 102/108                |
| A′ tab 1 | 200/232                |
| A′ tab 2 | 166/182                |
| D        | 158/244                |
| E        | 363/475                |
| F        | 110/321 (pairs poorly) |

**A1, capture and match.**

- Each page is rendered at 375/500/768/960/1280, with every tab and toggle
  driven (radio, checkbox, `aria-expanded`, `details`, `:target`) and hover
  and focus at 375 and 1280.
- Per element the capture records the box and its parent's box, computed
  style and authored rule.
- Roles come only from tags, ARIA and paint. Sections are matched by
  heading text, then elements by text and role.
- Generic capture fixes:
  - wait for decoded images and a stable height;
  - collect at the screenshot viewport (a tab click had collapsed 130 px);
  - alt text never pairs with visible text;
  - a TOC link never pairs with a heading;
  - the moved pass stays in one role family.

**A2, diffs and judges.**

- Rows by kind: look, relation, responsive, state, structure. Section crops
  at 375 and 1280.
- Two Sonnet judges, one per design, gave each row a verdict: defect,
  valid, delivered-choice, ruling, noise or matcher error. The main session
  corrected 3 calls.
- Results:
  - the diff data held 13 of 14 known defects;
  - new defects surfaced: a list marker with no gap, a TOP button without
    hover, a PDF icon outside its link, a centred caption, a gradient that
    fades under white text at 375, mobile type sizes kept from desktop;
  - noise came from one visual result drawn by different elements: border
    sides, padding, insets, fill-parent without intent, tag differences.

**A3, ten metrics.** All are design-agnostic: they compare roles,
relationships and page pixels. Definitions are in Appendix F.

**Results.**

- **Catch test: 20/20 known defects.** That covers Page C r12 (4) and r11
  (5), the eight A′ pointers plus one, and pointer 7 at both widths. The one
  valid difference (r12 clips its TOC corners where the delivery does not)
  stays clean.
- **Ranking.** Flags collapsed by (metric, section, role, delivered value,
  built value). r12 c002 has **14 issues**, r11 c004 has **21**, matching
  the user's eye. Raw flags tie at 42, and distinct elements rank the wrong
  way (43 vs 32), so the grouping is required.
- **False alarms** on the eight other pairs, reviewed by parallel Sonnet
  judges on side-by-side crops (delivered | built, element outlined):
  real-plus-valid rose from **21% to 33% to 36%** over three rounds, and
  issues fell from 481 to 195. Round 3 precision per metric: M10 60%, M4
  51%, M9 50%, M6 33%, M7 33%, M1 8%, M5 0%.
- **Idioms.** The delivered pages size boxes by fill, flex and grid, with
  fixed px only on items. They never cap a column with `max-width` px and
  never centre with `margin:auto`. Built pages do both.

  | Idiom               | Delivered | Built |
  | ------------------- | --------- | ----- |
  | `flex:1`            | 104       | 74    |
  | grid `fr`           | 27        | 10    |
  | native list markers | 54        | 122   |

**Gating set (ruling R1).**

- Loop-ready: M2 corner bleed, M3 anchor, M6 marker, M7 state, M10 type
  step, M4 narrower.
- Report-only until their precision is shown: M1 edges, M5 inset, M4
  offset, M9 contrast.
- The px score becomes a tie-breaker.

_Caution:_ M2, M3 and M7 rest mainly on the catch test and reasoning. Round 3
sampled few or none of their flags.

## 18. Cross-cutting threads

### 18.1 Governance: a kit that page runs cannot change

```mermaid
flowchart LR
    P["Page run finds a gap"] --> W["Page-level workaround<br/>(decision, deviation,<br/>override, spec correction)"]
    P --> KR["kit-request<br/>(evidence)"]
    KR --> M["Owner opens maintenance<br/>--plan file#heading<br/>(owner key, signed record)"]
    M --> B["Batch on one branch<br/>synthetic tests + 1 real source<br/>+ every stored source no worse"]
    B --> G["Gate: full suite, validate-kit,<br/>benchmark, drift + drift reviewer"]
    G --> R["kit-release (owner)<br/>new approved fingerprint<br/>plan archived, zip"]
    R --> L["Lock: page commands refuse<br/>a kit matching no approved version"]
```

_Figure 8. Governance since v1.0._

| Date   | Version | Mechanism                                                                                                                                                                                                                                                                                                                                                         |
| ------ | ------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 29 Oct | v1.0    | Fingerprint over an explicit allowlist of kit paths (145 files then, 181 at v1.36); `kit-versions.json` of approved versions; page commands refuse an unapproved kit; `kitVersion` stamped on every source and run; `kit-request` trail. Bar for a kit change: a generic bug, or a gap seen on two or more designs                                                |
| 29 Oct | v1.1    | **Drift check.** Layer 1 `kit.py drift` runs: validate-kit, rule duplicates, a threshold test, the benchmark, rule diff, gate-weakening signals, a scan for page literals, doc/code drift, blast radius, a per-role payload ratchet (+5%), and an XV sweep of every source. Layer 2 is a read-only `kit-drift-reviewer` agent. `kit-release` refuses without both |
| 10 Nov | v1.15   | Opening maintenance requires citing a plan heading; drift copies the plan text; `plan-drift` reviewer kind                                                                                                                                                                                                                                                        |
| 12 Nov | –       | One version, one branch per window; releases manual                                                                                                                                                                                                                                                                                                               |
| 16 Nov | v1.27   | Terminal states reachable only through release, needs-review or fail                                                                                                                                                                                                                                                                                              |
| 17 Nov | v1.28   | **Owner key** (salted hash inside the fingerprint; HMAC-signed maintenance record); `kit-maintenance`, `kit-release`, `drift-record` and closing requests are owner-only. Threat model (user): not malicious users, but teammates' AI assistants editing the kit. Provenance: licence, signed markers, trap constants                                             |
| 24 Nov | v1.34   | `kit-release` archives the cited plan                                                                                                                                                                                                                                                                                                                             |
| 25 Nov | v1.35   | **Interview before change**: the main session explains the doubt, then asks with 2–4 options, in rounds, before any requested change. Autonomous page loops are excluded                                                                                                                                                                                          |

The release gate has been stable since v1.1. Suite time grew from 7 min at
v1.0 to 19 min at v1.36.

### 18.2 Agents and model routing

| Date            | Change                                                                                                                                                     |
| --------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 15 Oct          | Routing rule: small models for near-deterministic roles, mid models for bounded edits, the main model orchestrates                                         |
| 29 Oct          | +kit-drift-reviewer (10 agents)                                                                                                                            |
| 11 Nov          | +page-styler (11 agents); build split markup → CSS                                                                                                         |
| 17 Nov          | Release gate run by a small-model agent; r5 shows a Sonnet main session at 39% of Opus main cost                                                           |
| 30 Nov          | Single-agent baselines; independent kit work by parallel Sonnet agents in manual worktrees                                                                 |
| 1 Dec           | `new-run --build-model` override                                                                                                                           |
| 2 Dec           | **Sonnet is the build model** (user); Opus not needed for building                                                                                         |
| v1.37 (planned) | Builder + styler + CSS fixer + repair builder → one resumed Sonnet build agent; extractor separate; 4 reviewers, release verifier and drift reviewer fresh |

Current frontmatter tiers:

- Haiku: accessibility reviewer, technical reviewer, release verifier;
- Sonnet: content reviewer, UI reviewer, CSS fixer, repair builder,
  extractor, drift reviewer;
- Opus: page builder, page styler.

Turn caps are 25–50. Supporting mechanisms:

- generated and saved handoffs with a write guard (27 Oct);
- the kit writes the spec, agents write only edits (v1.5);
- read-only Figma access and a tool allowlist;
- reviewers without web access (v1.21);
- handoff read scope plus `isolation-audit` (v1.32);
- one fixer handoff per attempt (v1.34).

### 18.3 Autonomy and decision precedence

**Precedence.** Page decision > brand record > global decision > autonomous
rubric. Rubric-covered questions are decided as `decidedBy: policy`. A real
blocker gets a placeholder and the run continues. `decision-report` is shown
at candidate-ready, and release still needs explicit approval.

**Scale.** A′'s decision report alone held 74 policy decisions, 0 uncovered,
2 brand rulings, 4 designer questions and 5 placeholders.

**What still stops a run.**

- Intake.
- Expired tokens: `doctor` reported "configured" for an expired token.
- Kit crashes that need hand edits.
- Plan-review caps that count different kinds of revision alike.
- Questions the rubric cannot decide: neutral-grey contrast, brand-record
  conflicts.

**Why runs hit the cap.**

- The ratchet or floor rejects the right fix.
- Skips burn attempts: in r10, 8 of 15 attempts were skips.
- QA exposes a new medium each round.
- There is no re-QA path once decisions cover every medium.
- Height shifts with a decided cause count as drift.

**Orchestrator slips that cost attempts.**

- A blanket `decide --accept`.
- A double `loop-run`.
- CRLF in decision targets.
- A missing `--closes`.
- Severity steering inside an agent prompt.

### 18.4 QA

- **Verdict.** Derived from findings (v1.22), then a severity scale with a
  reason required for cross-round changes (v1.29).
- **Stability.** Carry keys with node ids and px checked against node
  evidence (v1.30). A BOX pass over 4 px needs a cause (v1.32).
- **Causes.** Platform and global rule ids are accepted as causes (v1.36).
- **Reviewer variance is real and unquantified.** r4 passed a defect that
  failed r5. Fresh reviewers caught what self-review passed. Defects no check
  measures escaped fresh and self review alike.
- **Fresh review is necessary, not sufficient.** It needs an independent
  truth and measured relations, which is §17.5's job.

### 18.5 Extraction

- **Backends.** Canonical evidence with MCP and REST adapters; REST is the
  default (28 Oct).
- **Paint fixes.** REST v2 composited paints; v3 (v1.8.2) keeps a
  variable-bound paint's rendered colour.
- **Normalisation.** Drafts (28–29 Oct) and `draft-apply` (v1.5).
- **New validator gates.** XV-26 and XV-27 (29 Oct), XV-28 (v1.24), XV-29
  and XV-30 (v1.25).
- **Parity.** Every batch carries a parity proof (§12.4).
- **Planned.** The value classifier (§20), with its own parity commit.

### 18.6 Telemetry, dashboard, distribution

- **Telemetry.** Orchestrator-run `usage-sync`, because the organisation
  blocks hooks. The page `timeline.jsonl` ledger (v1.8) and `run-report`.
- **Dashboard.** Timeline & cost and Decisions tabs (v1.8), an at-a-glance
  view (v1.15), test badges (v1.27), declutter and speed (v1.33),
  best-candidate cards (v1.34). By ruling it shows no money figures.
- **Distribution.** Version-named zips (v1.2), `kit.py setup [--check]`
  (v1.28), a `/setup` command (v1.34), `ONBOARDING.md` (v1.35). Teammates
  only build pages.

### 18.7 Footprint

|                                     | 23 Oct (Part I)        | 3 Dec                                                      |
| ----------------------------------- | ---------------------- | ---------------------------------------------------------- |
| Commits                             | 169 (174 by `git log`) | 574                                                        |
| Approved kit versions               | –                      | 46 (v1.0–v1.36 with point releases; v1.31 skipped)         |
| Python under `scripts/`             | 15.6 k lines           | 35.5 k lines (92 files; `kit.py` 4.1 k)                    |
| JSON schemas                        | 9                      | 12                                                         |
| Agents / skills / commands          | 9 / – / –              | 11 / 3 / 2                                                 |
| Tagged guideline rules              | 259                    | 287 (+35 rubric rows, 2 global decisions)                  |
| Tests collected                     | 413                    | 1,381 (1,377 passed + 4 xfailed)                           |
| Suite time (parallel)               | –                      | 19 min                                                     |
| Pages / sources / runs / candidates | 6 pages                | 29 / 67 / 74 / 158                                         |
| Releases                            | –                      | 9, all before 7 Oct; since then the user releases manually |

```mermaid
xychart-beta
    title "Tests passing at each kit release"
    x-axis ["v1.0", "v1.5", "v1.8", "v1.11", "v1.15", "v1.20", "v1.22", "v1.25", "v1.28", "v1.30", "v1.33", "v1.35", "v1.36"]
    y-axis "Tests" 0 --> 1400
    line [555, 612, 692, 763, 832, 881, 945, 1002, 1098, 1166, 1237, 1330, 1377]
```

_Figure 9. Every kit change shipped with synthetic tests. Peak activity was 39
commits on one day (16 Nov)._

## 19. Part I's claims, revised

| Part I claim                                                                    | Evidence since                                                                                                                                                                                                                                                                                                         | Position on 3 Dec                                                                                                                                            |
| ------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| Agents propose; scripts accept (§3.1)                                           | The control structure held: lock, guards, isolation, ratchet and floor all worked as designed. But scripts encoded the wrong acceptance function in places (frame px) and were blind to whole classes: corner clip, anchor, open state, per-side cell borders. Kept-by-score attempts _forced_ frame px on two designs | **Keep the structure; change what is accepted.** Acceptance must be relational and intent-based. Deterministic does not mean correct                         |
| Gates + ratchet + fix ladder made output reliable (§5, §10)                     | On Page C, 1 of 11 autonomous rebuilds passed all QA; 9 hit the cap; 1 was closed. A′ never accepted a candidate. The ratchet rejected the visually right fix in r9–r12 and deadlocked a decided colour move (r8)                                                                                                      | Reliable on **content, accessibility and technical** QA. **Not on layout fidelity**: the loop fixes small px and colour items and cannot find intent defects |
| Large jumps came from gate changes (§6.2)                                       | Still true, and in both directions. Gates that measure frame px pulled builds toward the frame                                                                                                                                                                                                                         | A gate must measure the right target before it raises quality                                                                                                |
| Aligned visual metric + diagnostic score measure quality (§5.4, §6.2)           | r12 scored worse and looked better; r5 led through cancelling errors; all 8 r10 candidates scored 92.0; the human delivery scored 44.7 against the kit's 88.5; own scores don't compare across kit versions                                                                                                            | The px score becomes a **tie-breaker**. Primary: element-level issue count against delivered pages + fresh reviewers + the user's visual review              |
| Copy Figma values exactly; fixed sizes become `min-*` (§5.4)                    | `top:231`, `max-width:868px` and node column widths made pages worse. Designer data is often FIXED where it means fill, and default TOP where it means bottom                                                                                                                                                          | Exact for the look, relationships for layout, frame leftovers dropped, unclear values to policy (§20)                                                        |
| Nine role-scoped agents, bounded handoffs (§4.2)                                | 47% of r10's build tokens reloaded the same context; one agent matched or beat 58 spawns; handoffs lost reasoning                                                                                                                                                                                                      | Group by shared context: one resumed build agent; keep verification fresh                                                                                    |
| High tier for the builder (§4.2)                                                | The larger model is more literal: it repeated the px brief in 8/9 builds. Sonnet looked better; Sonnet main cost 61% less at equal outcome                                                                                                                                                                             | Sonnet builds and the brief decides quality. Orchestration on Sonnet is still untested                                                                       |
| Reviewers miss what scripts measure trivially, so move checks to scripts (§5.7) | Confirmed, and extended: reviewers anchor on the kit's own artefacts. 9 of 18 real external findings were seen but rated advisory                                                                                                                                                                                      | Independent truth (delivered pages, measured relations) plus fresh reviewers                                                                                 |
| Fix generically (§3.6)                                                          | Held up best of all: 26/28, 44/44, 48/48 parity proofs; the two-design bar kept N1, N2 and anchors out until proven                                                                                                                                                                                                    | Strengthened: the standing rule now covers metrics, checks and the classifier                                                                                |
| Humans own decisions and release (§3.7)                                         | The rubric took over most decisions; waits per run fell to 1–2 but rose to 5–7 on new designs                                                                                                                                                                                                                          | Human release stays. Target: no waits beyond intake                                                                                                          |

## 20. The value classifier (planned, v1.37 C1)

### 20.1 Idea

Classify every Figma value with plain kit rules **before any model sees
it**. The brief then carries _intents_ instead of raw frame geometry:

```text
before:  .hero__waves   x 0  y 231  w 900  h 110
after:   .hero__waves   anchor bottom; width fill   (evidence: y+h = parent h)
```

A literal model then follows the right thing. The checks change with it,
or the loop would pull builds back to px.

### 20.2 Four kinds (ruling R2, 3 Dec)

| Kind                      | Examples                                                                                                 | Built as                                                          |
| ------------------------- | -------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------- |
| 1. Look (visual identity) | colour, type, radius, stroke width, icon/badge size, image ratio, padding/gap inside a component         | exact, as tokens                                                  |
| 2. Relationship           | size = parent content box; edge touches parent edge; centred; equal siblings                             | the relationship: `100%`/`auto`, `bottom:0`, `margin:auto`, `1fr` |
| 3. Frame leftover         | values that exist only because the frame is 980/375 wide or text wrapped there (900 vs 880, 868, 39/203) | dropped; kept as evidence only                                    |
| 4. Unclear                | an element 48 px above the bottom, behind another box                                                    | rubric policy decides; recorded in the decision report            |

### 20.3 Rules

```mermaid
flowchart TB
    V["Figma value<br/>(sizing mode, constraint,<br/>box vs parent)"] --> L{"Look property?<br/>colour, type, radius,<br/>stroke, icon size, inner gap"}
    L -- yes --> K1["Kind 1: exact token"]
    L -- no --> S{"Sizing"}
    S -- "FILL, or FIXED = parent inner width" --> F["fill (100% / 1fr / flex:1)"]
    S -- HUG --> A["auto"]
    S -- "FIXED narrower" --> N["px on desktop,<br/>100% on mobile"]
    V --> E{"Edge within 2 px<br/>of parent edge?"}
    E -- yes --> AN["anchor to that edge"]
    E -- "conflicts with constraint" --> P["Kind 4: rubric policy"]
    F --> B["Brief: intents + px as evidence"]
    A --> B
    N --> B
    AN --> B
    K1 --> B
    P --> B
```

_Figure 10. Classifier rules R2/R5._

- FILL, or FIXED equal to the parent's inner width → **fill**.
- HUG → **auto**.
- Edge contact within 2 px → **anchor** to that edge, even when Figma
  carries the default TOP.
- FIXED narrower than the parent → px on desktop, 100% on mobile. Short
  fixed labels are real FIXED, like the delivered dose columns.
- A Figma constraint that disagrees with contact → rubric policy (R5).

### 20.4 Dry run (no model), Page A′

Children of vertical auto-layout parents, by variant:

| Variant           | FIXED = parent inner width (leftover → fill) | FIXED narrower (keep or ask) | FILL | HUG | ABSOLUTE |
| ----------------- | -------------------------------------------- | ---------------------------- | ---- | --- | -------- |
| desktop 988       | 69                                           | 15                           | 200  | 71  | 21       |
| desktop tab 2 988 | 29                                           | 18                           | 278  | 119 | 8        |
| mobile 375        | 71                                           | 6                            | 211  | 51  | 16       |
| mobile tab 2 377  | 61                                           | 37                           | 241  | 66  | 3        |

The leftovers include every width behind pointers 1, 3 and 8: the tab-bar
wrapper 958, mobile link 345, index headings 347. The delivered page agrees
with the split. It keeps narrower FIXED values on desktop (a 568 px
subheading, evidence columns 97/109/226) and goes 100% on mobile.

Status: counts only, on one design. The comparison on Page C and a second
design against their deliveries (wave, TOC, figure heading, dose table, tab
bar, index headings) is the C1 proof. It has not run.

### 20.5 What changes around it (rulings R3, R6)

- **Pixel diff only in exact-match regions**: logos, images, legal text,
  colour and type samples. Elsewhere, relationship checks plus **stress
  renders** at the frame width, 960, 1280, 320 and 200% text. A copied
  `top:231` fails these; `bottom:0` passes.
- style-check and geometry-check compare **intents**, not frame px.
  style-check accepts a fluid value that renders the same at the frame width.
- **Generate rounded clip and INSIDE strokes.**
  - Clip when a filled child touches a rounded corner.
  - INSIDE strokes must not grow the box: use an inset shadow or reduced
    padding.
  - Per-side and gradient strokes are generated.
  - M2 checks the clip.
- **No frame px** as `max-width` or pinned grid columns.

### 20.6 Prior art

None of these solves this kit's case: a classifier _before_ the model plus
checks that change with it.

- Prototype2Code: flexbox first, absolute positioning only where needed,
  design linting.
- LaTCoder: absolute vs flowing assembly decided per block.
- LayoutCoder: layout parsing before code fusion.
- Constraint-to-CSS guides from the design-to-code community, including the
  advice to ask the designer when a constraint is ambiguous.
- Benchmarks and tools that go past pixel diffs: TaoD2C-Bench, uiMatch, and
  discussions of anti-aliasing in visual regression.

## 21. The next version (v1.37, planned 3 Dec, not started)

### 21.1 Target architecture

```mermaid
flowchart TB
    F["Figma raw<br/>(REST / MCP)"] --> X["Extractor<br/>(separate agent)"]
    X --> VC["VALUE CLASSIFIER<br/>(plain kit rules)"]
    VC --> BR["Brief: exact look values<br/>+ layout intents<br/>(fill / anchor / order / inset)"]
    BR --> BA["ONE build agent (Sonnet), resumed per task:<br/>markup → CSS → fix → repair<br/>written build steps"]
    BA --> CK["Checks: static, look values,<br/>RELATIONSHIP checks,<br/>STRESS renders, STATE renders"]
    CK --> LP{"Loop: ratchet on the<br/>new metric (px = tie-break)"}
    LP -- "fix" --> BA
    LP -- "accepted" --> RV["Fresh separate reviewers<br/>(content, UI, a11y, technical)"]
    RV --> U["User: visual review,<br/>manual release"]
    EV["Owner eval: element-level<br/>built vs delivered, ≥ 2 designs,<br/>every kit change"] -.-> CK
```

_Figure 11. Target architecture. The control structure of Part I stays: the
controller still owns state and scripts still accept._

### 21.2 Rulings (A4 interview, 3 Dec)

| Ruling | Content                                                                                                                                                                                                                                                   |
| ------ | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| R1     | The metric has two uses: (a) the owner's eval tool, built vs delivered, run for every kit change; (b) in-run checks against Figma intents, since no delivered page exists during a run. The loop gates only the loop-ready set; px score is a tie-breaker |
| R2     | Four-kind classifier, plain rules, before any model (§20)                                                                                                                                                                                                 |
| R3     | px checks only in exact regions; relationship checks + stress renders elsewhere                                                                                                                                                                           |
| R4     | A link colour the frame draws wins; the brand link default applies only to links Figma leaves unstyled; the focus ring stays the kit rule. This reverses an earlier "every link" ruling                                                                   |
| R5     | Anchors only through the classifier edge rule; constraint vs contact → policy                                                                                                                                                                             |
| R6     | Generate and check rounded clip and INSIDE/per-side/gradient strokes                                                                                                                                                                                      |
| R7     | No backlog leftovers in this version; N1/N2 stay out (one design each)                                                                                                                                                                                    |
| R8     | Success bar = D3 below                                                                                                                                                                                                                                    |

### 21.3 Phases

One version on one branch, in order B → C → D, one commit per chunk. The
classifier parity proof is its own commit and the build merge goes last.

- **B. Unblock and measure right.**
  - Run blockers: the bold full-width static check, tab-state draft keys, a
    decision-shape crash, a plan-rule conflict, ratchet re-base credit, and
    a real token check.
  - The six gating metrics ported into the kit as intent checks, with
    synthetic fixtures.
  - `kit.py eval-delivered` (capture, match, metrics, rank, crops).
  - Stress and state renders; geometry relative to the platform width.
  - The loop ratchets on the new checks.
  - A re-QA path once decisions cover every medium; re-run only the QA kinds
    whose evidence changed.
  - Proof: replay on stored candidates; the eval tool reproduces the A3
    numbers on the ten pairs.
- **C. Right build inputs.**
  - C1 classifier, with a parity commit showing no derived change outside
    the new intent fields.
  - C2 generator: no frame px caps; clip and strokes; modifier order; one
    class across two roots; list markers (Figma draws a 12 px "●", builds
    used native `::marker` in four builds).
  - C3 rulings into the rubric and brand records.
  - Proof: no-model runs on stored sources and delivered pages.
- **D. One build agent and the proof.**
  - D1: merge the four build agents into one resumed Sonnet agent. Its brief
    carries per-variant layout direction and an index outline (the parked
    scaffold's useful part). Usage attribution covers a resumed agent, and
    single-agent docs are written.
  - D1 written steps cover clean CSS (a shared class, and a modifier only
    for a real variant) and process order (`attempt-start` before any edit,
    `--closes` on every close, reviewer handoffs only after acceptance).
  - D2: the release gate plus "eval-delivered no worse on every stored pair".
  - **D3 proof runs**, fresh pages, autonomous, isolated:
    - Page C and Page A: fewer element-level issues than r12 c002 (14) and
      A′ c001, with the user's earlier pointers fixed;
    - all three, including the undelivered Page G: fresh reviewers all PASS,
      no repair cap, no waits beyond intake, user visual review OK.

**Attribution plan.** There is no split/merged switch; a regression is
attributed from evidence:

- CSS follows the brief's intents but the layout is still wrong → the
  classifier;
- reasoning lost or retried between tasks → the merge.

**Dropped** (2 Dec):

- the "prove Sonnet on 2–3 designs first" gate;
- the px-based success criteria ("aligned no worse than r11", the summed
  height guard, the r12 px re-measure);
- per-agent turn targets.

## 22. Updated limitations and open questions

- **n = 1 almost everywhere.** sa-opus, sa-sonnet, r11, r12 and A′ are one
  run each, and only two builds used Sonnet build agents. There is no noise
  band.
- **Two designs.** The causes in §17 are supported by two designs. The eight
  other delivered pairs have not been worked into defect ledgers.
- **A delivered page is one human answer.** Its choices include client
  rulings and team habits; matching it risks encoding those habits (§17.5
  idioms). It is evidence, not spec.
- **Metric precision is 36% overall.** M1 and M5 are near zero. Judges were
  Sonnet agents that saw only 375/1280 crops. Built pages render without the
  platform's CSS, and the missing system font dominates mobile diffs.
- **The classifier is unproven end to end.** Its tolerances (2 px; 0.08 and
  12 px for width ratios) and stress widths were ruled, not validated.
- **No direct handoff-loss measure.** Only the reload share and anecdotes.
- **The user's visual review** arbitrates several conclusions. It was not
  blind and is not repeatable.
- **Reviewer variance is unquantified.** The only repetition test is a
  replay of stored QA stalls (0/20).
- **Open questions.**
  - Does the merge change outcomes, or only tokens?
  - Does the metric rank a fresh, undelivered design the way a person does?
  - How should constraint-vs-contact conflicts be resolved?
  - Can M1, M5, M4-offset or M9 reach loop-ready precision?
  - Can the orchestrator run on the smaller model?
  - R4 follows the drawn link colour, but the focus ring deliberately does
    not follow the delivered page.

## 23. Habits added to §8

- **Rebuild one design as a fixed benchmark** after each kit window, with
  isolation and a stop log. Fresh designs show new gaps. A fixed design
  shows whether the kit improved.
- **Log every stop point,** including user waits, before trying to automate
  them away.
- **Measure against a human delivery,** not only against the design file.
  The design file is one artefact; the accepted page is the target.
- **Start from a single-agent baseline** and earn each split.
- **Ask what the gate rewards,** not only whether it passes. A gate that
  asks for frame px gets frame px.
- **Prove extraction changes by parity,** and evaluation changes by a catch
  test plus a false-alarm review.
- **Interview before change.** Explain the doubt, give 2–4 options with a
  recommendation, and repeat until both sides agree.

## 24. Conclusion, December 2026

Part I's conclusion still holds for what it measured. Giving agents less
authority, a controller that refuses unevidenced transitions, immutable
artifacts and a ratchet made content, accessibility and technical QA
dependable across 29 pages. The six weeks since added a second lesson. **A
deterministic gate is only as good as its target.** The kit measured
fidelity to a design frame's pixels, and it got pixels: it repeated the same
layout defects in eleven builds while rejecting the fixes a person would
make. The next step changes what the scripts accept, not who accepts:

- classify each design value into look, relationship, leftover or unclear
  before any model sees it;
- check relationships and stress renders instead of frame px;
- evaluate every kit change element by element against pages people
  actually shipped;
- let one resumed build agent keep its own context, while fresh agents
  verify.

---

## References

_Verify before formal submission._

- Anthropic. 2024. _Model Context Protocol._ https://modelcontextprotocol.io
- Beltramelli, T. 2017. pix2code: Generating Code from a Graphical User
  Interface Screenshot. arXiv:1705.07962.
- Hong, S. et al. 2023. MetaGPT: Meta Programming for a Multi-Agent
  Collaborative Framework. arXiv:2308.00352.
- Laurençon, H., Tronchon, L., Sanh, V. 2024. Unlocking the Conversion of Web
  Screenshots into HTML Code with the WebSight Dataset. arXiv:2403.09029.
- Madaan, A. et al. 2023. Self-Refine: Iterative Refinement with
  Self-Feedback. arXiv:2303.17651.
- Qian, C. et al. 2023. Communicative Agents for Software Development.
  arXiv:2307.07924.
- Shinn, N. et al. 2023. Reflexion: Language Agents with Verbal Reinforcement
  Learning. arXiv:2303.11366.
- Si, C. et al. 2024. Design2Code: How Far Are We From Automating Front-End
  Engineering? arXiv:2403.03163.
- W3C. 2018. Web Content Accessibility Guidelines (WCAG) 2.1.
- Zheng, L. et al. 2023. Judging LLM-as-a-Judge with MT-Bench and Chatbot
  Arena. arXiv:2306.05685.
- mapbox/pixelmatch. Pixel-level image comparison library.

Added for Part II (as cited in the kit's investigation reports; verify before
submission):

- Anthropic. 2026. _Building multi-agent systems: when and how to use them._
  Group agents by the context they need; handoffs lose detail; multi-agent
  systems typically cost 3–10× the tokens; keep subagents for context bloat,
  parallel work and verification.
- Anthropic. 2026. _Building agents: when to fold subagents into your main
  agent loop._ Start from a single-agent baseline and fold one subagent at a
  time.
- Prototype2Code. arXiv:2405.04975. Flexbox-first layout generation with
  design linting.
- LaTCoder. arXiv:2508.03560. Layout-as-thought assembly, absolute vs
  flowing per block.
- LayoutCoder. arXiv:2506.10376. Layout parsing before code fusion.
- TaoD2C-Bench. arXiv:2610.10374. Design-to-code fidelity beyond pixels.
- figma-code-agent 1.0.2, knowledge/design-to-code-layout.md (npm). Figma
  constraints to CSS.
- Directed Edges. _Layout positioning spec._
  https://directededges.github.io/specs/guides/layout-positioning
- uiMatch. Figma-to-implementation visual diff with Playwright (dev.to).
- DZone. Visual regression and anti-aliasing.

---

## Appendix A. Gate thresholds

| Gate                                  | Threshold                                                      |
| ------------------------------------- | -------------------------------------------------------------- |
| Aligned visual mean / p90 per variant | ≤ 8% / ≤ 28%                                                   |
| Ratchet regression tolerance          | 0.10 pt                                                        |
| Required improvement from round 2     | 0.20 pt, or a named closed finding                             |
| Repair rounds                         | 3 (user may raise; recorded)                                   |
| Page-height drift                     | ±5%                                                            |
| Computed font-size / colour / box     | ±0.5 px / ±6 per channel / ±1 px                               |
| Geometry widths, gaps                 | ±2 px                                                          |
| Structural smoke test                 | > 50% above-the-fold diff → one builder re-entry               |
| Fix attempt                           | reverted on any new finding; else kept only if the score drops |

## Appendix B. Glossary

- **Source**: immutable extraction snapshot (raw records, spec, inventory,
  assets, references).
- **Run**: one attempt to build a page from a source.
- **Candidate**: one isolated build output inside a run.
- **Truth**: validated source plus recorded user decisions.
- **Rung**: fix tier (0 script, 1 CSS agent, 2 structural agent).
- **Freedom level**: how much judgement a reviewer may apply to a checklist
  item.

## Appendix C. Kit versions, 23 Oct – 3 Dec 2026

Release timestamps, fingerprints and suite results are recorded in the kit's
version file. KR = kit request.

### C.1 Before v1.0

| Date      | Item                        | Key changes                                                                                                                                                                                                | Trigger                                               | Tests         |
| --------- | --------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------- | ------------- |
| 23 Oct    | Paper day                   | JSX newline, viewport-scoped variant and multi-modifier style gates; designer-question lifecycle; project renamed                                                                                          | Page B rebuild bug batch                              | 405           |
| 26 Oct    | External-QA fixes           | `qa-import`, `qa-remap`; glyph markers, `<br />` breaks, no `target`, CSS format, duplicate `:root`, px line-height via var, em lengths; geometry gap/offset/column; one block per breakpoint; ORC-028/029 | External QA 36.5/100 on a kit-passed Page G candidate | 428           |
| 27 Oct    | Agent contracts A–E         | Figma read-only (72 deny entries); generated, saved handoffs; write guard; readiness questions; acceptance traceability                                                                                    | §12.3                                                 | 480           |
| 28 Oct    | Canonical evidence (plan F) | Parity harness; canonical reader + MCP adapter (0 diffs, 9,000 fuzz); REST adapter; `figma-fetch`; renderer lock; parallel suite 34→6 min                                                                  | Backend-specific checks                               | 517 + 4 xfail |
| 28 Oct    | REST v2, REST default       | Composited paint opacity, element box paints, 2× export; parity 26/28 identical                                                                                                                            | REST lost stacked-stroke opacity                      | 524           |
| 28–29 Oct | Normalisation drafts 1–3    | `kit.py draft`; XV-26/27; EXT-041 contrast on painted ground                                                                                                                                               | Normalisation = 42% of tokens                         | 536           |
| 29 Oct    | Telemetry fix               | Isolated state never reads real transcripts; range dedupe; `usage-sync --repair`                                                                                                                           | Double counting                                       |               |
| 29 Oct    | Governance 1–7              | `kit_lock.py`, `kit-version`, `kit-maintenance`, `kit-request(s)`, `kit-release`                                                                                                                           | 9 kit commits from 2 pages in a day                   |               |

### C.2 Released versions

| Version   | Date    | Theme                               | Key changes                                                                                                                                                                                         | Trigger                                          | Tests           |
| --------- | ------- | ----------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------ | --------------- |
| v1.0      | 29 Oct  | Governance baseline                 | Lock active; 8 correctness fixes (REST sub/sup, per-side strokes, `:visited` order, inside strokes, override precedence, usage double count, reviewer shapes, XV-01 near-tie)                       | Kit never converged                              | 555             |
| v1.1      | 29 Oct  | Drift check                         | Layer 1 `kit.py drift`, layer 2 read-only drift reviewer, `drift-record`; release requires both                                                                                                     | Duplicate or contradictory rules, gate weakening | 560             |
| v1.2      | 29 Oct  | Distribution                        | Version-named zip + version file                                                                                                                                                                    | Share a pinned kit                               | 561             |
| v1.3      | 30 Oct  | HTML5 width, conversion             | Channel B 980 px; `convert-platform.py`                                                                                                                                                             | Page C conversion                                | 563             |
| v1.4      | 30 Oct  | 13 kit requests                     | Conversion carries css-map and rulings; plan-check table roles; `ask --target`; no-op attempts not counted; REST render cap routes to screenshots; `ask` rules on kit paths removed                 | Conversion + Page E                              | 596             |
| v1.5      | 30 Oct  | `draft-apply`                       | Kit writes the spec; `draft-derive` parity (zero residual on 4 sources); richer draft + review file; `source-check` lists every failure                                                             | Page E extractor 7.55 M / 57 turns               | 612             |
| v1.6      | 30 Oct  | List styles in edits                | listStyle / markerText / marker / inline                                                                                                                                                            | Page E source not READY                          | 615             |
| v1.7      | 31 Oct  | build-check                         | Builder visual summary; scaffold parked opt-in; generator scope root; table-part heights                                                                                                            | Scaffold lost on the ratchet                     | 658             |
| v1.7.1    | 31 Oct  | Housekeeping                        | Plans archived with links                                                                                                                                                                           |                                                  | 658             |
| v1.8      | 2 Nov   | States + timeline                   | No dead states or tokens; inline carriers; orchestrator-write ledger; page timeline + dashboard tabs                                                                                                | Page C runs                                      | 692             |
| v1.8.1–.5 | 2–3 Nov | One gate bug each                   | Dead `:visited`; variable-bound paints; geometry accept-as-built; content decisions in XV-04; reflow growth after width decision                                                                    | Fresh-request tests (Pages G, F)                 | 693–701         |
| v1.9      | 5 Nov   | Accuracy                            | Loop skips; budget-stop re-QA; inline italic/superscript; image-scale gate; unicode script characters                                                                                               | Delivered-page comparisons                       | 738             |
| v1.9.1    | 5 Nov   | Fingerprints                        | `ERR_ABORTED` not a failure; no port in fingerprints                                                                                                                                                | Floor reverted every repair                      | 742             |
| v1.10     | 5 Nov   | Shared-cause groups                 | ≥3 matching offset/gap findings → one group; shrink allowance                                                                                                                                       | ~22 k tokens per gap                             | 751             |
| v1.11     | 5 Nov   | Style decisions, height audit       | Accepted style in gate; advisory height audit; loop order                                                                                                                                           | Page F                                           | 763             |
| v1.11.1   | 5 Nov   | References                          | Composite transparent references                                                                                                                                                                    | Read as black                                    | 767             |
| v1.12     | 9 Nov   | Decided rules survive               | `decided-rule-missing/stale`; decided rules in fixer handoffs                                                                                                                                       | Repair deleted decided hover/focus rules         | 778             |
| v1.13     | 9 Nov   | Delivery rules                      | List items flow; product-name nowrap; alt format                                                                                                                                                    | Delivered-page rulings                           | 785             |
| v1.13.1   | 9 Nov   | TOP button                          | Delivery value, check, patch                                                                                                                                                                        | Delivery convention                              | 790             |
| v1.14     | 10 Nov  | Inline offsets                      | Runs carry `start`; misplaced/stray mark checks; parity 44/44                                                                                                                                       | 94-candidate sweep                               | 801             |
| v1.15     | 10 Nov  | Plan observers                      | `--plan` required; `plan-drift`; score trend; dashboard cache, ETag, SSE                                                                                                                            | Plan drift                                       | 832             |
| v1.16     | 10 Nov  | CSS/gate bugs                       | Measure cache in scratch; shorthand overlap; `:visited` colour-only                                                                                                                                 | Open requests                                    | 838             |
| v1.17     | 10 Nov  | Source tools                        | Rulings merged by identity; `source-patch`, `source-delta`; width decisions                                                                                                                         | Incremental sources                              | 844             |
| v1.18     | 10 Nov  | Extraction gaps                     | Image fills; frame padding into boxes; gap pairs; parity 44/44                                                                                                                                      |                                                  | 862             |
| v1.19     | 10 Nov  | Flat conversions                    | Converted candidates pass native gates; 12 converter fixes; **zero open requests**                                                                                                                  |                                                  | 870             |
| v1.20     | 10 Nov  | Global decisions                    | Contrast keep (brand), platform width, image stays image                                                                                                                                            | Same rulings on every design                     | 881             |
| v1.21     | 11 Nov  | **Autonomous mode**                 | Rubric (32 rows), policy decisions, decision report, intake presets, `--autonomous`; rules audit; best-practices fixes; session routine                                                             | No-intervention goal                             | 913             |
| v1.22     | 11 Nov  | Verdict + build split               | FAIL iff critical/high/medium; page-styler; loop L1–L4                                                                                                                                              | Builder 41 turns / 7.8 M                         | 945             |
| v1.22.1   | 11 Nov  | Routine scope                       | Owner routines gated                                                                                                                                                                                | Teammates build pages only                       | 945             |
| v1.23     | 12 Nov  | r2 gaps                             | Styler frontmatter + FRONTMATTER gate; floor on blocking only; QA carry keys; lows last                                                                                                             | Styler never loaded                              | 962             |
| v1.24     | 12 Nov  | Extraction gates                    | Gradient values; asset `carrier`; XV-28 padded painted box                                                                                                                                          | User caught what gates missed                    | 967             |
| v1.25     | 13 Nov  | r3 batch                            | Brand record + precedence; `evidence --node`; XV-29/30; XHTML allowlist; decided-width scoring; build gaps to QA; styler payload −22%                                                               | 12 gaps                                          | 1,002           |
| v1.26     | 16 Nov  | Review fixes                        | 9 items from the v1.25 drift review                                                                                                                                                                 |                                                  | 1,009           |
| v1.27     | 16 Nov  | State machine, test tags            | 13 defects fixed; ORC-035 test tagging; dashboard first write action                                                                                                                                | Source analysis                                  | 1,078           |
| v1.28     | 17 Nov  | Owner gate                          | Owner key, signed record, owner-only commands; `setup`; provenance                                                                                                                                  | AI edits by teammates                            | 1,098           |
| v1.29     | 19 Nov  | r4/r5 gaps                          | Brand focus; every state colour contrasted; severity scale + reasons; twin findings; extraction proofs (52 identical)                                                                               | r5 a11y item                                     | 1,137           |
| v1.30     | 19 Nov  | QA stability                        | Node-id carry keys; UI px vs node evidence; BOX checklist                                                                                                                                           | r6                                               | 1,166           |
| v1.32     | 20 Nov  | r7 gaps                             | Policy supersedes own decision; img height reset; override owned by attempt; BOX cause > 4 px; `isolation-audit`                                                                                    | Isolation breach                                 | 1,176           |
| v1.33     | 23 Nov  | Dashboard                           | Declutter, speed (idle CPU 70→0%)                                                                                                                                                                   | Cluttered                                        | 1,237           |
| v1.34     | 24 Nov  | r8 gaps                             | Ratchet re-base on decided moves (ORC-036); brand before extraction; best cards; release archives plan; `/setup`                                                                                    | Ratchet deadlock                                 | 1,290           |
| v1.35     | 27 Nov  | r9 gaps, interview rule             | Interview before change; onboarding; parity sees drafts; figure pairs one image; verify-output G1–G4; loop L1–L13; FID-019                                                                          | r9 + manual review                               | 1,330           |
| v1.36     | 1 Dec   | r10 gaps, single-agent items        | Stacked-border check; `decide --apply/--retires`; attempt budget; decided px re-base; height remainder + summed error; img reset at (0,2,0); `decision-lookup --kind`; build steps; `--build-model` | r10, baselines                                   | 1,377 + 4 xfail |
| v1.37     | planned | Checks, classifier, one build agent | §21                                                                                                                                                                                                 | §17                                              | –               |

## Appendix D. Pages: pipeline counts and best results

Aligned values are mean/p90 % from each page's own best run. They are not
comparable across pages or kit eras.

| Page                  | Sources (READY/total) | Runs (terminal states)                             | Candidates | Releases | Best accepted, own run                                                                                      | QA of that run                                                |
| --------------------- | --------------------- | -------------------------------------------------- | ---------- | -------- | ----------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------- |
| A                     | 16/16                 | 17 (6 completed, 1 failed, 9 needs-review, 1 held) | 29         | 6        | run-018 c003: desktop 0.56/1.39, tab 2 0.43/0.42, mobile 1.70/3.21, mobile tab 2 1.88/3.13; diagnostic 95.4 | all PASS                                                      |
| A′                    | 1/1                   | 1 (needs-review at budget)                         | 1          | 0        | never accepted; score 99.81→34.80; tab 2 desktop 16.56/41.5 → 3.0/10.54                                     | not run                                                       |
| B (ch. B)             | 3/3                   | 3 (completed, needs-review, held)                  | 11         | 1        | run-003 c004: desktop 1.14/2.56, mobile 0.35/0.19; diagnostic 99.4                                          | all PASS, verifier READY                                      |
| C (first build)       | 3/4                   | 6 (3 held, 3 needs-review)                         | 13         | 0        | run-006 c004: desktop 2.11/4.65 (960 vs 980), mobile 1.21/2.71; diagnostic 88.5                             | all PASS                                                      |
| C (ch. B conversion)  | 1/1                   | 1 (held)                                           | 2          | 0        | desktop 0.31/0.31, mobile 1.04/2.29; diagnostic 93.7                                                        | all PASS                                                      |
| C rebuilds            | see Appendix E        |                                                    |            |          |                                                                                                             |                                                               |
| D                     | 2/2                   | 4 (3 needs-review, 1 held)                         | 12         | 0        | run-004 c003: desktop 0.20/0.33, mobile 0.77/1.58                                                           | all PASS                                                      |
| D (autonomous r2)     | 2/2                   | 2                                                  | 6          | 0        | run-002 c005: desktop 1.46/0.53, mobile 0.39/0.70                                                           | all PASS                                                      |
| E                     | 4/5                   | 6 (all needs-review)                               | 7          | 0        | run-004 c002: desktop 1.28/3.46, mobile 0.78/1.75                                                           | content PASS; UI, a11y, tech FAIL; paused (design may change) |
| F (ch. A)             | 2/2                   | 2 (needs-review)                                   | 3          | 0        | run-002 c002: desktop 2.88/8.31, mobile 4.19/15.14                                                          | content, UI PASS; a11y, tech FAIL                             |
| F (ch. B, 1060 frame) | 2/2                   | 3 (needs-review)                                   | 3          | 0        | run-003 score 26.31; 41 blocking geometry                                                                   | not reached                                                   |
| G (ch. B)             | 2/2                   | 2 (needs-review)                                   | 3          | 0        | run-002 c001: desktop 6.12/15.37, mobile 1.98/4.96                                                          | content PASS, UI FAIL (high), a11y FAIL (high), tech PASS     |
| H                     | 3/3                   | 3 (2 needs-review, 1 held)                         | 5          | 0        | run-003 c002: desktop 0.01/0, mobile 0.09/0 (early score definition)                                        | all PASS                                                      |
| I                     | 1/1                   | 1 (completed)                                      | 1          | 1        | –                                                                                                           | –                                                             |
| J                     | 1/1                   | 2                                                  | 2          | 0        | –                                                                                                           | –                                                             |
| K                     | 1/2                   | 1 (completed)                                      | 3          | 1        | –                                                                                                           | –                                                             |

Repo totals: 29 page records, including the 14 rebuild and baseline pages of
C and A′; 67 sources (61 READY); 74 runs (51 needs-review, 12 held, 9
completed, 1 failed, 1 open); 158 candidates (114 accepted, 28 pending,
16 rejected); 9 releases.

## Appendix E. Page C rebuild series, full data

**Common truth** = re-measured against the r9 source with one `measure.py`.
**D3** = Σ|container height Δ| in px over mapped containers, desktop /
mobile.

| Build             | Kit      | Main / build  | Outcome                         | Aligned common truth, desktop         | Aligned common truth, mobile | D3 d / m  | Own score | Tokens                       | Wall   | Waits              |
| ----------------- | -------- | ------------- | ------------------------------- | ------------------------------------- | ---------------------------- | --------- | --------- | ---------------------------- | ------ | ------------------ |
| r1 (run-002 c003) | pre-v1.0 | interactive   | all PASS                        | – (own 0.30/0.16 at 980)              | – (own 1.13/2.39)            | –         | 2.07      | 39.5 M helper agents; $15.26 | 4.9 h  | many (interactive) |
| r2                | v1.22.1  | Opus          | cap                             | – (own 0.95/1.72)                     | – (own 2.22/4.04)            | –         | 4.61      | ~102 M incl. main; ~$35      | 2.4 h  | 6                  |
| r3                | v1.24    | Opus          | cap                             | – (own 2.36/5.20)                     | – (own 1.66/4.04)            | –         | 6.33      | 22.0 M (main not measured)   | 1.4 h  | 4                  |
| r4                | v1.28    | Opus          | **all PASS**                    | 0.80/1.00                             | 1.80/3.80                    | –         | 3.83      | $21.38                       | 1.6 h  | 2                  |
| r5                | v1.28    | Sonnet        | cap                             | 0.79/1.16                             | 1.63/2.91                    | –         | 3.47      | $13.94                       | 1.7 h  | 1                  |
| r6                | v1.29    | Sonnet        | cap                             | – (own 1.02/1.85)                     | – (own 2.26/3.86)            | –         | 4.71      | 22.2 M pipeline              | 1.5 h  | 1                  |
| r7                | v1.30    | Sonnet        | cap                             | – (own 0.79/1.19)                     | – (own 2.12/2.69)            | –         | 3.87      | $16.84                       | 2.4 h  | 2                  |
| r8                | v1.33    | Sonnet        | closed                          | 0.70/0.80                             | 2.70/2.90                    | –         | 3.75      | –                            | ~4 h   | 4                  |
| r9                | v1.34    | Opus→Sonnet   | cap                             | own = truth 1.07/1.60                 | 2.16/4.09                    | –         | 4.65      | 20.2 M                       | ~1.7 h | 1                  |
| r10               | v1.35    | mixed         | cap (25 attempts)               | 0.77/0.80                             | 2.70/2.40                    | 143 / 290 | 4.28      | 57.0 M                       | 1 h 37 | 2                  |
| sa-opus           | v1.35    | Opus single   | held (self PASS; fresh UI FAIL) | **0.72/0.77**                         | **1.52/1.80**                | 199 / 283 | 2.89      | 49.8 M                       | 1 h 14 | 0                  |
| sa-sonnet         | v1.35    | Sonnet single | cap                             | 0.82/0.64                             | 1.68/2.34                    | 204 / 377 | 3.25      | 64.2 M                       | 59 min | 0                  |
| r11 c004          | v1.36    | Opus / Opus   | cap                             | 0.85/0.98                             | 1.76/3.11                    | 207 / 359 | 3.63      | 95.4 M                       | ~4.1 h | 5                  |
| r12 c002          | v1.36    | Opus / Sonnet | cap                             | 0.86/0.91 (own; references identical) | 2.71/2.43                    | –         | 4.40      | 27.9 M agents                | ~1.6 h | 2                  |

If the section-08 wrapper boundary is excluded, D3 is level across builds:

| Build     | Desktop | Mobile |
| --------- | ------- | ------ |
| r10       | 139     | 243    |
| sa-opus   | 126     | 253    |
| sa-sonnet | 132     | 263    |
| r11 c002  | 141     | 241    |
| r11 c004  | 136     | 245    |

Element-level issues against the delivered page (A3 metric): r12 c002
**14**, r11 c004 **21**.

## Appendix F. Element-level metrics (A3 prototypes)

D = delivered, B = built. All are design-agnostic. Page text appears only in
the test oracle.

| Metric                | Rule                                                                                                                                                                                                                                                                                 | Status                                            |
| --------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------- |
| M1 edge missing/extra | A 1–4 px run of one colour along ≥ 85% of its length (glyphs fail), distinct from a uniform ground 7 px inside and 6 px outside, length ≥ 16 px; a line on any same-text wrapper counts                                                                                              | report-only (precision 8%)                        |
| M2 corner bleed       | B only: a painted child touches a rounded ancestor's corner with no clip and a smaller radius                                                                                                                                                                                        | **loop-ready**                                    |
| M3 anchor lost        | A text-less image or decoration touches a container's bottom/right in D but not in B                                                                                                                                                                                                 | **loop-ready**                                    |
| M4 narrower / offset  | Width ratio to the nearest paired ancestor's inner border box: D − B > 0.08 and > 12 px. Offset > 6 px at equal ratio, start measured from the painted edge, else widest painted child, else first glyph, else box. An unpainted box counts only when its text wraps into more lines | narrower **loop-ready** (51%); offset report-only |
| M5 glued left/top     | First ink to the nearest drawn change: D ≥ 5 px while B ≤ 2 px, measured against the colour the text sits on                                                                                                                                                                         | report-only (0%)                                  |
| M6 marker             | Missing, oversized, or gap lost; size = glyph ink share; text markers count as present                                                                                                                                                                                               | **loop-ready** (33%)                              |
| M7 state              | Hover changes nothing in B; revealed items painted in D but bare in B                                                                                                                                                                                                                | **loop-ready**                                    |
| M8 accent             | A 1–5 px left strip of a band in D but not in B, found from pixels whoever paints it                                                                                                                                                                                                 | report-only                                       |
| M9 contrast           | Light text over its own paint: B minimum < 1.5 and D − B ≥ 0.4                                                                                                                                                                                                                       | report-only (50%, judges split)                   |
| M10 type step         | Font size 375 vs 1280: one side steps ≥ 1.15, the other < 1.05                                                                                                                                                                                                                       | **loop-ready** (60%)                              |

Catch test 20/20. Ranking: issues grouped by (metric, section, role, D
value, B value). Open false-alarm causes:

- repeated same-text headings paired crosswise;
- an inline chip vs a heading chip;
- M1 on a wrapper vs a bordered panel;
- offsets under 8 px;
- white text over a coloured pill;
- crops that cut the built page short.

## Appendix G. Thresholds and rules added since Part I

| Rule                       | Value                                                                                    |
| -------------------------- | ---------------------------------------------------------------------------------------- |
| QA verdict                 | FAIL iff any critical, high or medium finding, or a failed checklist item                |
| Severity: medium           | > 4 px, visible misalignment, or wrong colour or order                                   |
| Severity: low              | 3–4 px, missing font, platform-width cause                                               |
| Severity: info             | ≤ 2 px, or decided                                                                       |
| BOX pass over 4 px         | needs a stated cause                                                                     |
| Spacing tolerance (policy) | ±2 px                                                                                    |
| Shared-cause group         | ≥ 3 offset/gap findings, same type, class, parent class, signed Δ ±1 px                  |
| Image scale                | < 1.5× blocks; > 2.5× advisory                                                           |
| Figure pair = one image    | 3% tolerance                                                                             |
| Repair attempts            | 15 per run by default (raised to 25 once, with user OK); no-change attempts free (v1.36) |
| Payload ratchet (drift)    | +5% per role                                                                             |
| Planned classifier         | edge contact ≤ 2 px → anchor; width ratio Δ > 0.08 and > 12 px (M4)                      |
| Planned stress renders     | frame width, 960, 1280, 320, 200% text                                                   |

## Appendix H. Glossary additions

- **Kit request (KR)**: a page run's evidence of a kit gap, filed instead of
  editing the kit.
- **Maintenance window**: an owner-opened period, citing a plan, in which kit
  files may change; it ends with `kit-release`.
- **Brand record**: per-brand rulings (link style, focus, contrast) that sit
  between page decisions and global decisions.
- **Rubric**: the autonomous policy table; a rubric-covered question is
  decided as `decidedBy: policy`.
- **Common truth**: one source against which builds of the same design are
  re-measured.
- **D3**: summed absolute container-height error over mapped containers.
- **Delivered page**: the agency's human-built, client-accepted page for the
  same design.
- **Intent**: a layout relation passed to the builder instead of a raw value
  (fill, auto, anchor bottom, order, inset).
- **Value classifier**: kit rules that sort each Figma value into look,
  relationship, frame leftover or unclear before any model sees it.
- **Stress render**: a render at widths and text sizes other than the frame,
  used to test relationships.
- **Fresh reviewer**: a reviewer agent with no history of the run.

