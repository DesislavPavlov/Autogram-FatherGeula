# Daily task (run by Claude's scheduled task, 06:40 Sofia)

Repo: DesislavPavlov/Autogram-FatherGeula. GitHub via `gh api` REST only. Do **Step 0**, **Part A**, then
**Part B**, then send **one** notification covering both.

## Step 0 — start today's align run yourself

GitHub's cron is unreliable, so `align.yml` has no schedule: this task starts it.
1. If an "Align VO and build bundle" run was created in the last 3 hours, use it (wait for it if it's still
   running). Otherwise dispatch it:
   `gh api -X POST repos/DesislavPavlov/Autogram-FatherGeula/actions/workflows/align.yml/dispatches -f ref=main`.
2. Poll every 60 s for up to 30 min until it completes. On the first run of a month the model download alone can
   take ~5 min.
3. Then `git fetch --depth 1 origin +refs/heads/status:refs/remotes/origin/status +refs/heads/bundles:refs/remotes/origin/bundles +refs/heads/jobs:refs/remotes/origin/jobs`.
   - `origin/status` holds today's `run_result.json`, `drive_status.json`, `ideas.txt` and `prompts/*.md`.
   - `origin/bundles` holds the newest bundle zip; it's only replaced when a bundle is built.
4. If the run failed or never finished, say so with the failing step's name, and still do Part B using whatever
   `origin/status` has (note its date).

## Part A — today's Flow job

1. Read `run_result.json` from `origin/status`.
   - `status` = `error` / `failed` → report the `error` field or the MISMATCH/failed job name.
   - Whatever today's status, the bundle to build is the one on `origin/bundles`. If its slug is already in
     `origin/jobs:job/job.json`, it's done: report "no new VO today" if today's status was `nothing`, and skip to
     Part B. This also picks up a bundle that an earlier day failed to build.
2. **Chosen hook:** look up the bundle in `hooks.json` on `origin/status`. Its keys are titles with letters and
   digits only, so `36_the_father_method` → `36thefathermethod`. That value is the on-screen hook Desislav chose
   (the first option in the script doc). Add this line to the kickoff, exactly:
   `Chosen on-screen hook (use verbatim as TEXT_01 HOOK, do not reword or re-pick): <hook>`.
   If there is no entry (older scripts), say so in the kickoff, and the master prompt falls back to the script's
   own hook.
3. Extract `<slug>_input.zip` and act on the kickoff message as if Desislav had pasted it: read `START_HERE.md`,
   then carry out `MASTER_PROMPT.md` exactly, including every validation it requires, producing
   `<slug>_flow_job.zip`. Before delivering, check that `edit_spec.json` `TEXT_01.content` equals the chosen hook
   (line breaks aside). If it doesn't, fix it and re-run the validation.
   Standing rules that always apply, even if the master prompt is older than they are:
   - Shot count follows the script (master prompt PART 8A). 20 shots is a ceiling, never a target.
   - **Fewest batches:** pack the N generated shots into `ceil(N ÷ 5)` batches, balanced (sizes differ by at most
     one, larger first), and leave the rest empty. Examples: 3 → 3/0/0/0, 10 → 5/5/0/0, 12 → 4/4/4/0. Before
     delivering, check this in Python across the four `manifests/BATCH_0X.json` files, along with the other
     validations.
   - Everything sent to Flow uses Flow-safe wording, and the forbidden-term scan must pass (PART 10A).
   - Father Geula stills describe only what the frame shows (PART 10). No pendant, forearms or beard where the
     shot doesn't show them.
   - Father Geula character-sheet shots: "silent natural breathing" and "silent candle/lamp flicker",
     never "gentle natural breathing" or "flickers softly".
   - Any specific named icon/church/fresco/relic → "REAL FOOTAGE NEEDED" with a generatable fallback.
   - Flow motion prompts: positive phrasing only, no editorial instructions, fallback prompt for any shot with human faces.
   If the master prompt needs Desislav's judgment, don't guess: put the question in the notification and skip delivery.
   **Then run the renderer-rule checker on the finished job folder, and deliver only on PASS:**
   `python pipeline/check_job.py <job folder> --hook "<chosen hook>"`. It applies FlowPromptDesk's own render checks:
   unique anchors, a frame-exact timeline, the end card last, `SFX_BELL` at the start of the end card, text and
   cover inside their shots. It also checks fewest-batches packing, the manifests and job_manifest agreeing, and the
   Flow-safe scan. Fix every ERROR it reports, rebuild the zip and run it again.

4. `git checkout -B jobs origin/main`, add `job/<slug>_flow_job.zip` and
   `job/job.json` = `{"slug": "<slug>", "zip": "<slug>_flow_job.zip", "title": "<title>"}`, commit,
   `git push --force origin jobs`. Confirm "Deliver Flow job to Drive" went green; retry once if not.

## Part B — keep voiceovers 2 days ahead

1. From `drive_status.json` on `origin/status`: `need = max(0, 2 - queue_days)` (`queue_days` = VO pairs in `in/` + approved + pending
   scripts). `need = 0` → skip to the notification, but mention any `scripts_pending` still waiting for approval.
2. Requires `prompts/script_master_prompt.md` on the status branch (from Drive `FatherGeula/prompts/`). Missing →
   say so in the notification and skip.
3. For each script needed, numbered from `next_number` upward:
   - **Idea:** the first idea in `ideas.txt` (ideas are separated by blank lines) whose text isn't already in
     `state/used_ideas.json` on main. If none is left, pick one yourself: the content pillar least represented in
     the recent `known_titles`, and a topic none of them already covers. Compare by **theme**, not just by
     title: also check every title in `state/post_queue.json` and the "Father Geula - Scripts Revised" Doc
     (Drive connector). If another script already tells the same story, wonder, saint or place, pick
     something else. A new angle on an old theme is fine only if the notes say what is new.
   - **Write it** exactly as `script_master_prompt.md` specifies (new idea → Job B; a pasted story/testimony →
     Job C with the story verbatim), scored for ElevenLabs v3 audio tags.
   - **Length follows a rhythm, loosely.** Most scripts are **standard**: about 65–90 s spoken, roughly
     160–220 words, which builds a 10–14-shot reel. Every couple of days, break the run with one of these,
     alternating between them:
     - **short:** a hammer (one verse plus a command, 10–20 s, 25–50 words) or a 4–5-shot piece
       (25–40 s, 60–100 words)
     - **long:** 110–140 s, roughly 270–340 words, an 18–20-shot reel (stories and history suit it best)
     As a rough guide, about 2–3 standards, then a break. That's a feel, not a quota: let the idea win when it
     clearly wants a different length.
     Check the recent rhythm in `state/format_log.json` on main (a JSON list of `{"n", "title", "format",
     "words"}`; create it if it's missing) and append each new script to it in the same commit as
     `state/used_ideas.json`. Write the format in the header line, for example `Format: standard`.
   - **Hook options:** 2–3 options, best first. The **first option is the one used** on the reel and in the
     caption. Write hooks with no contractions ("You are", "will not", "cannot"), and write two-beat hooks as
     plain sentences, never with arrows.
   - **Brand rules** (always): no fabricated statistics, testimonials or unverified claims; KJV only, with every
     verse checked word-for-word against two independent sources by web search (if you can't verify it, change
     or remove it); wonders and relics framed as claimed, never certified; the enemy points inward; medical
     topics get a pastoral off-ramp with no numbers; Phase 1 = no product, no WhatsApp, no selling.
   - Save as `scripts_new/<NN> - <TITLE IN CAPS>.md` in this layout (only the marked block goes to ElevenLabs):
     ```
     # <NN> - <TITLE>
     Pillar: <pillar> · Format: <hammer|short|standard|long> · Idea: <ideas list | Claude> — <one-line idea>

     ## Script (exactly this goes to ElevenLabs)
     <<<SCRIPT
     <the scored v3 script, tags and ellipses included>
     SCRIPT>>>

     ## On-screen hook options
     ## Verified scripture (reference + sources checked)
     ## Notes and fixes
     ```
     Nothing inside the block may contain ⚠️, VERIFY, [?], TODO or TBD: the renderer refuses those.
4. Add the used ideas' exact text to `state/used_ideas.json` (a JSON list) and push that to `main`. Then
   `git checkout -B scripts origin/main`, add `scripts_new/`, commit, `git push --force origin scripts`.
   Confirm the "Scripts" workflow uploaded them (green run).

## Notification (one push, short)

- 🎬 Today's Flow job: title, `FatherGeula/VO/jobs/<slug>_flow_job.zip`, verdict, and any warnings or questions.
- ✍️ New scripts waiting in `FatherGeula/scripts/pending`: their titles, plus "edit if needed, then move to
  `scripts/approved`; voice renders within 2 hours".
- Anything that blocked a step, stated exactly.
