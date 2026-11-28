# Academic Workload Planner

## Project goal

Build a semester-scale Python prototype that imports Canvas assignments,
estimates their required completion time, and schedules study sessions
before their deadlines.

## Technology stack

- Python (project .venv) and Streamlit 1.66.0
- pytest, including Streamlit AppTest
- Canvas REST API; Google Calendar REST API and Google OAuth SDKs
- Native macOS Keychain through keyring; private local JSON preferences/receipts
- SQLite/SQLAlchemy, custom prediction training, and public/multiuser hosting are deferred

## Development priorities

1. Preserve the tested local Canvas-to-schedule-to-reviewed-Calendar workflow.
2. Next requested work: incremental LLM-assisted duration estimation, retaining the
   rule-based baseline/fallback and independent student duration adjustments.
3. Selected local Qwen3:4b through Ollama; automatic selected-Canvas estimation, PDF preparation
   and private local result reuse are connected to the UI. Use mocked responses/synthetic data
   for agent tests. Do not transmit private assignment
   data to a hosted model or install/download models without the user's authorization.
4. Evaluate estimates against actual active completion minutes before claiming improvement.
   No completion-time dataset or personalized trained model exists yet.
5. Defer database, broader calendar reconciliation, multiuser OAuth, and public deployment.

## Coding guidelines

- Keep API, database, scheduling, and interface logic in separate modules.
- Use type hints and clear function names.
- Write tests for scheduling behavior.
- Never commit API keys, tokens, or OAuth credentials.
- Explain significant architectural changes before implementing them.
- Prefer small, focused changes that can be tested independently.
- Do not add a new dependency unless it is necessary.
- Do not replace working code without explaining the reason.

## Learning requirement

This is a student capstone. Explain important code and design decisions
so that the student can understand and present the work independently.
Do not implement large features without breaking them into understandable
steps.

- Eric understands object-oriented programming but is learning Python syntax.
- Explain new syntax, design choices, and test results in beginner-friendly language.
- Follow the scope of the current requested step; do not implement later milestones
  merely because they appear in the plan.
- Prefer tests that describe expected behavior before implementing a new component.

## Session continuity

At the start of a new task, read this file, `README.md`, the current-status and
next-task sections of `docs/project-plan.md`, and recent entries in
`docs/development-journal.md`. Inspect the relevant source, tests, and Git status;
verify documented status against the code. Preserve existing user changes.

Keep stable working instructions here, setup and usage in the README, design and
remaining milestones in the project plan, and dated outcomes in the journal.
Record decisions separately from exploratory ideas. Update these documents at
milestone boundaries when requested; do not rely on previous chat history alone.

## Current checkpoint — November 16, 2026

- November 23: title-based Canvas classification for the original six types; 859 tests pass.
  Explicit quiz/discussion metadata wins, then conservative whole-word title hints; mixed/weak
  signals remain unknown. Only titles, no HTML description inference. rule_based_v1/default
  minutes unchanged; Qwen primary and student overrides independent. See assignment_classification.py.
- Completed: validated `Assignment` dataclass, four synthetic JSON records,
  `load_assignments()`, and model/loader tests.
- Completed: `DurationEstimate`, `rule_based_v1` type-based estimation, and tests
  (79 total passing cases).
- Completed: frozen scheduling input/output models and per-assignment minute accounting
  (173 total passing cases).
- Completed: `build_schedule()` earliest-deadline-first baseline, session splitting,
  dated availability, daily limits, explicit remaining work (194 total passing cases).
- Completed: step 6 failure messages and independent constraint audit
  (219 total passing cases).
- Completed: first local Streamlit page, weekly availability expansion, session-local
  duration adjustments, preferences, session tables, and warnings (253 passing cases).
- Standalone pipeline demo deferred by user request; the page now connects the core modules.
- Completed: read-only Canvas client, all-page retrieval, conversion, status display,
  course/assignment selection, and explicit local import controls (347 passing cases).
- Completed: readable dates/AM-PM controls and optional token persistence in native
  macOS Keychain via keyring (376 passing cases). Never prefill saved tokens in widgets.
- User showed a real Canvas import; agent tests use synthetic records and mocked storage.
  Enter replacement tokens privately in the local app. Never copy tokens into source or tools.
- Completed: step 3 Canvas scheduling path, current editable Canvas planning dates,
  separate historical sample dates, and locally saved duration edits (401 passing cases).
- Canvas minute preferences live in Git-ignored `.local/duration_adjustments.json`;
  no credentials or assignment content belongs in that file. No full database added.
- Completed in code/tests: step 4 local Google OAuth, Keychain renewal/reconnection,
  and explicit dedicated-calendar creation/access (444 passing cases). First live Google authorization remains
  a user action; the user subsequently reported local connection working.
- Google uses a Desktop client at ignored `.local/google_oauth_client.json`, the
  calendar.app.created, calendar.calendarlist.readonly, calendar.events.freebusy scopes,
  and OpenID identity to preserve the calendar only for the
  same verified account. Do not print client configuration, tokens, or callback URLs.
- Completed in code/tests: calendar-aware scheduling and explicit preview/approval export
  (484 total passing cases; mocked Google verification).
  Busy time is subtracted before calling the unchanged scheduler. Future owned bookings count
  toward assignment and daily minutes. Primary/planner plus selected extra calendars are checked.
- Stable event IDs, ownership markers, and ignored owner-only `.local/calendar_exports.json`
  protect retries/restarts. Uncertain attempts require explicit recovery; no automatic retry.
- Old Google consent requires Authorize Google again for new calendar-list/freebusy scopes.
  No personal event titles are read. Normal Calendar events only; Google Tasks is out of scope.
- Completed: local reload preferences for last mode, Canvas site/current class IDs,
  automatic saved Canvas reconnection/fresh import, and noninteractive saved Google resume
  (499 total passing cases). Ignored owner-only .local/planner_preferences.json has no secrets.
  Tests must isolate this path; never exercise real saved connections in automated checks.
- Disconnect disables automatic reconnection; class choices remain saved. First connection
  after upgrading enables resume. Google auto-resume must never launch browser OAuth.
  Plans and export approvals are not persisted. No automatic calendar writes on page load.
- Undated assignments now offer only Manual deadline or Do not schedule (512 passing tests). Module/week
  planning, metadata lookups, and priority staging were removed at the user's request.
  Legacy week/module preferences load as skip; preserve manual deadlines/classes/connections.
  Real Canvas deadlines take precedence. Core scheduler, estimator, Roll Call exclusion,
  and reviewed Calendar export remain. Preserve Select Classes to Import wording.
- Generate/Preview automatically recognize missing/cancelled confirmed Google exports
  (533 total passing tests).
  Recheck remote absence, retain deleted receipt history, and use new deterministic stable
  replacement IDs. Preview marks free future sessions ready; exports still require approval.
  No separate deletion confirmation needed. Existing matching events never duplicate, moved
  events stay protected, read failures fail closed, and old approvals cannot send replacements.
  The obsolete deleted-session review panel and manual service were removed. Keep Review
  unfinished exports for pending/uncertain attempts; never clear the ledger as a workaround.
- November 18: LLM steps 1–4 complete with mocked UI verification; 804 passing cases.
  Usable PDF text with graphics/reference warnings now reaches Qwen; hard missing/unreadable
  PDF content still falls back. Prompt sufficiency_v3/preparation v4 invalidate old judgments.
  Supplied Homework #10 PDF extracted locally; actual Canvas retrieval failure remains unverified.
  Use safe categorized retrieval diagnostics, skip identified non-PDF bodies, and retain the
  bounded 16,000-byte combined prompt cap. HTTPS/443 *.canvas-user-content.com file storage
  is supported without forwarding Canvas tokens; actual private retrieval needs user verification. No private coursework sent to Qwen by the agent.
  PDF-linked work runs first; per-task timeout does not disable later tasks. Specific fallback
  notes appear in adjustment help. No OCR/visual understanding or private-file verification claim.
  Canvas API/PDF HTTPS contexts augment default trust with certifi (missing default Python
  CA file caused connection errors). Keep hostname/certificate verification enabled.
  Step 3 uses pypdf==7.1.0, description-local discovery, course-scoped
  metadata, bounded in-memory downloads and isolated text extraction. Redirects never receive
  Canvas tokens. Tests use synthetic PDFs/mocked retrieval; no live private file verification.
  Fictional live paired-content check declined missing worksheet and estimated supplied
  problems; no measured accuracy claim. Default thinking off; v2 sufficiency prompt. See
  docs/llm-estimation-handoff.md and project-plan.md sections 12/21/22 for configuration and
  observed model failures and PDF limits/conservative gaps. Canvas estimation is automatic;
  sample mode stays rule-based. Untouched planning minutes follow estimates; student edits
  remain independent. Cache: ignored owner-only .local/estimation_cache.json (7 days/500
  entries/2 MB), no raw PDFs/descriptions/prompts/tokens; explanations are private. Tests must
  isolate its path and block real Ollama/file transports. Ordinary reruns reuse work; fresh
  imports recheck PDFs and retry transient failures. Stop for local user review/evaluation;
  no private live verification by the agent. Automatic reconciliation remains deferred.
- No full database exists; database work remains deferred.
- Local qwen3:4b installation/API verified with synthetic requests only. No downloads or
  hosted inference. Reproduce only explicitly via scripts.check_ollama_estimation; default
  pytest must stay offline. Known essential content gaps override model confidence.
- Use the project's `.venv`; avoid installing dependencies into Anaconda/global Python.
- Run tests from the repository root with `.venv/bin/python -m pytest -v`.
- Do not run test files directly through Code Runner; use pytest or VS Code Testing.
