# TUI tabs: design

Date: 2026-12-28 · Size: project, one PR · Status: draft, waiting for the owner's approval

Decisions marked **(call)** were made by the author of this spec. Everything else was decided by the
owner in the brainstorm. The approved look is mockup v2, "0, on the side":
`.superpowers/brainstorm/84690-1798481902/content/tabs-v2.html` (local, not committed).

## Intent

Settings, facts and evidence are hidden today: each opens over the dashboard with its own key, and only
one can be seen to exist at a time. The owner wants to see everything the tool has, and to add evidence or
change a setting without leaving what they were doing. The tabs also teach: their order is the order of
the work, so a new user can read the flow from the bar and see which step is theirs to do next.

## Goals

- One tab bar, always on top, with every part of the tool one key away.
- The bar shows the steps in order, and which are finished.
- A new user is led to what is missing, and learns why the dashboard waits for it.
- An Info page explains the tool, and shows what the CV will look like.
- A new user without a Voyage key can open the app, and is shown with pictures how to get one.
- Switching tabs never loses typing, a cursor's place, or the open CV.

## Non-goals

- The Claude models in Settings. Next PR, with its own short discussion.
- Working without a Voyage key, or typing the key inside the app. The key stays required (see "Approaches").
- Changing the embedding model. See "Before this PR".
- Changing what the settings, facts, evidence, polish or review screens do inside.
- A tab bar on the command line, a mouse-only feature, or tabs the user can reorder.

## Anti-goals

It has failed, even if it works, when typing is lost by a switch, when a digit meant for a field changes
the tab, or when an owner with a finished profile meets a message meant for a new user.

## The bar

```
 1 Settings  ›  2 Facts            ›  3 Evidence   ›  4 Dashboard          ›  5 Review    │ 0 Info
 ✓ all set      ✓ 3 jobs, 1 degree    ✓ 8 stories     1 running, 2 ready       Lumen Labs  │ how it works
```

- Two lines: the number and name, then what is in the tab. Arrows between the steps. Info is apart, on the
  right, behind a line: it is not a step, so it has no mark and no arrow.
- The open tab has the accent colour, a lighter ground and a line above it. ✓ is green and ✗ is red.
- Dashboard is gray until settings, facts and evidence are finished. Review is gray while no CV is open. Gray tabs
  still open.
- **Too narrow for two lines (call):** one line, with names and marks only: `3 Evidence ✓`. The builder
  picks the width, by measuring the longest texts.
- **Unsaved typing (call):** a dot after the name, `3 Evidence •`, on Facts and Evidence.

| Tab | Second line |
|---|---|
| Settings | `✓ all set`, or `✗` and what is missing: `✗ no Voyage key`, `✗ no claude` |
| Facts | `✓ 3 jobs, 1 degree`, or `✗ add a job or degree` |
| Evidence | `✓ 8 stories`, `✗ no story yet`, or `✗ saved, not in use yet` |
| Dashboard | `finish step 1`, `2` or `3` while gray (the first unfinished one); then `1 running, 2 ready`, leaving out a zero; `paused` when it is; `no postings yet` when there are none; `nothing waiting` otherwise |
| Review | the company of the open CV, else its title; `no CV open` |
| Info | `how it works` |

"Ready" counts postings in the state `ready`, which wait for a review.

## When a step is finished

- **Facts:** the saved profile has at least one position or one education entry. `init` already writes a
  valid profile with neither, so "the file loads" would show ✓ before anything was filled in. A degree
  alone counts, so a student with only projects is not locked out.
- **Evidence:** at least one story is saved, and the saved stories could be loaded for searching.
- **Settings:** nothing the run needs is missing: the Voyage key, and `claude` on the PATH or the Anthropic
  key in API mode. Every other setting has a default. With `--fake` it is always finished, because nothing
  is called.
- **A story saved but not in use (call).** A story is used only after it was made searchable, which needs
  Voyage. When that fails (offline, a refused key), Evidence says `✗ saved, not in use yet` and not
  `no story yet`, and the dashboard gives the reason in place of "write one story". It is tried again when
  the files are next checked, as today, and `ctrl+r` on Evidence tries at once. With stories already in
  use, the mark stays ✓ and the notice of today is enough.
- **With no key, a saved story counts (call).** The user has done that step. Settings carries the ✗, so one
  missing thing is never shown as two.
- What counts is what the running session holds, not what is typed. So a mark changes after a save has
  been reloaded. For keys it is what the running clients were built with: the settings screen rereads
  `.env`, and must not show ✓ while the clients still have no key.

These rules are pure functions with no widget, tested without a terminal.

## Keys

- `0` to `5` switch tabs, from every tab and from a screen opened inside one (a fit result, a failed
  posting, the polish screen). Clicking a tab does the same.
- In a field, a digit is text. `esc` leaves the field, and then digits switch.
- While a box is open over a tab (a question, the paste box, a picker, a read-only posting), digits and
  clicks on the bar do nothing.
- `f`, `v` and `s` on the dashboard go away: the numbers replace them. `1` and `2` as profile tabs go too.
- **Links in review:** `1`-`9` opened them. Now `enter` or a click on a line opens its link; a line with
  several links, such as the contact line, asks which in the existing picker. The side panel says so.
- **`esc` on a tab (call):** leaves a field. With no field focused it goes to the dashboard from Review,
  as today, and does nothing on the others.
- **`q` (call):** quits from every tab when no field is focused. If Facts, Evidence or an open polish
  holds unsaved typing, it asks first, naming where. `ctrl+q`, which works inside a field, asks the same.
- Each tab's key line drops the keys that are gone and begins with `0-5 tabs`.

## Where the app opens

| Profile | Opens on |
|---|---|
| Neither facts nor evidence finished | Info |
| At least one of them finished, and a step is missing | the first unfinished step, in tab order |
| Settings, facts and evidence finished | Dashboard |

When the last step is finished while the app runs, the user stays where they are. The Dashboard tab lights
up and a notice says `ready: press 4 to paste a posting`. Jumping there would take a half-written story
off the screen. The notice shows only on the change from unfinished to finished.

## The dashboard before it is ready

```
  Almost there. Finish these before you paste a posting:

      ✗ Settings   add your Voyage key      press 1
      ✓ Facts      1 job, 1 degree
      ✗ Evidence   write one story          press 3

  Postings are checked against your evidence. With none, every requirement would look like a gap.
```

- `n` says the same in a notice and opens nothing. This now covers every unfinished step.
- **Postings are never hidden.** If there are any, the list stays, with the message above it. They can be
  opened, read and removed.
- **(call)** The queue holds while there is no evidence in use, as today, and now also while a key or
  `claude` is missing: otherwise every waiting posting would run and be marked failed. Missing facts stop
  new postings, not ones already queued.

## The Voyage key

Decided by the owner on 2026-12-28: the key stays required, the app opens without it, the dashboard waits
for it, and the instructions have screenshots.

**Starting without it.** Today `lazyapply tui` stops with one error line: `cli/tui.py` calls `build_deps`,
which builds the Voyage client, which refuses an empty key (`embed/voyage.py`). `init` writes an empty
`VOYAGE_API_KEY=`, so a new user meets that error before anything else. Now the app opens with no Voyage
key, and with no Anthropic key in API mode. Nothing that needs a missing client is called. **(call)** A key
that is refused, or being offline, does not stop the start either: it becomes "saved, not in use yet".
Every other command keeps its error line.

**On the Settings tab,** above the settings, only while the key is missing:

```
  ✗ Voyage key missing. It lets Lazy Apply search your stories by meaning.

    1  Sign up or log in at dashboard.voyageai.com            w opens it
    2  Open API keys and press "Create new secret key"
    3  Copy the key into ~/LazyApply/.env after VOYAGE_API_KEY=
    4  Quit with q and start lazyapply again

    g  the same steps with pictures
```

- `w` and `g` open the browser. They work only while the panel shows; `g` also works
  on Info, always (owner, 2026-12-28). **(call)** A terminal cannot show
  the pictures well, so they live in a page of the repo, which is public.
- The panel names the real path of `.env` when the home folder was moved.
- A missing `claude` or Anthropic key shows the sentence `checks.py` has for it, in the same place.
- The app never shows, asks for or writes a key.

**The guide page** is `docs/voyage-key.md`: the same four steps, one picture each, linked from the README
and from `EVIDENCE.md`'s setup text if it mentions the key. It also says, with a link to Voyage's own page
and the date it was checked, what using it costs, and that Voyage's FAQ describes an opt-out from training
on the data sent, which needs a payment method. A person sending career stories should know that.

**The pictures** are taken with Playwright by a script beside `docs/images/build.py`, not by hand:

- Checked on 2026-12-28: the login page can be taken with no account; everything after it is behind sign-in.
  So the script opens a visible browser with an empty scratch profile, waits while **the owner signs in**,
  then goes on. It never reads, stores or asks for the password, and the profile is deleted at the end.
  Google may refuse to sign in inside an automated browser; an email login is then the way.
- Every key, email address, name and organisation is covered with a solid box, not a blur, before the
  picture is saved. The owner looks at each one before it is committed.
- The form for a new key is pictured but not submitted. If the page after it is needed, the key made for
  the picture is deleted at once, by the owner.
- `.env` is pictured from a scratch home with a made-up value.
- Playwright is run through `uv run --with`, with the Chrome already installed, so it is not a dependency.
- The wording above follows Voyage's docs, which name the button two ways. The real page decides.

## Review

- `enter` on a ready or exported posting opens its CV in Review and goes there. The Dashboard keeps its
  cursor.
- Review keeps the last CV opened, with its cursor, until another is opened. It is not remembered after
  a quit **(call)**.
- With no CV open it says: `No CV open yet. When a posting on the Dashboard is ready, press enter on it
  and the CV opens here.`
- **(call)** Removing the posting of the open CV, or sending it back to the queue with `R`, empties Review.
  `R` then goes to the dashboard.
- **(call)** Opening another CV while a move runs on the first is allowed. The move finishes and is stored,
  as it is today after `esc`.
- Fit results and failed postings are not CVs. They open inside the Dashboard tab, and `esc` returns to
  the list.

## Info

Plain text on one page that scrolls. No model, no field. It says that the Voyage key is required, and `g`
opens the picture guide; the steps themselves stay on Settings, in one place. The step names have the tabs' colours, and the
limits are read from the settings in force. Keys are named only where the text needs one.

```
HOW IT WORKS
  You write down your career once. Then you paste job postings. For each one, Lazy Apply
  checks if you really fit, shows why, and writes a one-page CV when you do. You can review
  the CV and change it before you accept it, or let it save the PDF at once.

THE STEPS
  1 Settings    Where CVs are saved and how strict the check is. The defaults are fine to start.
                You must have a Voyage key: without it no posting can be checked.
                Press 1 to see how to get it, or g for the steps with pictures.
  2 Facts       Name, contact, jobs, degrees. Copied to the CV as written.
  3 Evidence    Short stories about work you did. One is enough to start; more give better matches.
  4 Dashboard   Press n and paste a posting. It is checked in the background.
                Closed until you finish Settings (the key), Facts (one job or degree) and
                Evidence (one story), because postings are checked against them.
  5 Review      Read the CV, change a line if you want, and export the PDF.

HOW IT DECIDES
  Claude lists what the posting asks for and compares it with your stories. Then fixed rules,
  not Claude, count the matches: you need 80% of the must-haves and a score of 70. You can
  change both in Settings.

WHAT THE CV LOOKS LIKE
  ┌──────────────────────────────────────────────────────────────────────────┐
  │                                 Dana Levi                                │
  │      dana.levi@example.com | 054-555-0137 | LinkedIn | GitHub | Website  │
  │                                                                          │
  │ Summary                                                                  │
  │ Full-Stack & AI Engineer with 8+ years of experience…                    │
  │                                                                          │
  │ Experience                                                               │
  │ Northwind Trading | 2022 - present | Senior Full-Stack Engineer          │
  │  • Rebuilt the trading dashboard in React and TypeScript…                │
  │ Orchid Labs | 2018 - 2022 | Software Engineer                            │
  │  • …                                                                     │
  │                                                                          │
  │ Education                                                                │
  │  • Technion | 2018 | B.Sc. Computer Science                              │
  │                                                                          │
  │ Projects                                                                 │
  │ Lazy Apply | GitHub                                                      │
  │  • …                                                                     │
  │                                                                          │
  │ Hobbies                                                                  │
  │ Bouldering, long-distance cycling, and restoring film cameras.           │
  └──────────────────────────────────────────────────────────────────────────┘
  Name, links, jobs and dates come from Facts. The summary and the lines under each job are
  written for the posting, from your Evidence. A section with nothing in it is left out.

QUESTIONS
  Why must I have a Voyage key?     Voyage finds the stories that match a requirement, even when
                                    the words differ. Claude then judges them. There is no way
                                    to run without it. You set it up once.
  Can it invent something?          Jobs, dates and degrees come only from Facts. The lines are
                                    checked against your stories.
  It says I don't fit, but I do.    Look at the gaps. If you have done it, add a story, then
                                    press r on the posting.
  How do I write a good story?      Say what you did, with what, and what changed. Then press p
                                    and Claude helps you word it.
  Deep or quick?                    Deep waits for your review. Quick writes the PDF at once.
  Where is my data?                 In ~/LazyApply on this computer. Text a step needs goes to
                                    Claude, and to Voyage for search.
  What does it cost?                It uses your Claude subscription, unless you set it to use
                                    the paid API. Voyage charges very little for search.
```

- The sample is the fictional Dana Levi, labelled as an example, never the user's own facts. Its sections,
  their order and the way dates are written must match `cv.html`; the builder corrects the sketch where it
  differs, and a test compares the section names and order with the template. The CV prints no job title
  under the name: the title opens the summary.
- **(call)** On a terminal narrower than the sample, its lines are cut and not wrapped, which would break
  the box.

## Approaches

- **Each tab keeps its own screen (picked by the owner).** Textual's *modes* hold one stack of screens per
  tab and switch between them. The screens stay screens, and typing stays because nothing is closed. A
  throwaway test on Textual 8.2.8 confirmed it: typed text survives a switch, a digit in a focused field is
  text, and digits do nothing under a `ModalScreen`. The cost is a bar on every screen, and messages that
  must reach every tab.
- **One screen with panels.** One bar and nothing to keep in step, but the dashboard, settings and review
  would be rewritten from screens into widgets, along with their keys and tests, for the same result.
- **Open each tab again on every switch.** Ruled out: it loses typing.

For the Voyage key, on 40 fictional stories and 41 requirements (a small set, written for this test), the
right stories found in the top three:

| Search | Found |
|---|---|
| `voyage-3-lite`, today's model | 95% |
| `voyage-4-lite` | 98% |
| best local model tried, 430 MB | 88% |
| best simple model, run by about 30 lines of our own code, 131 MB | 74% |
| word matching | 56% |

- **Key required (picked by the owner).** One way to run, and the best matching. Each user makes an account.
- **Key optional, sending Claude every story when there is none.** Two ways to run and to test, and not
  measured. Can be added later without redoing the tabs.
- **A local model.** Ruled out by the table: a story not found becomes a false gap.

## What the build must handle

Found in the code on 2026-12-28, `main` at `ac2b6bb`.

- `app.py` reaches screens by looping over `self.screen_stack`, which holds only the open tab's screens. A
  settings change, a reload, a finished move, a finished polish and a queue change must reach every tab, so
  the app needs its own way to list them that does not use Textual's private names.
- `ProfileScreen` splits into a Facts and an Evidence screen. `FactsPane` and `EvidencePane` already hold
  the work, but the evidence pane reads the profile the facts pane shows, saved facts may move evidence
  files, and both check the files when the terminal is focused again. Each must keep working across two
  screens, and coming back to a tab must check its files as coming back to the screen does today.
- `SettingsScreen` reads the file when it opens, so a hand edit is seen. It now opens once, so it must read
  again each time its tab is opened, unless a field is open.
- **A Facts save under an open story (call).** With tabs, a job can be renamed or deleted on Facts while its
  story has unsaved typing or an open polish on Evidence; today the polish screen covers Facts. Saving the
  story would then be refused and the typing lost. So a Facts save that would rewrite or delete that
  story's file is refused, naming the story: `finish or leave "Order pipeline" on Evidence first`. Other
  Facts saves go through.
- Facts typed and not saved must survive a reload that follows an evidence save, as today.
- `ReviewScreen` is built for one job. Review needs an empty state and a way to change the job.
- `open_posting`, the reviser's busy check and `Finder`'s waiting window must behave when their tab is not
  the open one.
- `build_deps` builds every client at once. Starting without a key needs clients that are absent or refuse
  only when used, without weakening the error the other commands give.
- `NO_EVIDENCE` says `press v`; every sentence that names an old key changes.

## Tests

- The rules for finished steps, the bar's texts and the opening tab, without a terminal.
- Each promise under "Keys", and that typing, cursors and the open CV survive a switch.
- Each message above reaches a tab that is not open.
- A new user's whole path: Info, facts, evidence, the notice, the dashboard.
- Starting with no key, with a refused key and offline: the app opens, the right tab carries the ✗, a queued
  posting waits and is not marked failed, and no key appears in any text.
- Info shows the limits in force after a settings change.

## Docs

README text and screenshots (`docs/images/build.py` presses `f` and `2` today, and gains Info), `CLAUDE.md`
structure and roadmap, the new `docs/voyage-key.md`, and any `.claude/rules` line the change makes wrong.

## Before this PR

The move from `voyage-3-lite` to `voyage-4-lite`, decided by the owner on 2026-12-28, in a small PR of its own.
Voyage's pricing page gives every account 200 million free tokens for it and none for `voyage-3-lite`, and it
did better above. It has a different vector size, so it touches the Qdrant collection, the caches and the price
table. The guide page describes the new model.

## After this PR

- The Claude models in Settings.

## Left to the builder

Module names, how the bar is shared, the width of the narrow form, the exact spacing, and the order of the
work, within the project's review gates.
