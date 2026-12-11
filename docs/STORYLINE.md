# Northstar: the storyline so far

**Written 2026-12-11.** This page tells how the project got to where it is: what was tried, what the owner said about it, and what changed as a result. It ends with where things stand and the choices for the next step.

It was put together after the working chats were cleared, from the project's own record: [`GOAL.md`](GOAL.md) (which holds the owner's feedback word for word), [`EXPLORATION.md`](EXPLORATION.md), [`PROTOTYPE.md`](PROTOTYPE.md), the [design](design/revision-2026-10-23/DESIGN.md), the git history and the project's working notes. Quotes are copied from GOAL.md as written, typos included. GOAL.md calls the owner "the user". **Where this page and GOAL.md disagree, GOAL.md wins.**

Nothing personal is in here. The owner's chats and the probe results stay in a private workspace outside the repository.

---

## The story in one paragraph

The first design turned the request into a habit (a commitment ledger and a weekly 20-minute session), and the owner rejected it the same day: they wanted an architected system that the AI runs. Then came three weeks of design and probing on real chats. Five lessons came out of it: memory is the owner's own validated knowledge, not AI explanations; memory should give the AI facts without changing how it behaves; focus is a separate job from memory; Northstar must run inside the AI the owner already uses; and the human view is a short overview, not a textbook. Rounds of mock-ups for that overview kept missing. On 28 October the owner called a halt: research decides the design, not one person's reactions; build a baseline and improve it by measuring. The build started on 4 November. Three of its eight steps are done (the measurement harness, the core, capture for Claude Code). Capture has been installed since 29 November. **Nothing gives a chat any memory yet.** The next step is maintenance, the part that turns captured history into memory.

---

## Timeline

| Date | What happened | The owner's feedback, in short | What changed |
|---|---|---|---|
| 2026-08-10 | Repository created | | |
| 2026-10-07 | First design (v0.2) presented | Rejected: "a system, not a learning lessons for me" | GOAL.md written and made authoritative; v0.2 archived |
| 2026-10-08 | Foundations, components and an adversarial review, run as large automated stages | Desktop apps are fine; chat and code for both Claude and ChatGPT; product-agnostic; "you are drifted again" | Surfaces, accounts and storage settled; the spend limit was hit twice |
| 2026-10-09 | ARCHITECTURE.md reviewed | Six comments: platforms, connectors, knowledge organization, personal relevance, a baseline first, the deliverable | Revised proposal and a change note (`design/revision-2026-10-09/`) |
| 2026-10-10 | Revised proposal reviewed; first probe on real chats | Hard-coded rules; context must be relevant; the "book" is "not my knowledge" | Unit of memory = the owner's validated knowledge; adopted AI ideas count; "probe first, then revise" |
| 2026-10-14 | Second review: four formats for the human view, memory in replies | "they all read like an answer from Claude/ChatGPT"; don't stop the AI's creativity | Unsure choices become settings; the design is "explored, not settled" |
| 2026-10-15 | Human view co-designed; sketch rounds; probe round 4; focus examples | A map of ideas, pointing to real work; "provide memory ... not to alter the behaviours"; focus is its own job | Three jobs: focus, memory, maintenance |
| 2026-10-15 to 23 | Focus replays on the owner's sessions | "are you drifting? Including the main thread?" (16 Oct) | Every replay missed its bar; the probe phase closed on 23 Oct; the three-job design was written |
| 2026-10-24 to 25 | Three review rounds on the design page | Focus felt like "an alarm system"; run on the AI already in use; "dreaming" meant as an analogy | Focus speaks through the AI; Northstar runs on the owner's AI; positioning written down |
| 2026-10-27 | Overview sketch round (a timed test), then deep research on the form | "Neither ... I asked for a deep research" | Four research passes, about 200 sources; a smarter map |
| 2026-10-28 | Look-and-react round; two gaps; hand-off to the build | "again and again ... very unhelpful"; "research instead of feedback from me" | Memory architecture approved; chat first, map on request; **design settled** |
| 2026-10-29 | Inputs for the build | Read my sessions; these folders are personal; use my own harness, not API keys | Hidden model calls moved to Claude Code and Codex headless (DESIGN v3.4) |
| 2026-11-04 | Build steps 1 and 2; Stage 0 measured | Build runs made five commits nobody asked for | Bar recalibrated to gap closure; build runs may not commit |
| 2026-11-07 | Build step 3: capture; saved sessions imported | | 71 sessions, 3,133 messages imported; README and PROTOTYPE written |
| 2026-11-29 | Capture installed in Claude Code | | Capture runs on the owner's Mac |
| 2026-12-02 | Attribution settings for coding agents committed | | `AGENTS.md`, `.claude/settings.json` |
| 2026-12-11 | Everything on `master` on GitHub; this page | | |

---

## Chapter 1. The first design is rejected (7 October)

**What happened.** The first design came back as "a commitment ledger plus a weekly 20-minute ritual". Every research and design step had been told to "challenge the framing". The synthesis concluded "build a loop, not a store", and nothing checked back with the owner.

**The owner's feedback** (GOAL §1):

> "So what I want is a solution. a system, not a learning lessons for me. What I want is I want a very architecturally system / design system, potentially two architecture one for human one for the AI."

> "Something I feel like you are missing is that not just what I learned, but also what AI told me, taught me."

**What changed.**
- [`GOAL.md`](GOAL.md) became the authority over every other document, with the owner's words quoted.
- The goal (the WHAT) belongs to the owner. The work may challenge the HOW freely, but a reframe of the goal goes to the owner as a question first.
- Every stage gets a goal-fidelity check.
- The rejected design is kept in [`archive/`](archive/) for the record only.

## Chapter 2. Shaping the system (8 to 10 October)

**What happened.** Large automated research and design stages wrote foundations, components and an adversarial review, then a revised architecture. They cost 4 to 10 million tokens a stage and hit the account's spend limit twice. The owner reviewed the architecture twice.

**The owner's feedback.**
- On surfaces: the desktop apps are fine, "ideally both chat and code for both product". Personal accounts first. Local now, cloud later.
- On drifting: "How well is again about how people use it, you are drifted again, the key is to help human understand and remember their knowledge, just like textbooks."
- On products: "The system is agnostic, it is for any AI agent/LLM."
- On 9 October, six comments: not Mac-only; choose connectors by how well they work, with no mandate for MCP or against it; knowledge must extend, split and merge in both directions; personal relevance decides what is kept, so it is not a glossary; measure a baseline without Northstar first; return a revised proposal.
- On 10 October:
  - the rules looked "very hard-coded", so make them more dynamic;
  - paste "relevant context based on the conversations", not general context;
  - an AI answer is not memory just because the owner asked something, and memory starts when the owner states a view or follows up;
  - the long "knowledge book" was "too long to read ... not my knowledge, not my, not the stuff I really learned".
- Also: "all these are just recommendations, okay? Not hard requirements. So you should have deep research and reason on yourself."

**What changed.**
- The unit of memory became **the owner's own knowledge**: ideas and conclusions validated through discussion or research with AI, each with its why, where it applies and how it was reached.
- What an AI taught counts once the owner **adopts** it, and stays credited to the AI. Other AI answers go to a private, searchable archive only.
- Order of work: **probe first, then revise**, on real chats.

## Chapter 3. Probing on real chats (10 to 15 October)

**What happened.** Probe rounds ran on the owner's real chats. The aggregates are in [EXPLORATION §2](EXPLORATION.md).
- Extraction credited 88 to 96% of items correctly. About half of what the owner holds came from AI ideas they adopted.
- **What is worth keeping was not solved.** Three value models matched the owner's labels about 48% of the time, no better than chance.
- **The human view was not solved.** An ID-based map and four research-based text formats were all rejected.
- **Memory did not make replies better in the owner's eyes.** In 9 blind pairs they preferred the reply with memory only twice. Memory made the AI echo their known positions. The AI judges, meanwhile, rated memory-backed replies far higher.

**The owner's feedback.**
- On the first probe: "I think there is also a value threshold?" And project knowledge is useful for the project but may not belong in personal memory.
- On the map: "Why giving me all the G#? Very confusing."
- On the formats: "Still they all read like an answer from Claude/ChatGPT or whatever, not a real helpful format."
- On memory in replies: "don't make northstar stop the AI from its own creativity, otherwise I am stuck with the old knowledge".
- After round 4: "The key is to provide memory for the AI agents/LLM, not to alter the behaviours." And: "dont assume context for new conversations."
- On choices they could not judge: "maybe let them be configurable, honestly I am kind of not sure about the effects."

**What changed.**
- Memory reaches the AI as **plain context with no usage rules**. It adds facts the AI lacks, not judgment. The reply never talks about memory.
- A new chat assumes no facts the owner did not state, and carries no lesson from one project into another.
- Uncertain choices become **settings with defaults**.
- The baseline is **the owner's real apps as they normally use them**.
- Lesson for testing: AI judges reward visible use of memory, which the owner does not value. Judges have to be checked before they count.

## Chapter 4. The human view and the three jobs (15 October)

**What happened.** The human view was co-designed with the owner before anything was generated. Two sketch rounds followed.

**The owner's feedback.**
- On the view: "I was imagining like an index of a book, so I can quickly capture some ideas ... usually it is open world problems like my interview."
- On what helps: "the key is it is my actual work, ones something I got my hands on it is helpful."
- Three map shapes were rejected for their shape: "all looks unhelpful". A work-first sketch was "Much closer": seeing their real work brings it back, and one line per item is enough.
- The human side "should have its own structure and only for revisiting, not for generating new ideas", with "a nice overall display format ... better and smarter, this requires researchs."
- On focus, two examples from their own use: in interview prep, the AI kept firing design questions instead of helping them succeed at the interview; in a long website session, the AI kept following small ideas after the design had peaked, and should have suggested a fresh session.
- Their own framing of the system: "1. Focus, a side job 2. Memory, add context 3. (Behind the scene) Maintain both AI and human memory structure".

**What changed.**
- The human view became a **big-picture index of the owner's ideas, closest to a map**. It points to their actual work, and an assistant expands an entry for the problem at hand.
- **Focus became its own job.** It holds the goal above the current activity, judges whether the work is still improving, and speaks up rarely.
- The system became **three jobs**: focus, memory and maintenance.

## Chapter 5. Testing focus, and closing the probes (15 to 23 October)

**What happened.** The owner marked, message by message, where their own sessions should have stepped back or started fresh. Replays then tested whether a watcher could find those moments.
- Stage 1: no watcher spoke.
- The graded rerun scored AUC 0.58 (0.5 is chance).
- The held-out test on a Northstar session found 1 of 6 moments, AUC 0.52.
- The best simple signal was the owner coming back on a new day.

**The owner's feedback.**
- On their marks: "I guess some watcher can tell by session being too long and knowing the goal."
- Marking the Northstar session itself on 16 October: "Just like this round is for probe the concept, do you need to start research now? Are you drifting? Including the main thread?"
- On 23 October they agreed to one last test, then a close: "close the probe phase with a handoff for the revised design".

**What changed.** The probe phase closed on 23 October. The revised three-job design ([`DESIGN.md`](design/revision-2026-10-23/DESIGN.md)) was written the same day.

## Chapter 6. Reviewing the three-job design (24 and 25 October)

**What happened.** The owner answered three rounds of questions on a review page (Q1 to Q13).

**The owner's feedback.**
- On focus: "what you described just sounded like an alarm system, doesnt have any value from AI side". And: "I hope some intelligence can help."
- On evidence: "I am also hoping you find researches and papers, to back up your design."
- On architecture: "I still dont see an architecture of the memory system yet ... shouldnt there is something like OpenAI dreaming architecture that is here?"
- On where it runs: "Ideally I want the AI to be with claude/chatgpt, or the platform I am using like any customized harness etc. It should be generalized and instead of seperated, unless you tell me it has to. I am thinking from a product experience perspective."
- "Dreaming" was misread twice, first as sleep and then as a part-by-part copy of ChatGPT's memory feature. The owner explained: "I didnt mean literally ... it have memory structures (AI and human), and it helps with focus and memory, also it still works with existing AI like ChatGPT and Claude, it is not on its own. (Better commercial this way and able to embrace the powerful world class AI)"
- Left to the design: how hidden model calls reach the AI ("you design, based on what I told you"). Allowed: Claude and ChatGPT may check each other's work. Undecided: when the phone comes.

**What changed.**
- Focus now speaks **through the owner's AI**, which answers first, offers in two sentences, and acts only on a yes.
- Northstar is positioned as **a memory and focus layer for the AI you already use**, not a separate AI. Nothing may block a commercial version later; the first version stays personal.
- Lesson: when the owner cites another product, read it for the positioning it shows. Don't copy it.

## Chapter 7. The overview rounds that kept missing (25 to 28 October)

**What happened.**
- **The sketch round (27 Oct)** compared an outline with a map in a timed lookup test. Result: 2 wins, 2 ties and 0 losses, short of the 3 wins needed. The test format confused the owner.
- **Deep research (27 Oct).** Four parallel passes covered about 200 sources. Findings: no study tests an AI-made overview of one person's ideas, and content matters more than shape. The three needs want different forms: the big picture, getting back into work, and questions about the past.
- **The owner picked a "smarter map" (28 Oct).** A look-and-react round of it was built from the same chats as before.

**The owner's feedback.**
- On the test: "you want to test me on how much I remember the old chats?"
- On the sketches: "Neither. Leaning towards B but still not very helpful. I asked for a deep research on what is the best form, article/papers/published etc,."
- On the look-and-react round: "I dont know I feel like it is just again and again you asked me to repeatly look at something very unhelpful, it seems like you showed me this already". When it opened: "wait what am I doing exactly".
- Two gaps they saw: the algorithms and data structures behind storage, retrieval, expansion and consolidation; and how the human view appears (inside ChatGPT or Claude, a map UI, or a mind map), researched too.

**What changed.**
- The first gap was answered by [`MEMORY-ARCHITECTURE.md`](design/revision-2026-10-23/MEMORY-ARCHITECTURE.md), which the owner approved as written.
- The second gap was answered by research note 27: **chat first, map on request**.
- Lessons:
  - ground a form choice in deep research shown before any sketch;
  - say in one line what the owner is doing before asking them to look at anything;
  - don't rerun mock-ups on the same old material.

## Chapter 8. The turning point: research decides (28 and 29 October)

**The owner's feedback** (GOAL §1, 28 October):

> "you keep asking me for my personal feedbacks, but now you're making solutions that tailor very much to me ... think of this as research, PhD projects ... the research instead of feedback from me ... We can have a baseline versions and then eventually improve on it."

> "Take over Northstar from the design phase. The design is settled: first record the last decisions in the docs, then build the baseline prototype."

On 29 October, asked about API keys and a spend cap: "Ideally I would love to use Claude Desktop and ChatGPT desktop, or whatever harness it is on for it. Otherwise it kind of defeat the purposes?"

**What changed.**
- **The design was settled.** DESIGN became the baseline (version 3.4 after the route change).
- Design questions are decided by published research, and each research pass ends in a decision. The owner is not asked to react to mock-ups or choose between designs. Their part is the goal, go-aheads, and inputs only they can give.
- Tests use published benchmarks, automatic checks and measures from normal use, instead of the owner's blind picks.
- Hidden model calls run on the owner's own plans through Claude Code and Codex headless, with no API keys. The API route stays as an option.
- The owner also asked that identifying details of their chats, such as a company name, stay out of the public repository. They were removed before anything was pushed.

## Chapter 9. The build (4 November to now)

**What happened.**
- **Step 1, the measurement harness, and Stage 0 (4 Nov).** These are the baselines without Northstar, on the owner's plans.
  - The judge test passed.
  - On LongMemEval's development set: no history 0%, keyword search 72.5%, a search agent 92.5%, the evidence 100%.
  - Reading the whole history reached the ceiling at about 143,000 tokens a question.
  - So the bar was recalibrated once, before any held-out result: Northstar must close at least half the gap to the ceiling. Its room is in judgment-heavy questions (who said it, how views changed), in tokens read per question, and in histories longer than the window.
- **Step 2, the core (4 Nov).** Six SQLite stores, an append-only event log, a write gate that is the only writer of memory, and 25 invariants.
- **Step 3, capture for Claude Code (7 Nov).** Hooks, a spool, an ingester, secret removal and a scope gate. The owner's saved sessions were imported: 71 sessions, 3,133 messages, 2 secrets removed. Capture was installed in the owner's Claude Code on 29 November.
- 3,153 tests passed on 7 November. No test calls a model or touches real data.

**Process lessons from the build.**
- **Ask before committing; never push without asking.** On 4 November, automated build runs made five commits nobody had approved. They were soft-reset, keeping every file, so the owner could decide. Since then every automated run is told not to commit or change history.
- **Plan limits are real.** A build run was cut off by the plan's session cap. Big runs now go in small stages that can resume, prefer a cheaper model for routine building, and state their token cost first.
- **Never touch the real data root by accident.** Twice a run left empty files in the real Northstar data folder. Every manual command now sets a throwaway `NORTHSTAR_HOME` first.

---

## What the owner keeps saying

These patterns run through the whole record. They are a good test for any next step.

1. **A system, not a practice.** No rituals or required reviews. The AI does the maintenance; the owner's corrections are optional.
2. **Don't change the goal; ask.** The WHAT is the owner's. Challenge the HOW.
3. **"My knowledge", not AI explanations.** What the owner thought, decided or adopted, with its why, pointing to work they did. Not a glossary, not a textbook.
4. **Give memory; don't change behaviour.** Plain facts the AI lacks. No rules, no memory talk, no assumed context, no lessons carried across projects. Never at the cost of a fresh, strong answer.
5. **Live inside the AI already in use.** No separate AI, keys or bill unless there is a stated reason.
6. **A cited product is an analogy.** Read it for the positioning.
7. **Research decides, then measure.** Deep, published evidence first. One person's reactions should not shape a design meant to generalize. End research in a decision.
8. **Each look costs attention.** Explain in one line what the owner is doing and why. Don't repeat a round on the same material.
9. **Dynamic over hard-coded.** Settings with defaults where the effect is unknown.
10. **Keep control and privacy.** Ask before commits and pushes. Personal data never goes in the repository. Watch the token cost.

---

## Where things stand (11 December)

| Area | State |
|---|---|
| Design | Settled: DESIGN v3.4 and MEMORY-ARCHITECTURE, approved |
| Step 1: measurement harness | Built; Stage 0 has run |
| Step 2: core | Built and tested; nothing writes memory into it yet |
| Step 3: capture for Claude Code | Built, sessions imported, installed since 29 Nov. This page did not check how much it has captured since. |
| Steps 4 to 8: maintenance, memory, focus, overview, robustness | Not built |
| Codex and chat-app connectors; Windows | Not built |
| Repository | All work on `master` on GitHub |

**Problems still open from the probes.** Each one lands in a later build step.
- **What is worth keeping** (the value threshold) was never solved: models agreed with the owner at chance level. Maintenance (step 4) has to decide it.
- **When focus should speak** was never found by a watcher. The best simple signal was a new day. Focus (step 6) starts from the design's default moments and is measured.
- **Whether memory makes answers better** is not yet shown. The owner preferred no memory in most blind pairs, and with a 2026 model whole-history reading is already at the ceiling on today's benchmarks. Northstar's measurable room is in attribution, how views changed, tokens per question and histories longer than the window.
- **The phone's place** in the platform order: the owner has not decided.

---

## Choices for the next step

| Option | What it is | Size | Why |
|---|---|---|---|
| A. Close the Stage 0 follow-ups | Put the gap-closure bar into the report code (it still applies the old "10 points above" bar). Audit the six pilot probes that failed even with the evidence, using the other model family. Tighten the judge on partial answers (28.6% accepted). Show plan usage in the report. | Small | Until these are done, no "with Northstar" result counts |
| B. Refresh the baseline from normal use | Run `eval normal-use` on the sessions since capture was installed. Northstar gives no memory yet, so these weeks still count as "before". | Small, no model calls | More baseline weeks at no cost |
| C. Build step 4: maintenance | Extract, integrate, refresh, check, rebuild and log. The index and overview builders. The weekly restructuring and the scheduled job. The value threshold has to be decided here, by research. | Large, uses plan limits | The critical path: nothing gives a chat memory until it exists, and steps 5 to 7 depend on it |
| D. Decide the phone's place | One answer from the owner | Tiny | The only design question still open |

**Recommendation: A and B first, then C.** A and B are small. They make every later comparison count, which is what the 28 October decision ("build a baseline, then improve it by measuring") depends on. Then start maintenance in staged parts, each tested and checked before the next. Begin with a research pass on the value threshold that ends in a decision, since the probes left it open. D can wait until the connectors after step 8.
