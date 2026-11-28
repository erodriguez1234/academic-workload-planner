# Intelligent Academic Workload Planner — Project Plan

This document retains the original proposal and dated decisions. Sections 21–22 describe the
current implementation and next requested work; earlier future-tense sections are historical
plans, not evidence that every proposed technology or experiment is implemented.

## 1. Project Summary

The Intelligent Academic Workload Planner is a software prototype that converts academic assignments and student availability into a structured study schedule.

The system will eventually retrieve assignment data from Canvas, estimate the required completion time, divide large assignments into smaller work sessions, and schedule those sessions before their deadlines. The student will review the proposed schedule before any events are exported to Google Calendar.

This project is intended to demonstrate API integration, data processing, database design, algorithm development, software testing, and introductory predictive modeling.

## 2. Problem Statement

Students frequently manage assignments across several courses. Although Canvas displays deadlines, it does not estimate how long assignments will take or recommend when students should work on them.

Students may underestimate their workload, begin large assignments too late, or unknowingly plan more work than their available time can accommodate.

The proposed system addresses this problem by combining assignment information, estimated workload, deadlines, and student availability to generate a personalized study plan.

## 3. Primary Research and Development Question

Can assignment metadata, completion-time estimates, deadlines, and student availability be used to automatically generate a feasible and useful academic work schedule?

A secondary question is:

Can a personalized regression model estimate assignment completion time more accurately than a simple rule-based baseline?

## 4. Target User

The initial target user is a college student who:

- Uses Canvas to receive assignments
- Uses or is willing to use Google Calendar
- Manages assignments from multiple courses
- Has recurring or manually entered study availability
- Wants assistance distributing work before deadlines

The semester prototype will initially support one user.

## 5. Minimum Viable Product

The minimum viable product must:

1. Load assignments from a sample JSON file.
2. Convert the input into a consistent assignment representation.
3. Estimate assignment duration using a rule-based method.
4. Allow the student to enter available study periods.
5. Allow the student to set a maximum session length.
6. Split long assignments into smaller sessions.
7. Generate non-overlapping sessions.
8. Schedule sessions before deadlines whenever possible.
9. Enforce daily study limits.
10. Report assignments that cannot be scheduled completely.
11. Display assignments, estimates, and sessions in Streamlit.
12. Include automated tests for important scheduling rules.
13. Allow the student to review and adjust estimated durations before scheduling.

The minimum viable product must work without Canvas, Google Calendar, or machine learning.

## 6. Stretch Goals

The following features will only be attempted after the minimum viable product is complete:

- Importing live assignments through the Canvas REST API
- Reading busy periods from Google Calendar
- Exporting approved sessions to a separate Google Calendar
- SQLite database persistence
- Actual completion-time tracking
- A regression-based duration estimator
- Optional local LLM estimation comparison using a model such as Qwen through Ollama
- Automatic rescheduling after a missed session
- A built-in assignment timer
- Multiple-user support
- Full OAuth account onboarding

The timer, multiuser support, and continuous automatic rescheduling are considered low-priority stretch goals.

## 7. Non-Goals

The semester prototype is not intended to:

- Replace Canvas
- Guarantee exact completion-time predictions
- Build or train a large language model
- Support every learning-management system
- Produce a commercial production-ready service
- Support an unlimited number of users
- Access or analyze private assignment submissions
- Make irreversible calendar changes without user review
- Guarantee that every workload can fit into the available time

## 8. Technology Stack

### Core technologies

These are planned technologies. The completed loading milestone uses Python's standard library and pytest only; install other dependencies only when needed. The current environment uses Python 3.13; Python 3.11+ supports the loader's UTC `Z` parsing.

- Python
- Streamlit
- SQLite
- SQLAlchemy
- pandas
- pytest
- Git and GitHub

### External integrations

- Canvas LMS REST API
- Google Calendar API
- OAuth 2.0 for Google Calendar authorization
- A Canvas personal access token for initial single-user testing

### Predictive modeling

- scikit-learn
- A rule-based estimator as the baseline
- Linear or Ridge regression as an initial trained model
- Mean absolute error as the primary evaluation measurement

## 9. High-Level Architecture

The application will be separated into the following components:

### Data ingestion

Retrieves assignments from sample JSON data or the Canvas API.

### Data normalization

Converts external Canvas fields into a consistent internal assignment format.

### Duration estimation

Estimates the number of minutes required for each assignment.

### Scheduling engine

Converts assignments and availability into individual study sessions.

### Persistence

Stores assignments, preferences, estimates, sessions, and completion records.

### User interface

Allows the student to inspect assignments, modify estimates, enter availability, generate a schedule, and review the result.

### Calendar integration

Reads busy periods and exports approved study sessions.

## 10. Core Data Entities

### Course

Suggested fields:

- Internal ID
- Canvas course ID
- Course name
- Course code

### Assignment

Implemented in `workload_planner/models.py`:

- `assignment_id: str`
- `course: str`
- `title: str`
- `assignment_type: str`
- `due_at: datetime | None` (required argument, may explicitly be absent)
- `points_possible: float | None = None` (also accepts integers at runtime)
- `description: str = ""`

Required text must be nonblank strings. Supplied points must be numeric, not Boolean, and nonnegative. Supplied deadlines must be timezone-aware datetimes. Descriptions must be strings. Validation occurs in `__post_init__` at construction. Canvas IDs and submission status are deferred until needed.

### Estimate

Implemented as `DurationEstimate`, separately from `Assignment`, with these fields:

- Assignment ID
- Estimated minutes
- Estimation method
- Explanation

Estimated minutes mean active work: understanding instructions, completing the task, and reviewing it. Breaks and waiting time are excluded. The model validates positive integer minutes and nonblank text at construction. Timestamp/history and student adjustments are deferred.

### Scheduling representations — step 4 complete

Implemented in `workload_planner/scheduling_models.py` as frozen dataclasses:

- `AvailabilityPeriod(start_at, end_at)`: dated, aware datetime boundaries; may cross midnight.
- `SchedulingPreferences(planning_start, student_timezone, max_session_minutes, daily_study_limit_minutes)`: explicit aware planning start, standard-library `ZoneInfo`, and positive integer limits.
- `SchedulingTask(assignment_id, required_minutes, due_at)`: independent of the estimation method; accepts missing/past deadlines as data.
- `StudySession(assignment_id, start_at, end_at)`: positive whole-minute interval; `duration_minutes` is derived using UTC elapsed time.
- `UnscheduledWork(assignment_id, remaining_minutes, reason)`: positive integer remainder and a validated reason code.
- `ScheduleResult(tasks, sessions, unscheduled_work)`: tuples of validated records; unique task IDs, known output IDs, at most one remainder per task, and exact minute accounting per task.

Required IDs are nonblank strings; Boolean and floating-point minute values are rejected.
Frozen dataclasses prevent ordinary reassignment after construction. Calendar identifiers,
recurrence, completion status, and interface controls remain deferred.

### Completion Record

Suggested fields:

- Assignment ID
- Estimated minutes
- Actual minutes
- Completion date

## 11. Rule-Based Estimation Strategy

The first estimator will assign a base duration according to assignment type.

Implemented `rule_based_v1`: quiz 30, discussion 45, reading 60, homework 90, essay 180, programming 180; unknown types use 90 minutes. These are approximate hypotheses, not measured predictions. Matching normalizes whitespace/capitalization without modifying assignments. Explanations distinguish defaults/fallbacks. Tests cover rules, validation, repeatability, no mutation, and the sample-data pipeline. Points, descriptions, courses, and deadlines do not affect v1 durations. Student adjustments are implemented separately in the UI and saved for Canvas IDs; content-based workload inference is not yet implemented.

Example categories may include:

- Quiz
- Discussion
- Reading
- Homework
- Essay
- Programming assignment
- Exam preparation
- Project

The estimate may then be adjusted using:

- Point value
- Description length
- Keywords
- Course
- Student-selected difficulty
- Previous actual completion times

The rules must remain visible and explainable so their behavior can be evaluated.

## 12. Estimation Experiments and Machine-Learning Strategy

### Agreed local LLM milestone — November 17, 2026 (steps 1–4 implemented; live review/evaluation pending)

Selected direction: run the application locally and use Qwen3:4b through local Ollama.
Eric supplied an Apple M1 Pro/16 GB Mac and reported successful manual inference; increment 2
subsequently verified the installed local Qwen3:4b model/API using fictional requests. Cloud inference,
public/multiuser hosting, and a purchased domain are not part of this milestone.

**Milestone outcome:** selected assignments automatically receive provisional conservative
LLM estimates when descriptions and relevant readable PDF content establish enough usable
information about the work. Students review estimates/explanations in the existing Review
your workload section and choose planning minutes. No separate request-estimate button.
Insufficient content or failed/invalid responses use unchanged rule_based_v1, including
the 90-minute unknown-type fallback. Independent student adjustments must never be silently
overwritten. Scheduling constraints and reviewed Calendar export remain unchanged.

#### Information sufficiency and conservative estimates

- Establish the deliverable, approximate work quantity, and major requirements. Judge
  substance, not text length. A brief specific description can suffice; long vague text may
  not. Missing minor details permit clearly stated assumptions. Do not invent problem counts,
  writing lengths, required sources, or project features.
- The model should return either a sufficient/estimated result with planning minutes and an
  explanation, or insufficient_information with a specific reason and no model time estimate.
  Python validates responses and known retrieval/extraction gaps; model confidence alone
  does not establish sufficiency or accuracy. Essential inaccessible problems, instructions,
  or diagrams require fallback when remaining content cannot establish scope.
- Estimate active comprehension, rereading, analysis, planning, composing, problem solving,
  testing/debugging, rehearsal, and revision as applicable. Exclude breaks, distractions,
  waiting, and unattended runtime. Reading/typing throughput alone does not capture this work.
- Favor the upper end of a plausible range, not the absolute worst case. State uncertain
  assumptions, avoid double-counting and stacked safety buffers, and validate positive whole
  minutes, explanation/provenance, and range/breakdown consistency where included. No deadline
  urgency adjustment to workload. Conservative estimates cannot guarantee enough time.

#### PDF input and component boundaries

- Combine Canvas descriptions with relevant assignment PDF text; start with selectable-text
  PDFs, synthetic fixtures, and mocked retrieval. Download/extract locally in separate modules.
  Actual Canvas-file access and private local inference trials need their own authorized scope.
- Distinguish instruction pages from assigned reading; deduplicate repeated requirements.
  Preserve useful numbering/page references and detect missing tables, diagrams, problems,
  empty extraction, or conflicting instructions. Do not silently treat incomplete text as a
  complete assignment. Bound downloads/input/request time; retrieve only authorized relevant
  files without leaking credentials to arbitrary hosts. Defer scans/OCR, complex visual
  interpretation, other file formats, and arbitrary external-link crawling.
- Treat HTML, PDF text, and model output as untrusted data. No executable document instructions,
  Canvas/Calendar tools, or credentials for the model; no private prompt/response logging by
  default. Keep transport, content preparation, estimation, scheduling, and UI separate.

#### Automatic estimation and independent planning minutes

- Estimate selected work after import/selection and reuse unchanged results. Normal widget
  reruns, availability edits, and planning-date changes must not repeatedly call the model.
  Relevant content/model/prompt-policy changes invalidate reuse; failures must not cause
  endless retries. Later implementation should finish bounded attempts before generation,
  with compact progress/fallback information rather than silently changing a generated plan.
- Keep results in the existing workload review/adjustment area. Preserve student edits across
  re-estimation, reruns, imports, and the existing Canvas adjustment persistence behavior.
  Estimation does not automatically generate schedules or authorize Calendar writes.
- Private Git-ignored JSON reuse is now implemented in .local/estimation_cache.json, separate
  from adjustments, with seven-day/500-entry/2 MB limits and owner-only atomic writes. No
  raw prompts/PDFs/source descriptions; saved explanations may contain private details. No
  database is needed; local execution does not technically prohibit a future local database.

#### Evidence and alternatives

Eric reports usable direct estimates from actual PDF problem/instruction text for a speech
(1.8–2.2 hours), sigma-notation review (45–60 minutes), and Calculus III min/max/Lagrange
multipliers (1.8–2.2 hours). A paired trial rejected a brief description, accepted the complete
problem text, and returned an estimate Eric considered usable. These retrospective manual
reports are encouraging, not a measured dataset or proof of general improvement. Initial
vague-content trials underestimated; reported latency of 20–25 seconds was informal and not
separated into cold/warm requests. Do not incorporate private trial material into test fixtures.

Direct LLM estimation with a sufficiency check is the current plan. The explored alternative
of LLM workload extraction plus Python timing formulas is deferred unless evaluation justifies
it. No model training or personalization is implied. Compare against actual active completion
minutes, retain rule-based comparisons, and track underestimation, excess reserved time,
latency, and failure rate. Synthetic paired-content tests assess behavior, not accuracy.

**Review boundary:** Eric authorized increments 1–4, now complete with mocked page/backend
tests, synthetic PDF extraction and earlier fictional local model checks. Stop for review.
Private live Canvas-file/page verification and actual-time evaluation remain unperformed.

#### Increment 1 implemented contract

`llm_estimator.py` adds a provider Protocol, a frozen input snapshot, and two frozen validated
outcomes: SufficientEstimate(estimated_minutes, explanation) and InsufficientInformation(reason).
The strict provider JSON uses status `sufficient` or `insufficient_information`, with exactly
the corresponding fields. Reject extra/duplicate fields, malformed JSON, booleans/floats/string
minutes, and non-finite numbers. Ranges/breakdowns are deferred from this minimal version.

`estimate_with_provider` returns an EstimationDecision containing a DurationEstimate, a stable
fallback reason (or None), and any validated assessment. Provenance comes from configured
provider/model identity. Expected failures/insufficiency use unchanged baseline minutes/method,
with an explained fallback. Known essential-content gaps and oversized input skip the provider.
There are no retries, truncation, automatic reads, or swallowed programming/configuration bugs.

Operational limits: 1–100,000 minutes (matching planning controls), 2,000 explanation/reason
characters, 60,000 input characters across course/title/description/document text, and 16,000
response characters. Timeout defaults to 60 seconds and accepts finite values above zero
through 300. A future transport must enforce timeouts and bounded reads; the wrapper only
passes the timeout and handles reported failures. No Ollama prompt/transport, PDF extraction,
cache, UI integration, or student adjustment changes yet. 69 new mocked cases; 602 total pass.

### Historical regression proposal — deferred

Machine learning will not be required for the first functional version.

Once enough completion records are available, a regression model may use features such as:

- Assignment type
- Course
- Point value
- Description length
- Days until the deadline
- Detected keywords
- Previous average duration for similar assignments

Categorical features may be processed using one-hot encoding.

The trained model will be compared against:

1. The original rule-based estimator
2. The average duration for assignments of the same type

A machine-learning model will only replace the baseline if it produces a meaningful improvement on previously unseen data.

LLM inference was not part of the original MVP. The November 17 policy above supersedes the
November 16 undecided-provider discussion. A pretrained model is being evaluated as an
inference component, not a trained regression model. Retain the rule-based comparison and
fallback; no measured accuracy improvement or personalized training exists yet.

## 13. Scheduling Strategy

The proposed first scheduler will use dated availability periods, order assignments by earliest deadline, and place work into the earliest available periods. Split work to respect maximum session length, allowing a shorter final session. More advanced slack-based prioritization is deferred until the baseline works.

Pass an explicit planning start time and choose a student timezone for daily limits. Define behavior for overdue or undated assignments, overlapping availability, and midnight-crossing periods before implementation. Weekly recurring availability will be expanded into dated periods over a chosen planning horizon for the interface.

### Adopted baseline policies (implemented in step 5)

- Missing deadlines: leave all requested minutes unscheduled with `missing_deadline`.
- Deadlines at or before planning start: leave all minutes unscheduled with `deadline_not_after_start`.
- Rank eligible tasks by deadline instant in UTC, then assignment ID; reject duplicate IDs.
- Reject overlapping availability rather than double-counting it. Touching endpoints are allowed.
- Allow dated availability across midnight; split sessions at midnight in the student's timezone so each session belongs to one local day.
- Clip usable availability at planning start and deadline. Sessions may end exactly at a deadline.
- Use positive whole active minutes. Respect both session and daily caps even when the session cap exceeds the daily cap.
- Report leftover eligible work as `unplaced_by_greedy`; this does not prove infeasibility.
- Account for every task's requested minutes as session minutes plus remaining minutes.

Step 4 models validate data and accounting only. Step 5 adds `build_schedule()` in
`scheduler.py`, implementing these policies during placement with 21 scheduler cases.
It sorts/splits dated windows, tracks their remaining free starts, and shares per-local-day
minute totals across tasks. All arithmetic uses UTC; output sessions use the student timezone.
No recurrence expansion or independent post-generation schedule validator is implemented.
Step 6 completed the failure/boundary audit with 22 additional scheduler cases (43 total)
and 3 failure-message cases. A shared test helper independently verifies no overlap,
availability containment, deadlines, session/local daily limits, reason selection, and
per-task accounting. Existing and added tests cover repeatability and preserved inputs.
`UnscheduledWork.message` calculates a readable explanation from existing fields; it says
"Could not schedule" without claiming infeasibility. Placement behavior is unchanged.

The algorithm will:

1. Remove unavailable or occupied periods.
2. Calculate the remaining work for each assignment.
3. Initially rank assignments by deadline with deterministic tie handling.
4. Split assignment work into sessions.
5. Assign sessions to available periods.
6. Validate the resulting schedule.
7. Report any assignments that could not be scheduled completely.

Possible prioritization factors include:

- Time remaining before the deadline
- Estimated work remaining
- Available study time before the deadline
- Assignment priority
- Whether work has already been started

One useful concept is assignment slack:

```text
slack = available study time before deadline - remaining assignment work
```

Least-slack prioritization is a possible later improvement. The initial greedy algorithm does not guarantee an optimal schedule. A failure to place work must be reported as unscheduled work, not proof that no feasible arrangement exists.

### Interface and weekly expansion decisions — October 21

- `streamlit_app.py` calls existing tested loader/estimator/scheduler functions. No estimation or placement rules moved into the page.
- `availability.py` defines frozen `WeeklyAvailability` and a separately tested expansion function, leaving scheduler inputs as dated periods.
- Weekly weekdays use Monday=0 through Sunday=6. The first page offers one enabled window per day; the expander supports multiple rules but rejects overlaps.
- End earlier than start means overnight; equal times are invalid. Include previous-day carry-in and clip to an inclusive date horizon of 1–366 days.
- Reject ambiguous/nonexistent local-time endpoints and planning starts using UTC round-trip checks instead of guessing around daylight-saving changes.
- Store student-adjusted minutes separately in session state and create `SchedulingTask` objects from them; preserve original estimates and assignments.
- Keep all widgets rendered with stable keys so values survive reruns. Generate only on button click; hide stale results after edits. Reset demo explicitly restores defaults.
- Demo defaults are fixed October 10–17, 2026, with daily 18:00–20:00 availability. The expected baseline is 390 scheduled + 60 undated reading minutes unscheduled.
- Streamlit 1.66.0 is the only new directly declared dependency, installed in `.venv`. No database, account login, domain, external API, calendar, or public deployment is included.
- AppTest covers real widget interactions, retained values, adjusted minutes reaching the scheduler, invalid inputs/recovery, stale-result hiding, and warnings. Local HTTP/health checks passed; visual browser automation was unavailable.

## 14. Scheduling Constraints

A valid schedule must satisfy the following requirements:

- A session cannot occur after its assignment deadline.
- Two sessions cannot overlap.
- A session cannot occur outside an availability period.
- A session cannot exceed the maximum session length.
- Total scheduled work cannot exceed the daily study limit.
- A session must have a positive duration.
- The total session duration should equal the estimated assignment duration when enough time is available.
- An infeasible workload must produce a visible warning.

## 15. Testing Strategy

### Unit tests

Completed loading milestone: 15 model cases and 29 loader cases, all passing on October 19, 2026. Loader tests use pytest fixtures and temporary files. They cover multiple records, timezone offsets and UTC `Z`, null/default values, empty lists, malformed JSON, wrong structures, missing required fields, invalid dates/model values, record-context errors, and missing files. Scheduling and estimation tests below remain future work.

Unit tests will cover:

- Assignment data validation
- Duration-estimation rules
- Assignment splitting
- Deadline enforcement
- Overlap prevention
- Daily study limits
- Session-length limits
- Unschedulable workloads
- Missing due dates
- Time-zone handling

### Integration tests

Integration tests may cover:

- Loading and normalizing sample JSON
- Saving and retrieving database records
- Converting Canvas assignments into internal assignments
- Converting study sessions into Google Calendar events

### Manual interface tests

Manual testing will confirm that:

- Forms accept valid input
- Invalid input produces understandable feedback
- Schedules are displayed clearly
- The user can review sessions before calendar export
- Calendar events are not duplicated

## 16. Evaluation Plan

The project will be evaluated using both technical correctness and estimation quality.

### Scheduler evaluation

Possible measurements include:

- Number of overlapping sessions
- Number of sessions scheduled outside availability
- Number of sessions scheduled after deadlines
- Percentage of estimated work successfully scheduled
- Number of correctly reported infeasible assignments

A technically valid schedule should have zero overlaps and zero sessions outside permitted time.

### Estimator evaluation

The primary error measurement will be mean absolute error:

```text
absolute error = |estimated minutes - actual minutes|
```

```text
mean absolute error =
sum of absolute errors / number of completed assignments
```

The rule-based and regression estimators will be compared using the same test observations.

### Usability evaluation

If permitted, a small usability evaluation may ask users whether:

- The schedule was understandable
- The estimates appeared reasonable
- The sessions were appropriately divided
- The system reduced manual planning effort
- They would use a similar application

Any user study will follow the professor’s requirements concerning consent and student data.

## 17. Security and Privacy Plan

- Credentials will be stored in environment variables.
- The real `.env` file will be excluded from Git.
- A `.env.example` file will contain placeholders only.
- Assignment descriptions will not be sent to external AI services during the minimum viable product.
- Calendar events will be previewed before creation.
- Calendar event IDs will be stored to prevent duplicates.
- Testing will use synthetic or personally owned academic data.
- Sensitive student data will not be included in the public repository.
- Access will use the minimum permissions necessary.

## 18. Risks and Mitigations

### Insufficient training data

**Risk:** There may not be enough completion-time data to train an accurate regression model.

**Mitigation:** Build a rule-based estimator first and treat machine learning as an experiment or stretch goal.

### API authentication complexity

**Risk:** Canvas or Google authentication may consume significant development time.

**Mitigation:** Develop the core application using sample data before integrating either API.

### Excessive project scope

**Risk:** The combination of UI, APIs, databases, scheduling, and machine learning may exceed one semester.

**Mitigation:** Require only the minimum viable product and add integrations incrementally.

### Inaccurate duration estimates

**Risk:** Canvas metadata may not provide enough information for accurate predictions.

**Mitigation:** Allow user corrections, collect actual durations, and report estimation error honestly.

### Infeasible schedules

**Risk:** The student may not have enough available time to complete all assignments.

**Mitigation:** Report unscheduled work clearly instead of producing an invalid schedule.

### Time-zone errors

**Risk:** Canvas and Google Calendar may represent dates and times differently.

**Mitigation:** Store time-zone-aware date-times and test daylight-saving and deadline conversions.

### Duplicate calendar events

**Risk:** Running the export repeatedly may create duplicate events.

**Mitigation:** Store external event IDs and check them before creating new events.

## 19. Semester Milestones

### Milestone 1: Validated sample-data loading — complete

- Initialize the repository
- Add documentation
- Define sample assignment data
- Define and validate the Assignment representation
- Load sample JSON with datetime conversion and contextual errors
- Configure pytest
- Pass all 44 model/loader cases and verify the four sample records

### Milestone 2: Rule-based estimation — initial version complete

- Define a separate estimate representation and its tests
- Classify sample assignments
- Calculate initial duration estimates
- Validate estimates
- Add estimator tests

### Milestone 3: Scheduling engine

- Define study sessions, preferences, and a result containing unscheduled minutes/reasons
- Represent availability
- Split assignments into sessions
- Prioritize assignments
- Generate schedules
- Detect infeasible workloads
- Add scheduler tests

### Milestone 4: Streamlit interface

- Display assignments
- Accept availability
- Allow estimate adjustments
- Generate and display schedules
- Show warnings

### Milestone 5: Database persistence

- Add SQLite and SQLAlchemy
- Store assignments
- Store availability
- Store sessions and completion records

### Milestone 6: Canvas integration

- Authenticate using a personal development token
- Retrieve courses and assignments
- Save raw responses for development
- Normalize Canvas data
- Handle missing fields

### Milestone 7: Google Calendar integration

- Complete OAuth setup
- Read existing busy periods
- Preview proposed events
- Export approved sessions
- Prevent duplicate events

### Milestone 8: Estimator evaluation

- Collect actual completion-time observations
- Evaluate the rule-based baseline
- Train a simple regression model if sufficient data exists
- Compare errors

### Milestone 9: Final evaluation and presentation

- Complete system testing
- Document limitations
- Record demonstration data
- Prepare the capstone report
- Prepare the final demonstration

## 20. Definition of Project Success

The project will be considered successful if it can:

1. Load realistic assignment data.
2. Generate understandable duration estimates.
3. Accept student availability.
4. Produce non-overlapping study sessions within that availability.
5. Place sessions before deadlines whenever sufficient time exists.
6. identify and explain infeasible workloads.
7. Display the result through a usable interface.
8. Pass tests for the core scheduling constraints.
9. Demonstrate at least one external integration if time permits.
10. Document the accuracy and limitations of the estimation approach.

The project does not require a highly accurate machine-learning model or a production-ready multiuser service to be successful.

## 21. Current Status

### November 28 — checkpoint verification

Eric authorized committing/pushing the local LLM milestone and title classification. Fresh
suite: 859 tests pass in 34.10 seconds; dependency and whitespace checks pass. Personal notes,
temporary poster work, and ignored local data are excluded. No additional application behavior
changed during checkpoint preparation. User review/evaluation remains the next project task.

### November 23 — title hints for the original six fallback categories

A separate pure classifier infers quiz/discussion/reading/homework/essay/programming from
clear Canvas assignment titles after explicit quiz/discussion metadata is checked. Only title
text is used; conflicting/vague titles and unsupported types remain unknown. Reading Quiz is
quiz; specific types override generic homework. No new defaults: rule_based_v1 remains unchanged,
Qwen stays primary, stable IDs/student edits remain independent. Import caption explains hints.
55 added cases including Streamlit override preservation; 859 total pass. Re-import required
for existing snapshots. No accuracy claim, dependency, private request, commit or push.

### November 18 follow-up — Canvas content-storage compatibility

Fresh import now reports unsupported_location. The adapter omitted the officially documented
*.canvas-user-content.com storage domain; allow HTTPS/443 subdomains with no Canvas token or
cookies, retaining all PDF/redirect/URL checks. Eight regression cases cover direct/redirect
success and hostile variants; 804 tests pass. Preparation policy v4 invalidates old session
judgments. Actual rejected private hostname was not inspected; user re-import must verify
Homework #10. No live private API/model calls or cache deletion.

### November 18 follow-up — supplied Homework #10 PDF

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

### November 18 correction — usable text gets an LLM assessment

- Eric's reported missing-content help confirms pre-model rejection for PDF-backed homework;
  exact private file cause not inspected. Fixed confirmed blanket blocking of all preparation
  issues: readable PDF graphics/suspect symbols and unsupported/embedded reference links now
  become explicit warnings, not automatic fallback. Actual unreadable/failed/overlimit PDF
  content still blocks. Qwen may estimate when the remaining text establishes workload scope.
- Added specific content help, model insufficiency reason, and typed prompt-overflow fallback.
  PDF-linked jobs run first; display order unchanged. Per-task timeouts no longer suppress
  later tasks; definite unavailability still does. No student-edit or Calendar changes.
- automatic_v2/pdfprep_v2 and sufficiency_v3 invalidate prior cached judgments without clearing
  user files. Six new cases; 786 total pass. A fictional math PDF with graphics/reference link
  reached real local Qwen and received 45 minutes. Actual Homework #10 remains for user review.

### November 18 repair — Python HTTPS trust

- Canvas connection error reproduced without tokens as SSLCertVerificationError; missing
  default Python CA file. Added project-local verified HTTPS context augmenting default roots
  with installed certifi, declared directly in requirements. Canvas API/PDF openers use it;
  no TLS verification bypass or system/global changes. Tokenless HTTP 401 confirms TLS works,
  not private authentication. Streamlit restarted for user retry. 780 total tests pass.

### November 18 increment 4 — automatic Streamlit estimation and reuse

- Selected Canvas work now uses the description/PDF/local-Qwen pipeline before workload
  controls and generation. Sample mode keeps rule_based_v1 and the historical demo unchanged.
  Existing Review your workload gains compact progress/source/fallback status; no estimate button.
- automatic_estimation owns orchestration; estimation_ui is a thin Streamlit adapter;
  estimate_cache owns private local JSON reuse. No new dependency. Existing connection is
  cloned in memory for file reads; never reloads credentials or gives them to Qwen.
- Session memoization prevents repeated work on reruns/reselection. Fresh imports recheck
  linked PDF bytes/text before durable model reuse, catching edits at unchanged URLs. Keys
  hash connection scope, source/type, configured model/prompt/preparation settings, text/issues
  and PDF digests. Same-tag manual weight replacement is not independently detected.
- Successful/model-insufficient outcomes persist seven days, at most 500 entries/2 MB, atomic
  0600 writes in ignored .local/estimation_cache.json. No raw inputs, PDFs, credentials or IDs;
  explanations are private result text. Transient/content-retrieval failures stay session-only.
  Corrupt storage is preserved; errors warn without blocking session estimates.
- Missing model/timeout stops repeated model attempts for the import. Explicit re-import
  retries transient failures. Automatic inference limit 30s; batch 90s soft budget checked
  between tasks/after preparation. In-flight bounded PDF preparation can exceed the soft budget.
- Automatic results never become student adjustments. Untouched planning minutes follow new
  estimates; explicit/saved edits remain authoritative. Source/document/result signatures keep
  old plan reviews stale even when edited minutes match. No automatic Calendar writes or
  schedule generation; reviewed export and recovery remain covered by existing regressions.
- Baseline 742 passed in 22.29s; new tests first failed with missing modules. 34 new tests,
  776 total pass; cache and new transports are isolated globally in tests. Includes AppTest
  automatic calls/reuse/edits/fallback, PDF bridge, budget handling and cache durability/expiry.
- No private live files, Canvas/model/Calendar requests, model downloads, new dependencies,
  commits or pushes. Next: user review in local app and agreed real-file verification, then
  actual-active-time evaluation. Do not claim measured improvement from these tests.

### November 17 increment 3 — readable PDF backend complete

- Added description-local Canvas link discovery/context/identity, separate authorized metadata/
  byte transport, isolated selectable-text extraction, and prepared-input bridge to step-1
  validation/fallback. No app call sites, rule-based estimator, scheduler, student adjustments,
  Calendar behavior, cache or automatic UI changed. No private live Canvas files or model calls.
- PDF downloads stay in memory; subprocess receives bytes via stdin and returns page-marked
  text/issues. Added necessary pinned pypdf==7.1.0 in .venv only. No PDF retention or OCR.
- Canvas credentials go only to configured origin on initial requests; redirects are validated
  and credentialless. Course-scoped metadata and file identity are checked, plus MIME/byte
  signatures/length, allowed HTTPS storage hosts, bounded redirects/reads/time. Unsupported
  external/custom hosts fall back rather than leaking credentials or crawling arbitrary sites.
- Limits: 5 MB/PDF, 20 pages, 60,000 extracted characters, five documents, 20 description
  links; 128 KB metadata; 45-second/file network budget and up-to-15-second socket waits.
  Extraction child has 10-second parent timeout, five-second CPU cap where supported, and
  library decoding limits. No strict RAM cap or absolute trickle-proof network timeout claimed.
- Detectable blank/encrypted/corrupt/overlimit/visual content is reported. Some math, tables,
  diagrams and reading-order errors cannot be detected. Conservative flags include decorative
  graphics and unresolved external/non-PDF links; this can reject otherwise sufficient work.
  Optional context is preserved, not automatically classified as required. Any known gap skips
  inference; overbudget model input still falls back without silent truncation.
- Preparation is tied to assignment ID/source fingerprint and deduplicates a file within one
  assignment, retaining labels/context. Instruction pages are not automatically assigned reading.
- Baseline 652 passed in 18.76 seconds. Tests first failed with missing modules; 90 new offline
  cases cover actual synthetic PDF extraction, mocked transport/security, association, bounds,
  no saved PDFs and estimator fallback. Full suite 742 passed; pip check clean. No commit/push.
- See handoff implemented-step-3 section for exact interfaces/limits. Stop for review before
  step 4 (automatic UI/reuse); live private file verification requires an explicit scope.

### November 17 increment 2 — local Ollama adapter and fictional live checks

- Added ollama_provider.py using standard-library HTTPConnection to fixed loopback Qwen3:4b;
  no downloads, proxies, redirects, hosted fallback, credentials, tools, or retries. Provider
  extracts bounded final content; outcome validation remains in llm_estimator.py.
- System policy/schema implements conservative active minutes and sufficiency assessment.
  Data is a separate untrusted JSON message. v2 adds missing-attachment guidance after the
  initial nonthinking prompt invented a problem count. This is evidence that model sufficiency
  judgment alone is insufficient; future content preparation must preserve known gaps.
- Default think=false; explicit thinking=True available for comparison. Initial thinking-enabled
  complete inputs produced rejected envelopes at 52.44/52.19 seconds; precise causes were not
  captured. Final v2 nonthinking brief input declined in 3.28 seconds; complete six-question
  calculus text estimated 45 minutes in 3.04/2.54 seconds. These are fictional smoke results,
  not completion-time accuracy or controlled cold/warm measurements. Model was already resident.
- Socket budgets/deadline checks, bounded chunk reads, response closure, HTTP/error translation,
  and rejection of incomplete/length-limited/tool-call/unexpected-model responses are tested.
  Budgets: 12,000 system/data UTF-8 bytes, 128,000 HTTP response bytes, 16,384 context tokens,
  2,048 output tokens. Overbudget input fails rather than being silently truncated.
- Baseline 602 passed; 50 new offline HTTP cases; full suite 652 passed. Opt-in reproduction:
  `.venv/bin/python -m scripts.check_ollama_estimation` (three fictional requests; never part
  of default pytest). No new dependencies, private assignments or Canvas/Calendar calls.
- No rule-based/scheduler/UI/student-adjustment changes. No PDF extraction, reuse cache,
  automatic page integration, commit, or push. Review this adapter before increment 3.

### November 17 increment 1 — mocked contract and fallback complete

- Baseline rerun: 533 passed in 19.05 seconds. Added the separate provider contract/parser/
  fallback module and 69 synthetic/mocked tests, after observing the expected missing-module
  failure. Full suite: 602 passed. No dependency or live/private provider/API request.
- See section 12 and the handoff for exact outcomes, bounds, failure reasons, and timeout
  responsibilities. No changes to rule_based_v1, student edits, scheduling, or Calendar behavior.
- No actual information assessment/prompt or model transport is implemented; supplied mock
  responses exercise handling only. PDF, cache, automatic estimation UI, and live trials remain
  future increments. Stop for Eric's review before increment 2. No commit/push.
- Earlier documentation edits in this working tree are preserved. The documentation-only
  authorization below is historical and superseded by Eric's request for increment 1.

### November 17 decisions — local automatic estimation, documentation only

- Application code remains at the rule-based checkpoint. No LLM provider integration, PDF
  retrieval/extraction, sufficiency checker, or estimate cache has been implemented.
- Selected Qwen3:4b/local Ollama on Eric's M1 Pro/16 GB Mac; manual tests are user-reported,
  not agent verification. Sufficient descriptions/PDF text permit conservative direct LLM
  estimates; missing essential content and failures use rule_based_v1. Keep student edits
  independent. Automatic selected-assignment estimation will use the existing workload UI.
- Section 12 and [the handoff](llm-estimation-handoff.md) hold the agreed policy, evidence,
  boundaries, and staged implementation. They supersede earlier provider-undecided and
  explicit-estimation-button proposals. AGENTS.md/README were not edited in this scoped update;
  their undecided-provider wording predates these decisions.
- Last verified earlier in this conversation: 533 tests passed in 18.74 seconds; local main
  and GitHub main matched f7215a3. This documentation update does not imply a new test run.
- Eric explicitly requested not to start increment 1 yet. No application/test/dependency
  changes, model downloads, private API/model requests, commits, or pushes in this update.

### November 16 checkpoint — ready for LLM estimation work

- 533 tests pass; baseline local MVP and additional Canvas/Calendar workflow implemented.
- Changes since 246c1fd: undated work simplified to manual deadline or skip; removed module
  inference; deleted Google exports automatically become ready again when their time is free,
  with new stable replacement IDs; removed redundant manual deletion review, kept unfinished
  export recovery and duplicate/ownership protections. No automatic remote update/delete.
- Owner reported live export and deleted-session re-export working. Agent tests use mocks;
  no real-account data was fetched by the agent. The apparent earliest-deadline issue was a
  lack of pre-deadline availability, reproduced correctly and confirmed by the owner.
- Next requested milestone is LLM-assisted duration estimation. Rule-based estimates and
  independent student overrides remain authoritative fallback/review controls. Accuracy,
  local/hosted runtime, budget, and provider/model are not assumed. See the LLM handoff.
- Historical counts/removed module and deletion-panel designs below are retained as history.


### November 16 update — remove obsolete deleted-session review

- Full suite: 533 passing cases.

- User confirmed automatic re-export works and requested removal of the now-redundant
  Review deleted planner sessions panel. Removed its UI, state, and manual review service.
- Automatic generation/preview checks, local receipt history, stable replacement IDs, and
  duplicate/ownership safeguards are retained. Review unfinished exports remains because
  pending/uncertain attempts are distinct from confirmed deleted exports.
- Adapted useful former manual-review tests to the automatic flow and retained coverage of
  timeout-after-create retry, repeated replacements, moved events, stale approval, atomic
  retirement/reappearance checks, failed reads/saves, and account isolation. Removed only a
  duplicate generation test; added a page assertion that unfinished recovery remains visible.
- No new dependencies, core scheduling changes, private-data access, or calendar writes.
  Earlier optional-panel descriptions below are historical and superseded.


### November 16 update — automatic detection of deleted exports

- Full suite: 534 passing cases.

- User requested that deleted sessions become exportable when calendar time is free, without
  the extra manual deletion acknowledgment introduced earlier. That new instruction supersedes
  the separate-confirmation requirement for normal Generate/Preview flows.
- Generate rechecks missing/cancelled confirmed receipts, retires old local IDs, and plans
  the released minutes. Preview checks future sessions and busy time, rechecks remote absence,
  retires eligible receipts, and checks stable replacement IDs before presenting ready rows.
- New IDs remain deterministic across retries/restarts; old receipt history is preserved.
  Existing events are recognized without duplicates; changed/moved events are not overwritten.
  Pending/uncertain records retain their recovery path. Read failures never count as deletion.
- No Google write during generation/preview. Actual creation requires fresh preview/approval;
  preview ID binding prevents a stale approval from sending a replacement. Generate clears
  the old export snapshot. Optional manual deletion review remains for older receipts.
- No new dependency or change to estimator/core scheduler. Agent tests use synthetic records,
  mocked Google calls, and temporary ledgers; no private live data was fetched or modified.


### November 9 update — intentional Calendar deletion recovery

- User confirmed manually deleting exported sessions caused generation to block. Existing
  behavior detected missing receipts but offered no acknowledgment path. Baseline 512 passed.
- Add separate calendar_review service and main-page deletion review: explicit read-only
  check, selected receipts, approval, recheck all remote states, then one atomic local update.
  Only confirmed exports for the current verified account/calendar can be released.
- Persist deleted receipt tombstones; deterministic replacement IDs avoid reusing cancelled
  IDs while remaining stable across retries/restarts. Existing receipts remain compatible.
  Export previews bind actual event IDs so an old approval cannot send a new replacement.
- Core estimator/scheduler unchanged; generate retains remaining verified bookings and busy
  checks, then plans released minutes again. No automatic Google insert/update/delete.
  Moved/edited events still block for manual review; uncertain attempts use existing recovery.
- 524 tests pass, including full UI delete-review-regenerate-reexport, repeat deletions,
  post-creation timeout recovery, stale selection/approval, event reappearance, account changes,
  failed reads, and failed local saves. Tests use mocks/temporary files; no live private reads.


### November 9 update — simplify undated work to manual deadline or skip

- Full suite: 512 passing cases after retiring removed-feature tests.
- User requested removal of module-based planning and all automatic week options. UI now
  offers Do not schedule (default) or Manual deadline. Skipped selected work remains fully
  accounted as unscheduled; deselecting removes it from requested totals.
- Removed Canvas module/item methods, module catalog/metadata, automatic module lookup,
  and weekly-priority adapter with tests for those retired features. Use the existing
  scheduler offline and existing calendar-aware adapter when Google checks are enabled.
- resolve_tasks builds only explicit manual target inputs and never mutates Assignment;
  real Canvas deadlines win. Legacy saved module/week choices load as skip. Manual targets,
  current classes, reconnect flags, and unrelated preferences survive normalization.
- No automatic Canvas or Calendar writes, dependency, database, commit, or push added.
  Earlier module-week entries below are historical and superseded by this decision.


### November 9 update — undated workload review and module-week tracking

- 531 tests pass. Exact normalized Roll Call Attendance/Attendence is filtered from Canvas
  workload import; other attendance-related work remains. The student's Select Classes to
  Import label is preserved; updated its stale test expectation.
- DeadlineChoice and resolve_tasks build separate scheduling inputs: real Canvas due dates
  win, student deadlines are explicit, and week-based assumptions use the planning horizon
  as a cutoff rather than inventing a Sunday due date. Originals remain unchanged.
- User clarified that end of week means last relative to dated work, not a Sunday cutoff.
  Reserve all dated work first. Weekly work waits until the latest related dated-work day
  and session end, can spill into later weeks, and waits when related dated work is unplaced.
  Confirmed module mappings define related work where possible; otherwise use due-date week.
- Pure build_reviewed_schedule composes existing calendar/core scheduling stages, preserving
  daily/session capacity, external busy periods, retained bookings, and minute accounting.
  Core estimator/scheduler algorithms are unchanged; priority lives in the planning adapter.
- Paginated read-only module/item methods, separate canvas_modules conversion, explicit
  first lookup, per-module Monday mapping, and reviewed assignment module selection. Direct
  assignment and explicit quiz/discussion ID links only; no title/date guessing. Gaps warn.
- Canvas choices/module weeks persist in ignored owner-only preferences. Re-import refreshes
  membership for configured module choices. Missing/ambiguous mappings require review.
  New real Canvas dates override saved student targets. No database/dependency added.
- Verification used mocks/synthetic records only. Existing calendar reconciliation remains
  separate; no Canvas writes, automatic calendar moves/deletes, commit, or push.


### November 9 update — local connection and current-class restoration

- 499 passing tests. Separate local_preferences storage and resume_ui helpers persist only
  mode, Canvas site/current class IDs, and per-service resume flags in ignored owner-only JSON.
- Remembered Canvas connections restore accessible courses and freshly import saved classes
  once per browser session. Inaccessible selections are reported; course choices remain
  editable and site-specific. No private course/assignment snapshot is written to disk.
- Google restoration reuses/refreshes Keychain authorization with allow_interactive=False;
  no automatic browser login, calendar creation, export, or retry loop. Disconnect disables
  the service's resume flag, while keeping class selections. Forget also removes credentials.
- Existing installations connect once to enable resume; no startup credential migration.
  Generated schedules, assignment/session selections, and export approval stay temporary.
- Tests use temporary preferences, synthetic records, and mocked Keychain/API calls. No new
  dependency, database, estimator/scheduler changes, or live private API calls by the agent.


### November 8 update — reviewed export and calendar-aware planning

- User requested existing-event conflict avoidance now and confirmed normal Calendar events,
  not Google Tasks. Calendar-aware planning wraps the unchanged estimator/core scheduler.
- Separate calendar_planning (pure interval/accounting logic), calendar_export (intent ledger,
  ownership, preview/write/recovery), and calendar_export_ui modules. No new dependency.
- Read calendar names/IDs with calendar.calendarlist.readonly and occupied intervals with
  calendar.events.freebusy. Reauthorize old consent explicitly. Selected-calendar failures
  block planning/export; all pages and per-calendar free/busy errors are checked.
- Subtract busy intervals conservatively at minute boundaries. Preserve verified future
  planner bookings and account for them against requested minutes and local daily capacity.
  Keep every requested minute as booked/proposed/remaining. Historical sample dates remain.
- Explicit session selection, read-only remote preview, approval, and immediate conflict
  rechecks precede writes to the dedicated ownership-marked calendar. Stable UUID-derived
  event IDs plus an owner-only atomic local intent ledger protect retries and restarts.
- Failed/uncertain/not-attempted results remain visible; explicit recovery reuses recorded
  IDs. Never update/delete events, notify attendees, or silently replace changed bookings.
- Limits: selected calendars only; Free events do not block. No atomic Google check/insert
  transaction; races remain possible. Changed existing bookings and conflicts involving
  retained bookings require manual review. Automatic reconciliation is deferred.
- Full suite: 484 passing cases. All agent verification is offline with mocked
  HTTP/OAuth/Keychain and synthetic data;
  the user must review live account behavior locally. No private API request or event write
  was performed by the agent. No commit or push requested.


### November 8 update — step 4 Google connection implemented, live check pending

- Full suite: 444 passing cases; pip check reports no broken requirements.
- Local Desktop OAuth opens Google's browser page on explicit action. Keychain stores
  renewable credentials and dedicated-calendar metadata. Saved access is reused/refreshed;
  expired/revoked authorization has an explicit reauthorization action.
- Request only calendar.app.created plus OpenID identity. Verify Google's ID token and
  compare the subject before reusing calendar metadata on fresh authorization. Same-account
  reconnection preserves the calendar; switching accounts starts with no selected calendar.
- Separate Google authentication, calendar REST, and Streamlit modules. No event methods,
  broad calendar-list access, existing-event conflict avoidance, or public hosting were added.
- Calendar creation is explicit. Save a pending marker first, preserve the resulting ID,
  and block uncertain retries. Recovery checks a saved ownership marker before selecting
  an existing calendar. Definite permission rejection allows a later corrected attempt.
- Tests use synthetic credentials, mocked OAuth/HTTP/Keychain, and offline SDK checks.
  First real account authorization and calendar creation remain to be exercised locally.

### November 7 update — step 3 scheduling from Canvas imports

- Selected Canvas assignments feed the existing estimator, separate duration overrides,
  and unchanged scheduler. Integration tests verify sessions, warnings, and exact per-task
  accounting with submitted work excluded unless explicitly selected. 401 cases pass.
- Canvas starts with an editable next-minute local planning start and a 14-day inclusive
  horizon; Use current dates updates it explicitly. Sample dates remain October 10–17, 2026.
  Date edits are retained separately for each source during the session.
- Canvas duration edits are saved by stable ID in an owner-only, atomically replaced JSON
  file under ignored `.local/`. UI memory also retains edits when widgets disappear.
  Read/write failures warn rather than preventing an in-memory plan. No full database,
  new dependency, scheduling change, or private live API retrieval was introduced.
- Agent verification uses mocked Canvas responses with the actual estimator/scheduler
  and the independent constraint audit. The student's real-account run remains a local
  demonstration check; no live-account success is claimed from synthetic tests alone.

### November 5 update — readable dates and optional local token persistence

- 376 tests pass. All deadline/session tables use the shared display formatter;
  date/time controls use MM/DD/YYYY and AM/PM. Source timestamps remain unchanged.
- The user supplied a screenshot of a real Canvas import. The agent's verification
  continues to use synthetic records and mocked Keychain storage.
- Optional Remember token saves to native macOS Keychain via `keyring==25.7.0` only
  after successful course retrieval. Blank-token Load courses reuses the saved token
  for that site; Forget saved token deletes it and disconnects. Refresh does not fetch
  Canvas data automatically, and saved tokens never prefill the password field.
- This is a single-user local feature, not hosted account persistence. No database,
  scheduling rule changes, or plaintext credential fallback were introduced.

### November 4 update — Canvas import implemented, live verification pending

- Read-only client, all-page course/assignment retrieval, safe failure reporting, and
  explicit local Streamlit connection/import actions are implemented; 347 tests pass.
- The student supplied the public Canvas site root `https://cilearn.csuci.edu`.
  No live requests or real assignment inspection were performed by the agent.
- `canvas_import.py` wraps the existing `Assignment` with student submission status
  and a default-selection flag. This avoids changing estimator/scheduler models.
- Preserve effective student `due_at` with date overrides enabled. Namespace IDs by
  Canvas host, course ID, and assignment ID. Quiz/discussion mapping requires explicit
  submission metadata; everything else uses the existing unknown-type fallback.
- Course failures, invalid records, and duplicate IDs are reported as coverage gaps.
  Successful courses remain inspectable; stale snapshots are cleared before refresh.
- The local password form creates an in-memory client. No secret file, new dependency,
  database, Canvas write, Google integration, or public deployment was introduced.
- Scope now prioritizes the owner's local Canvas demonstration, followed by reviewed
  Google Calendar export. The older SQLite-first sequence below is historical.

The following paragraphs record prior checkpoints.

As of October 19, 2026, milestone 1 is complete. `load_assignments(path: str | Path) -> list[Assignment]` reads UTF-8 JSON, preserves input order, converts ISO 8601 dates, and creates validated model objects. It requires a top-level list and object records. Required fields must be present; `due_at: null` is permitted. Omitted points/description use model defaults. Unknown fields are rejected by the constructor.

Malformed JSON produces a ValueError with file and syntax location. Record errors produce ValueError with a one-based record number and relevant field. File-access errors propagate. Invalid records stop loading rather than silently returning a partial list. The synthetic sample contains quiz, essay, reading, and programming records; exactly one has no deadline or points.

The initial estimator and DurationEstimate model are now implemented. All 79 cases pass: 36 model, 29 loader, and 14 estimator cases. Sample estimates are quiz 30, essay 180, reading 60, and programming 180 minutes. Scheduling representations are now implemented with 94 additional cases (173 total passing). As of October 20, step 5 adds the simplest working scheduler with 21 additional cases (194 total passing). It places, splits, and continues work, orders tasks by deadline/ID, enforces session and daily limits, and returns accounted remaining work. At the step 5 checkpoint, UI, persistence, and external integrations were not implemented. Step 6 now adds readable failure messages and the independent constraint audit: 219 total passing (97 scheduling-model and 43 scheduler cases, plus the original 79). Placement behavior is unchanged. As of October 21, the first Streamlit interface is implemented (253 total passing: prior 219 + 20 weekly-availability + 14 interface cases). The user explicitly deferred the standalone pipeline demonstration to prioritize the meeting interface. The page connects loading, estimates, student minute adjustments, weekly expansion, and scheduling; persistence and external integrations remain deferred. Next: review the interface and rehearse the demo.

Known limitations: existing mutable models can bypass construction validation; assignment loading still accepts NaN/infinite points and duplicate IDs (scheduling results reject duplicate task IDs); dependency versions are not fully pinned; deadlines in sample data are fixed and now past. These are documented follow-ups, not silently completed work.

The earlier September-to-December schedule and proposed October 6-to-November 2 acceleration were planning targets, not completion evidence. The accelerated dates need reassessment against the actual checkpoint. Prioritize the tested sample-data MVP and final documentation; attempt optional integrations only after it is stable. Confirm final delivery date and local-versus-public deployment expectations with the professor.

## 22. Immediate Next Tasks

**Current next action: user review of completed increment 4.** No further milestone is authorized.
Earlier documentation/increment-1 holds were superseded by Eric's later requests. Read section 12 and
[the complete handoff](llm-estimation-handoff.md) before the next implementation task.

1. For the next requested increment, verify Git/source and rerun the 859-test baseline with
   the project's .venv, preserving existing changes. Explain files/interfaces and new Python
   syntax before writing behavior.
2. Completed first focused increment: synthetic/mocked tests, separate provider/result contract,
   information-sufficiency outcomes, strict positive whole-minute/explanation/provenance
   validation, and explained baseline fallback. Test malformed/missing/invalid output,
   insufficient information, timeout, unavailable model and provider failures; establish
   bounds and validate ranges/breakdown sums if included. No live inference, PDF retrieval,
   UI changes, or cache yet. Stop after this tested component for review.
3. Completed local Ollama/Qwen3:4b transport and fictional paired checks. Review configuration,
   timing/quality limitations and the opt-in smoke command. A controlled cold/warm benchmark
   remains future evaluation. No automatic model download or hosted-provider fallback.
4. Completed selectable-text PDF preparation/extraction with synthetic fixtures, mocked file
   retrieval and explicit estimator bridge. Review documented limitations. Obtain appropriate
   scope before actual private Canvas-file/local-model testing; scans/OCR remain deferred.
5. Completed automatic selected-assignment estimation, private JSON reuse, compact progress/
   fallback status and existing review/help explanations. No estimate button, repeated work
   on normal reruns, endless retries, or silent override edits. Review in the local app;
   private live-file verification remains a separate agreed check.
6. Preserve sample dates, manual/skip undated planning, scheduler/accounting, Canvas read-only
   behavior, busy-time checks, reviewed exports/re-exports, and unfinished-export recovery.
7. Evaluate against actual active completion time when available, comparing with the baseline
   and tracking shortfalls, excess time, latency, and failures. Manual promising trials and
   synthetic tests do not establish accuracy or personalization.

Database work, model training, public/multiuser deployment, Canvas feeds, hybrid timing-formula
implementation, and broader Calendar reconciliation remain deferred. Do not restore removed
module inference or the deleted-session review panel. Do not add unnecessary dependencies.

Historical implementation sequence:

1. Loading milestone committed as `8ffa2c4`.
2. Estimate representation, validation, and tests completed; review the implementation.
3. Base-duration rules, fallback, and explanations completed in `d63da55`.
4. Availability, preferences, sessions, tasks, and accounted scheduling results completed.
5. Simplest scheduler completed with incremental tests and explicit unscheduled-work reports.
6. Failure messages and boundary/constraint audit completed; standalone pipeline demonstration deferred at user request.
7. First Streamlit interface, weekly availability expansion, editable minutes, and warnings completed; review and rehearse the local demonstration. (This is the interface step the user referred to as step 8.)
8. Evaluate and document the core MVP before adding SQLite, Canvas, or Google Calendar.
9. Collect completion-time observations for estimation evaluation; local LLM/regression experiments remain optional.
10. Prepare the report, repeatable demonstration, and deployment appropriate to course requirements.

At each milestone, verify tests, review changes, record decisions and limitations in the journal, and make a focused Git checkpoint. New chats should read `AGENTS.md`, the README, this status section, and the journal, then verify source and Git state. Do not assume prior conversation access or treat exploratory ideas as approved scope.
