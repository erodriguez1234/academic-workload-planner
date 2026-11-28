# LLM Estimation Handoff — November 28, 2026

## Objective and working style

Eric's next requested milestone is LLM-assisted assignment-duration estimation for the local
Academic Workload Planner. The contract/fallback, local Ollama transport, and backend PDF
preparation, private estimate reuse, and automatic Canvas UI integration are implemented.
Work in small increments:
explain significant files/interfaces and Python syntax before implementing, write meaningful
mocked tests first, and stop after the first focused tested increment for review. Eric knows
object-oriented programming and is learning Python. Do not expand into unrelated milestones.

**Current authorization:** Eric requested step 4: automatic Streamlit estimation and reuse.
It is complete with synthetic/mocked page verification. Stop for user review; do not launch
the owner's saved connections or run private live Canvas/PDF tests without an agreed scope.
The decisions below
replace the earlier undecided-provider and explicit-estimation-button proposals. AGENTS.md
and the README now link the implemented transport and remaining integration work.

Repository: `/Users/ericrodriguez/Capstone/academic-workload-planner`.
Read AGENTS.md, README.md, project-plan.md sections 11–13 and 21–22, recent journal entries,
and relevant source/tests. Inspect Git before editing and preserve all existing changes.
Use `.venv/bin/python`; never global/Anaconda Python. Verify the current 859-test checkpoint
with `.venv/bin/python -m pytest -v`. Verify the latest commit/remote state rather than assuming
that the preceding chat's push succeeded. November 28 pre-commit verification: local and
fetched origin/main both at f7215a3; 859 tests passed in 34.10 seconds. Eric authorized the
current checkpoint commit/push. Personal notes and temporary poster work are excluded and
remain local. Verify the resulting commit/remote state on the next session; further commits
or pushes still require a new request.

## November 23 — title hints for the original six fallback categories

A separate pure classifier infers quiz/discussion/reading/homework/essay/programming from
clear Canvas assignment titles after explicit quiz/discussion metadata is checked. Only title
text is used; conflicting/vague titles and unsupported types remain unknown. Reading Quiz is
quiz; specific types override generic homework. No new defaults: rule_based_v1 remains unchanged,
Qwen stays primary, stable IDs/student edits remain independent. Import caption explains hints.
55 added cases including Streamlit override preservation; 859 total pass. Re-import required
for existing snapshots. No accuracy claim, dependency, private request, commit or push.

## November 18 follow-up — Canvas content-storage compatibility

Fresh import now reports unsupported_location. The adapter omitted the officially documented
*.canvas-user-content.com storage domain; allow HTTPS/443 subdomains with no Canvas token or
cookies, retaining all PDF/redirect/URL checks. Eight regression cases cover direct/redirect
success and hostile variants; 804 tests pass. Preparation policy v4 invalidates old session
judgments. Actual rejected private hostname was not inspected; user re-import must verify
Homework #10. No live private API/model calls or cache deletion.

## November 18 follow-up — supplied Homework #10 PDF

The supplied local PDF extracts all four pages/eight exercises (7,060 characters), with
visual/symbol warnings only. Eric's latest help identifies **file retrieval failure**, not
model rejection; exact Canvas access/download cause still needs the new diagnostic on retry.
No private Canvas requests or real-model transmission of this homework were performed.
File errors now carry allowlisted, safe categories (metadata/download HTTP status, blocked
location, lock, connection and content validation). Non-PDF Canvas file bodies are not
retrieved; identified non-PDF files are warnings rather than hard PDF failures. Notes-page
links were already skipped. Failed actual PDFs still block.
An additional reproducible issue: supplied text + short reconstructed description exceeds
12,000 prompt bytes (12,586). Combined prompt cap is now 16,000 UTF-8 bytes, with no truncation
and unchanged context/output/time limits. Preparation v3 + cap change invalidate prior reuse
keys without deleting private files. Ten regression cases added; 796 tests pass. User re-import
is needed to identify the actual retrieval failure; do not claim it is fixed yet.

## November 18 correction — prefer LLM assessment of usable text

Eric reported all fallback, including a PDF-backed homework. His generic missing-content help
confirms preparation blocked Qwen; the private PDF was not read by the agent. Confirmed code
problem: any issue, including borders/graphics or unrelated links, caused hard fallback.

Current policy supersedes the original all-issues-block policy below: unsupported/embedded
reference links, PDF visual content and suspect symbols are warnings passed alongside usable
text. Preserve HTML image alternative text. Qwen decides whether remaining text establishes
scope; it need not solve every problem to estimate workload. Actual failed/unreadable/scanned/
corrupt/encrypted/overlimit linked PDFs remain hard gaps. No OCR/diagram interpretation.
Specific safe content notes are shown in adjustment help. Valid model insufficiency reasons
are included in explanations (private cached result text); prompt overflow has its own fallback.

PDF-linked work is attempted first, preserving display order. One task timing out does not
disable other assignments; definite model unavailability still does. Existing time budgets
apply. automatic_v2/pdfprep_v2 + sufficiency_v3 invalidate old model-insufficiency cache keys;
do not clear private preferences/ledger/cache to work around this. Six new cases, 786 tests.
Real fictional PDF with graphics/reference link reached Qwen and returned 45 minutes. Private
Homework #10 remains for user re-import/review; no claim its exact blocker is verified.

## Canvas HTTPS repair — November 18

Public tokenless requests isolated a missing Python default CA bundle, not a demonstrated
token problem. tls.py augments default trust with already-installed certifi==2026.10.19;
Canvas API/file openers use verified contexts. No verification disabled/system edits/global
overrides. Tokenless endpoint now reaches expected HTTP 401. Four new tests; 780 total pass.
Streamlit restarted for user retry. This does not establish successful private authentication.

## Implemented increment 4 — automatic Canvas estimation and local reuse

- streamlit_app.py now estimates only selected Canvas assignments through estimation_ui.py
  and automatic_estimation.py, before rendering planning-minute inputs/generation. No separate
  estimate button. Sample mode retains the historical rule-based 390 + 60 minute demo and
  never contacts Ollama. Existing Canvas connection is reused in memory for file retrieval.
- Review your workload retains Original estimate/Plan with columns, adds Estimate source
  (Local Qwen or Rule-based fallback), compact progress/counts and help explanations. No
  background replacement of inputs after generation. Only explicit student edits go into
  duration_overrides/duration_adjustments.json. Untouched Canvas planning minutes follow new
  automatic results; user edits survive new estimates, reruns, imports and browser refresh.
- EstimationSession memoizes all results for the active connection/policy/import revision,
  including transient fallback. Ordinary widget reruns/deselection-reselection do not repeat
  downloads/extraction/model calls. Explicit Import assignments starts a new revision and
  retries transient failures. Missing model or timeout stops further model attempts in that
  revision; task-specific provider errors do not disable other tasks.
- A 30-second per-inference limit and 90-second batch budget are checked between tasks and
  after preparation. Remaining tasks receive explained baseline fallback, not partial model
  output. An in-progress bounded PDF preparation can exceed that soft batch budget; no hard
  90-second page-render guarantee. Progress is shown while synchronous preparation completes.
- EstimateCache stores successful model estimates and model-declared insufficiency for up to
  seven days in ignored owner-only .local/estimation_cache.json. At most 500 entries/2 MB,
  strict validation, atomic 0600 writes and corruption preservation. No raw description,
  title/course fields, IDs, PDF bytes, prompts, reasoning traces or credentials are stored;
  explanation text is stored and may itself contain private academic details. Treat as private.
  Known missing files, timeouts, unavailable model and other transient failures are session-only.
- Durable keys hash Canvas connection scope, assignment source/type, configured model/prompt/
  preparation policy, labeled extracted text/issues and PDF byte digests. Token never enters
  provider data or disk; only opaque derived keys are stored. Re-import/fresh browser imports
  re-download/re-prepare linked PDFs to detect changes at unchanged URLs, then reuse model
  output if unchanged. No document retrieval on ordinary reruns. Same-tag model-weight
  replacement is not independently detected; policy bump/TTL handles that uncommon case.
- Changed source/document/result signatures invalidate old plan review even if planning
  minutes are unchanged. Existing explicit Generate, Calendar preview/approval, duplicate
  protections and unfinished recovery remain. Estimation performs no Calendar operations.
- Cache read/write failure warns and keeps session estimates usable; a corrupt file is not
  overwritten. Disconnect clears session estimation state, not durable result history or
  independent duration preferences. No automatic retries on widget changes.
- Tests first failed with missing modules. 34 new cases cover cache isolation/permissions/
  expiry/atomic failure, source/policy/account/PDF invalidation, outage/retry/budget handling,
  actual AppTest widgets, PDF bridge, student edits and persistence. Full suite: 776 passed.
  Test fixtures isolate cache paths and block real model/file transports across the suite.
- No new dependencies or private live/model/API tests in step 4. Earlier synthetic live
  Ollama checks remain separate evidence. Next: user review in local app, with real-account
  PDF verification still unperformed by the agent; then evaluation against actual active time.

## Implemented increment 3 — PDF discovery, retrieval and preparation

- `assignment_documents.py` parses only the current Assignment.description HTML. It retains
  assignment identity, link labels and nearby context; verifies site/course against stable
  Canvas assignment ID; recognizes same-origin /files/ID and course/API variants even without
  .pdf suffixes. No title matching or course-wide file search. Deduplicates retrieval by file
  ID within one assignment while preserving link contexts. Scripts/styles are not executed.
- `CanvasFileClient` in canvas_files.py reuses existing Canvas connection validation through
  inheritance; working CanvasClient/list APIs are untouched. Explicit fetch_pdf(course_id,
  file_id) reads course-scoped file metadata, verifies identity/access/type/size, then downloads
  bytes. PDF contents live in RAM only; no PDF/cache files are saved.
- Only configured Canvas origin receives Authorization on an initial request; redirects never
  receive it, even when returning to Canvas. Metadata redirects fail; download redirects are
  bounded to three and validated at each hop. HTTPS Canvas plus explicit Instructure/S3
  storage host patterns only, no cookies/proxies/arbitrary external crawling. Unsupported
  hosts/ports/schemes, embedded credentials, token URLs, traversal, and unsafe targets fail.
- Limits: 128 KB metadata, 5 MB per PDF, 20 description links, five distinct linked documents,
  60,000 description characters, 45-second per-file network budget with up-to-15-second socket
  waits and elapsed checks. Headers and actual bytes are checked; no retries/truncation.
  Socket waits are not a hard interrupt against a trickling server.
- `pdf_text.py` uses new necessary dependency pypdf==7.1.0 (installed only in project .venv).
  Extraction runs from in-memory bytes in a local subprocess via stdin; output is structured
  text/page markers/issues, with private parser diagnostics suppressed. Parent kills timed-out
  worker after 10 seconds; CPU cap five seconds where resource is supported. pypdf context-local
  decoding/stream limits reduce resource risk; no strict overall RAM cap is claimed.
- Up to 20 pages and 60,000 extracted characters per document. Corrupt, encrypted, empty,
  overlimit, blank/image-only/mixed-visual, and detectably suspect text produce explicit issues.
  Images/forms/vector paths are flagged conservatively, even if decorative. No OCR, diagram
  interpretation, or guarantee of correct math symbols/tables/reading order. No PDF actions
  or embedded instructions executed. Longer/complex documents use fallback, not partial guesses.
- Preparation labels each PDF with its name, link context and page markers; does not count
  instruction pages as assigned reading or assume optional material is required. Any unresolved
  link (including a non-PDF/external reference) or detected extraction gap currently sets a
  conservative missing-content flag, which may overreject otherwise sufficient descriptions.
  Clarifying optional relevance is future work, not a silent heuristic in this version.
- Prepared input carries assignment ID and source fingerprint; estimate_prepared_assignment
  rejects a different/edited source, supplies plain description/document text to the existing
  wrapper, and skips inference on known gaps. It never touches student minutes or schedules.
  The generic 60,000-character input and Ollama 16,000-byte combined prompt limits still apply;
  overbudget input falls back. No chunking, summarization, retention, or automatic UI calls.
- Baseline 652 passed; new tests first failed on missing modules. 90 new cases use synthetic
  in-memory PDFs, real isolated extraction, mocked metadata/downloads and mocked estimates.
  Full suite: 742 passed. No private Canvas/PDF/model requests, new model downloads, or permanent
  PDF files. Test command: `.venv/bin/python -m pytest tests/test_assignment_documents.py
  tests/test_canvas_files.py tests/test_pdf_text.py -v` (as one shell command).
- Step 3 is backend-ready, not live-account verified or visible in Streamlit. Stop here.

## Implemented increment 2 — local Ollama transport

- `ollama_provider.py` implements the step-1 Protocol with a fixed local `qwen3:4b` POST to
  `127.0.0.1:11434/api/chat` using standard-library HTTPConnection. Constructor is offline.
  No proxy environment, redirects, credentials, downloads, cloud fallback, retries, tools,
  persistence, or application call-site changes.
- Versioned `sufficiency_v2` system policy assesses scope, rejects invented major requirements,
  includes comprehension/composing, and favors conservative plausible active minutes. Input
  is a separate untrusted JSON user message. This is no guarantee against injection or error.
- Sends the two-outcome schema, stream=false, think=false by default, temperature 0,
  num_ctx=16,384, num_predict=2,048, keep_alive=5m. OllamaProvider(thinking=True) is available
  for explicit experiments; thinking is not printed/returned. Length-limited output fails
  closed rather than becoming an estimate. See trial tradeoffs below; no quality guarantee.
- Current adapter input cap: 16,000 UTF-8 bytes across system/data text (stricter than the
  generic 60,000-character contract). HTTP envelope cap: 128,000 bytes in chunks up to 4,096.
  Excess input is ProviderError/fallback, not silently truncated. Longer PDFs remain future work.
- Uses remaining socket timeouts and monotonic deadline checks between operations/chunks,
  closing response/connection on success/failure. This is not a process-level hard interrupt
  of a server that continually trickles headers. Timeout maps to existing timeout fallback;
  refused local service/HTTP 404 to model_unavailable; other HTTP/I/O/envelope failures to
  provider_error. No error bodies or raw transport diagnostics are logged.
- Envelope checks require expected model, assistant role, done=true/done_reason=stop, no
  tool calls, and bounded answer text. Outcome validation remains in the step-1 parser.
- Baseline 602 passed; HTTP tests first failed with missing module, then 50 new offline cases
  passed (652 total). Pytest never contacts Ollama. Manual fictional live checks are separate;
  see the journal for results. No private data or Canvas/Calendar calls.
- Verified installed local qwen3:4b (4.0B, Q4_K_M, digest prefix 359d7dd4bcda) through /api/tags.
  With thinking enabled, initial brief-content trial correctly declined in 17.22 seconds,
  but complete-content trials produced rejected envelopes in 52.44/52.19 seconds. Exact
  rejection causes were not captured, so do not describe those as confirmed token exhaustion.
  Disabling thinking initially gave fast estimates but invented missing worksheet scope.
  Added explicit missing-attachment guidance/examples (v2); final paired trial declined brief
  content in 3.28 seconds and estimated complete six-problem text at 45 minutes in 3.04/2.54
  seconds. No actual completion time is known; this only checks connection/paired behavior.
- Opt-in reproduction: `.venv/bin/python -m scripts.check_ollama_estimation`. Three fictional
  requests only, status/timing output and nonzero exit if expected outcomes fail. No exact-minute
  assertion. First vs repeat timings are not a controlled cold/warm benchmark; model was resident.
  Stop for review before PDF support, caching, or UI integration.

## Implemented increment 1 — November 17, 2026

- `workload_planner/llm_estimator.py` defines a provider Protocol (an interface), frozen
  `EstimationRequest`, two validated outcomes, strict JSON parsing, and `estimate_with_provider`.
  `estimator.py` and existing `DurationEstimate` remain unchanged. No app call sites changed.
- Provider JSON is exactly either
  `{"status":"sufficient","estimated_minutes":120,"explanation":"Read and revise."}` or
  `{"status":"insufficient_information","reason":"Problem statements are missing."}`.
  No extra fields/coercion/code fences; duplicate fields and non-finite numbers are rejected.
  Ranges/breakdowns are deferred from this first minimal contract, not silently accepted.
- Sufficient minutes must be integers from 1 to 100,000 (bool rejected; upper limit matches
  current planning controls). Explanation/reason: nonblank text up to 2,000 characters.
  Input: 60,000 total characters across course/title/description/already-extracted document
  text. Response: 16,000 characters. These are operational bounds, not accuracy/context claims.
- The wrapper returns `EstimationDecision`: existing `DurationEstimate`, a stable fallback
  reason or None, and the validated assessment when available. Provider/model provenance
  comes from adapter configuration, not model-generated fields. Model insufficiency reasons
  are retained as untrusted assessment data; generic fallback explanations do not echo private
  raw output or transport diagnostics.
- Fallback preserves baseline minutes/method and includes its explanation. Reasons cover
  insufficient information, timeout, unavailable model, expected provider failure, malformed
  response, known missing essential content, and oversized input. No retries/truncation.
  Invalid caller configuration and unexpected programming exceptions remain visible.
- The request contains no IDs, deadlines, credentials, or write tools. The content-gap flag
  must be supplied by a future preparer; this component does not inspect PDFs or verify the
  model's sufficiency judgment. Document text is supplied text, not a path/URL to retrieve.
- Timeout defaults to 60 seconds, configurable above zero through 300 seconds, passed to the
  provider. The future transport must enforce it on I/O and bound response reads; the wrapper
  does not interrupt arbitrary provider Python code. Expected adapter failures use
  ProviderError/ModelUnavailableError or TimeoutError.
- Tests were written first and failed with the expected missing-module import; 69 new
  synthetic/mocked cases cover outcomes, bounds, malformed/ambiguous results, failure/fallback,
  identity, no mutation, and baseline preservation. Full suite: 602 passed. No real model,
  private data, dependencies, persistence, scheduling, or UI changes. These are behavior tests,
  not a model-quality evaluation. This checkpoint preceded increment 2 above.

## Agreed milestone and evidence

The local application will automatically obtain provisional estimates for selected assignments
using local Qwen3:4b through Ollama when usable content establishes the work required.
Students continue to review the estimate/explanation and choose planning minutes in the
existing Review your workload section, without a separate request-estimate button.
Insufficient information or failed/invalid model responses use the unchanged rule_based_v1
baseline. Student minute adjustments remain independent. Scheduling and reviewed Calendar
export behavior remain intact.

- Selected direction: local application and local inference, not Ollama Cloud, hosted OpenAI,
  public/multiuser deployment, or a purchased domain. Hardware supplied by Eric: Apple M1 Pro,
  16 GB memory. Eric reported manual Qwen3:4b trials; increment 2 subsequently verified the
  installed model/local API. Do not reinstall or download
  models automatically.
- Eric initially reported a 20–25 second response and substantial underestimation on a vague
  reading/writing example. Timing was informal; cold loading and subsequent latency were not
  separated. Do not assume acceptable batch performance from that one observation.
- With actual assignment PDF text pasted manually, Eric reported usable estimates for a
  partner-story speech (1.8–2.2 hours), discrete mathematics sigma-notation review (45–60
  minutes), and Calculus III min/max and Lagrange multipliers (1.8–2.2 hours).
- A paired manual test rejected a brief description as insufficient, then accepted the same
  assignment with complete problem text and returned an estimate Eric considered usable.
  These are user-reported retrospective observations, not an agent-run benchmark or a
  measured completion-time dataset. Do not copy the private assignments into source/tests.
- Current direction is direct LLM estimation with an information-sufficiency check. The
  alternative of LLM workload extraction plus a Python timing calculator was explored and
  is deferred unless further results justify it. No custom model training is planned.

## Estimation and information policy

- Assess whether content identifies the deliverable, approximate work quantity, and major
  requirements. Substance matters, not description length. Short specific instructions can
  be sufficient; long policy text may not be. Missing minor details permit stated assumptions.
- Do not invent major requirements: problem counts, writing lengths, source counts, or
  project features. When essential problems/instructions are only in an unavailable file,
  link, diagram, or omitted section, return insufficient information if the remaining content
  does not establish the workload. Known retrieval/extraction gaps must be checked by Python;
  the model's self-assessment alone is not a reliable gate or accuracy guarantee.
- For sufficient content, estimate active working minutes conservatively near the upper end
  of a plausible range, not an absolute worst case. Include relevant comprehension,
  rereading, analysis, planning, composing, testing/debugging, rehearsal, and review. Avoid
  double-counting and additional blanket buffers. Typing speed is not composition speed.
- Distinguish supplied facts from assumptions; reasonable missing-detail ranges are
  provisional assumptions, not measured averages. Exclude breaks, distractions, waiting,
  and unattended runtime. Deadlines do not determine workload. Conservative estimates reduce
  shortfall risk but cannot guarantee sufficient time or pre-deadline availability.
- Proposed structured outcomes: estimated/sufficient with positive whole planning minutes,
  a plausible range, concise explanation/breakdown, assumptions and provenance; or
  insufficient_information with a specific reason and no model minute estimate. Exact fields
  and bounds are to be explained/finalized in the first increment. Python validates the
  structure and arithmetic, and supplies the baseline on insufficiency or failure.

## PDF content and automatic user experience

- Milestone input includes Canvas descriptions and relevant readable assignment PDFs.
  First support selectable-text PDFs with local text extraction. Keep retrieval, extraction,
  estimation, scheduling, and UI separate. Begin with synthetic documents and mocked reads;
  real Canvas file retrieval/local private-data trials need their own authorized scope.
- Distinguish instruction PDFs from assigned reading. Instruction page count does not become
  assigned reading quantity. Combine description and document requirements without counting
  duplicates twice. Preserve useful problem numbering, page references, and table structure;
  detect empty/incomplete extraction, missing diagrams, and conflicting requirements.
- Retrieve only relevant authorized files; do not follow arbitrary links or send Canvas tokens
  to arbitrary hosts. Bound download size, extraction/input length, and request time. Report
  material content gaps and fall back when they prevent estimation. Scanned PDFs/OCR, complex
  visual interpretation, arbitrary file formats, and broad external-link crawling are deferred.
- Automatically estimate selected assignments after import/selection when the later UI
  increment is implemented. Reuse unchanged results; changing availability or ordinary
  Streamlit widget reruns must not call the model again. Content/model/prompt-policy changes
  should invalidate relevant reusable estimates. Do not endlessly retry failed requests.
- Private local JSON reuse is now implemented separately from duration adjustments, without a
  database: see increment 4 for schema/path/retention and test isolation. No raw private
  prompts/documents are retained.
- Keep the existing workload display and adjustment controls. Use compact progress and
  fallback information, with explanations in existing review/help space. Complete bounded
  estimation attempts before schedule generation rather than silently replacing inputs after
  generation. A new estimate must never overwrite an independent student adjustment.
- Automatic estimation authorizes no automatic scheduling or Calendar writes. Preserve
  Generate, preview/approval, unfinished-export recovery, and duplicate prevention.

## What currently works

- Validated Assignment and DurationEstimate models; synthetic JSON loader and sample mode.
- Rule-based estimates, distinct student-adjusted minutes, and exact requested-minute accounting.
- Greedy earliest-deadline-first scheduling with assignment-ID tie breaks, session splitting,
  availability, student-local daily limits, and timezone-aware deadlines. Google busy intervals
  and retained verified study bookings are handled by a separate adapter.
- Canvas personal-token connection, all-page course/assignment retrieval, conservative type
  conversion, submission status, selected courses/assignments, Roll Call filtering, and reload
  restoration. Credentials stay in native macOS Keychain. Canvas requests are GET only.
- Undated assignments offer Manual deadline or Do not schedule. Real Canvas deadlines win;
  manual dates are separate scheduling inputs. Selected skipped minutes remain unscheduled;
  deselection removes them from requested totals. Module/week inference was removed by request.
- Local Google Desktop OAuth, verified account binding, renewal/reconnection, dedicated planner
  calendar, primary/planner/selected-extra busy-time checks, explicit preview/approval export.
- Generate/Preview automatically detect missing/cancelled confirmed exports and retire old local
  IDs. Free future sessions can be exported again with new deterministic, retry-stable IDs.
  Already-present events are not duplicated; failed reads fail closed. Existing moved/changed
  events remain protected. No Google event update/delete operation is implemented.
- Review unfinished exports handles uncertain/pending attempts. The separate Review deleted
  planner sessions UI and its manual service are removed. Do not restore them.
- Readable dates and AM/PM controls. Current editable Canvas planning dates are separate from
  the intentionally historical October 10–17, 2026 sample demo (390 scheduled + 60 undated minutes).
- The owner reported real export/re-export working. Automated tests use synthetic data/mocks;
  agent verification does not establish every live-account workflow.

A reported scheduling issue was not an algorithm bug: November 16 9:06PM planning start plus
6–8PM daily availability leaves no time before November 17 3PM deadlines. The reproduced
810 requested / 180 scheduled / 630 unscheduled result was correct; the owner confirmed this.
Do not weaken deadline constraints to schedule late work or change sample dates silently.

## Estimator contract and relevant files

- models.py: Assignment fields are assignment_id, course, title, assignment_type, due_at,
  points_possible, description. Description can contain Canvas HTML. DurationEstimate contains
  assignment_id, estimated_minutes (positive integer; bool rejected), method, explanation.
- estimator.py: estimate_duration(assignment) -> DurationEstimate, method rule_based_v1.
  Type defaults: quiz 30, discussion 45, reading 60, homework 90, essay/programming 180.
  Unknown types fall back to 90 active minutes. Only normalized type affects the baseline;
  the baseline itself does not inspect title/description/points/course/deadline. Canvas import
  can now infer the type from a clear title before calling the unchanged baseline.
- Canvas conversion prioritizes explicit quiz/discussion metadata, then applies conservative
  title hints for the original six types. Ambiguous titles remain unknown. This is heuristic
  classification, not a guarantee of assignment scope or duration accuracy.
- streamlit_app.py: original estimates and Plan with minutes are separate. Duration overrides
  survive reruns/import changes; Canvas adjustments persist by stable assignment ID. LLM results
  must not silently overwrite these user edits or run repeatedly on every Streamlit rerun.
- deadline_planning.py/deadline_ui.py: explicit manual targets or skipped undated work.
- scheduler.py, scheduling_models.py, availability.py, calendar_planning.py: scheduling and
  constraints. They should receive reviewed active-minute inputs, not call an LLM themselves.
- canvas_client.py, canvas_import.py, canvas_ui.py: acquisition, conversion, and interface
  remain separate.
- google_auth.py, google_calendar.py, google_ui.py, calendar_export.py, and
  calendar_export_ui.py: authorization, transport, export,
  receipts, and recovery. These should not be coupled to the LLM estimator.
- tests/test_estimator.py, test_models.py, test_streamlit_app.py, test_canvas_ui.py and
  conftest.py: review current contracts and isolated preference fixtures before new tests.

## Increment sequence — stop after increment 4 for review

1. Completed as described above. Original scope: explain the proposed files, provider interface, and
   result representation, write synthetic/mocked behavior tests first, then implement only
   the contract, validation, and fallback. Cover sufficient and insufficient information,
   positive whole minutes (reject bool/floats/strings), ranges/breakdown consistency if included,
   explanations/provenance, missing fields, malformed output, bounded responses, timeout,
   unavailable model, and provider failures. Keep estimate_duration()/rule_based_v1 intact.
   Stop after this focused tested component for review. No UI, PDF retrieval, live inference,
   or cache implementation belongs in this first increment.
2. Implemented local transport and offline tests above; use only authorized fictional live
   checks, then stop for review. No hosted fallback or downloads.
3. Completed description-local discovery, bounded authorized retrieval, isolated selectable-text
   extraction and explicit estimator bridge, tested with synthetic documents/mocked retrieval.
   Stop for review; real private Canvas-file verification is not yet performed.
4. Completed automatic selected-assignment estimation, private local result reuse and existing
   workload UI integration. Student adjustments and explicit schedule/export controls remain;
   mocked page regression tests pass. Stop for review and agreed live verification/evaluation.

Treat assignment HTML, extracted PDF text, and model responses as untrusted data, not
executable instructions. The estimator must have no Canvas/Calendar write tools or credentials.
Avoid unnecessary dependencies and do not log private prompts/raw responses by default.

Estimates measure understanding instructions, doing work, and reviewing it. They exclude
breaks and waiting time; a deadline is not evidence of task complexity. LLM output is provisional.
No actual-completion dataset, personalized training, or proven accuracy improvement exists.
Plan comparison against real active completion minutes, including error, latency, failure rate,
and cost. Track underestimation as well as excess time reserved; synthetic paired-content tests
check sufficiency behavior, not accuracy. Do not label student adjustments as measured completion
records or LLM guesses as truth.

## Private state and scope limits

Ignored `.local/` contains the Desktop OAuth client JSON, planner_preferences.json,
duration_adjustments.json, and calendar_exports.json. Do not read/print credentials, include
these files in Git, clear the export ledger, or edit the owner's saved data to make tests pass.
Native Keychain stores account tokens. Tests must use mocked APIs/storage and temporary paths.
No private live imports/Calendar writes are authorized for the next agent by this handoff.
Establish authorization before model downloads or sending private assignment content externally.
Never ask for secrets in chat. Stop automatic restoration in tests by keeping fixture isolation.

No full database, hosted/multiuser OAuth, Google Tasks, Canvas feed fallback, autonomous event
reconciliation, or AI model training is implemented or part of this next small increment.
Google uses a Desktop client for the local demonstration; public hosting needs a separate web
OAuth/per-user storage design. Google Testing consent can expire and school policy can restrict
access; these are not estimation bugs.

## Suggested next-chat prompt

Continue the project in `/Users/ericrodriguez/Capstone/academic-workload-planner`. Read
AGENTS.md, README.md, docs/llm-estimation-handoff.md, current/next/design sections of
project-plan.md, and recent journal entries. Verify Git and run the project's 859-test suite
using `.venv/bin/python -m pytest -v`. Preserve changes; do not commit/push unless requested.

The selected plan is local Qwen3:4b through Ollama, automatically estimating selected work
from descriptions and readable PDF content only when information is sufficient. Use
conservative plausible active minutes and explained rule_based_v1 fallback; no separate
request-estimate button. Preserve independent student planning minutes and the Canvas/Google
workflow. The hybrid Python timing calculator is deferred. Eric reports local manual trials,
not a measured accuracy evaluation. Backend inference/PDF preparation, private result reuse
and automatic Canvas page estimation are implemented. Private Canvas-file retrieval is not
live-tested by the agent.

Increments 1–4 are complete: review implementation/tests/journal. Do not repeat them or
start a new milestone without Eric's request. Explain interfaces/Python syntax and write
mocked tests first for new behavior. Next is user local review and scoped real-file verification,
then measured evaluation, not an assumed accuracy improvement.
No model downloads, hosted
transmission, private live API trials, or unnecessary dependencies are authorized by this
handoff. No database, public deployment, model training, or broader Calendar reconciliation.
