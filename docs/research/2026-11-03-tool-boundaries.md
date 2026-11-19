# Research: orchestration and browser-control boundaries

**Question.** What documented capabilities and constraints of n8n, Browser Use,
and LangGraph matter for a supervised workflow that starts with LinkedIn
job-alert email URLs, assesses a job page, prefills an observable browser, and
leaves submission to a person?

**Scope.** This note records integration-boundary facts from first-party
documentation. It deliberately does not select an architecture, assess
LinkedIn's terms, or authorize automated submission. Sources were checked on
2026-11-19.

## Boundary contract to preserve

The following records can remain independent of the particular orchestrator or
browser provider:

| Boundary | Required information / operation |
| --- | --- |
| Alert intake | Receive a message reference and its raw or normalized contents; extract candidate job URLs; retain source message identity and received time. |
| Opportunity assessment | Given a canonical URL and retrieved page material, return a normalized assessment plus provenance, retrieval time, and an explicit unavailable/incomplete result. |
| Review decision | Create a durable review request containing the assessment, draft/prefill data, and one of approve, reject, or edit. |
| Browser session | Start or attach to a visible local session; stop automation at a human-review checkpoint; return session identity, current URL/state, and any prefill outcome. |
| Submission | Accept only an explicit human-confirmed outcome. A prefill success is not a submission. |
| Audit | Correlate the alert, opportunity, review decision, browser session, and final human outcome with stable identifiers. |

This is an interface observation, not a product choice: all three products can
be attached at one or more of these boundaries, while the record formats and
identity rules remain application-owned.

## n8n: intake, HTTP work, pauses, and execution visibility

* **Alert intake.** The Gmail Trigger starts a workflow for newly received
  messages on a configured poll time. It requires a Google credential and can
  filter by label, Gmail search, read state, and sender. Simplified output
  contains message identifiers, labels, and headers; raw output is also
  available. Its documented default is 10 and maximum is 50 emails per poll;
  excess unread messages are queued for later polls. Treat URL extraction and
  source-message deduplication as downstream application work rather than as a
  property of a trigger. [Gmail Trigger](https://docs.n8n.io/integrations/builtin/trigger-nodes/n8n-nodes-base.gmailtrigger.md)

* **Page retrieval versus a browser.** The HTTP Request node makes REST API
  calls, with configurable methods, authentication, headers, redirects,
  batching, and response handling. The HTML node extracts supplied HTML using
  CSS selectors; it does not execute JavaScript in an HTML template. Therefore
  these nodes define an HTTP/static-document boundary, not a guarantee that a
  JavaScript-rendered or authenticated job page can be read. A browser-capable
  component needs to supply any rendered page material through the assessment
  boundary. [HTTP Request](https://docs.n8n.io/integrations/builtin/core-nodes/n8n-nodes-base.httprequest.md)
  [HTML](https://docs.n8n.io/integrations/builtin/core-nodes/n8n-nodes-base.html.md)

* **Human pauses.** The Wait node persists paused execution data to the n8n
  database and resumes on time, schedule, webhook, or form submission. A
  webhook resume URL is unique per execution and supports authentication
  options. Separately, n8n's AI-agent tool review pauses before configured
  tools: approval executes the AI-specified input and denial cancels it. That
  documented review is scoped to tools connected to an AI Agent node, so a
  product-specific review screen and explicit "human submitted" outcome remain
  separate concerns. [Wait](https://docs.n8n.io/integrations/builtin/core-nodes/n8n-nodes-base.wait.md)
  [Human-in-the-loop for tools](https://docs.n8n.io/build/integrate-ai/ai-examples/human-in-the-loop-for-tools.md)

* **Observability and sensitive data.** n8n records workflow executions and
  offers execution lists, re-runs, custom execution data, and execution-data
  redaction. Redaction hides input/output while retaining status, timing, and
  node names. Correlation identifiers should be explicit execution metadata;
  credentials, full alert bodies, and browser-session credentials should not be
  assumed safe merely because a workflow is inspectable. [Understand executions](https://docs.n8n.io/build/understand-workflows/understand-executions.md)

## Browser Use: open-source local browser control and human review

* **Select local mode explicitly.** In the current open-source package,
  `Browser()` uses a Browser Use Cloud browser by default. The local choices
  are `Browser('chromium')` (or the compatibility form `Browser(local=True)`)
  for a locally launched browser, and `Browser('chrome')` to attach to the
  user's already-open Chrome after remote debugging has been enabled. The
  pilot must use an explicit local choice; it does not need Browser Use Cloud.
  [README: local browser options](https://github.com/browser-use/browser-use#quickstart)
  [Migration guide: browser modes](https://github.com/browser-use/browser-use/blob/main/MIGRATING.md)

* **Use a visible, dedicated job-application browser.** A local Chromium
  browser can be launched visibly with `headless=False` and given a dedicated
  `user_data_dir` so its login state persists across sessions. This is a better
  default than attaching to the candidate's everyday Chrome: `Browser('chrome')`
  gives the automation access to the open Chrome and its logins, while a
  dedicated profile bounds the bot-controlled session to job-search use. The
  visible local window itself is the review surface; no cloud `live_view_url`
  or cloud-session handoff is involved. [README: local browsers and profiles](https://github.com/browser-use/browser-use#quickstart)

* **Human review is a product checkpoint, not a Browser Use cloud feature.**
  The application should direct the agent to fill only allowed fields, stop
  before the submit control, and mark the visible window as ready for review.
  The candidate can then inspect and edit that same local browser and submit
  manually. If later automation is needed in the still-open session, Browser
  Use supports follow-up tasks and `keep_alive=True`; the product must define
  when that continuation is permitted. [README: follow-up tasks and keep-alive](https://github.com/browser-use/browser-use#quickstart)

* **Local control has a security boundary.** Browser Use documents that local
  Chromium and profile-copy modes expose an unauthenticated debugging port on
  `127.0.0.1`; on a shared machine, another local user could attach to the
  browser and its logins. The pilot should therefore assume a single-user
  machine, protect the dedicated profile directory, and avoid treating the
  browser-control connection as an authorization mechanism. [README: secret and local-browser trust model](https://github.com/browser-use/browser-use#quickstart)

* **No implicit submission proof.** Local browser control establishes the
  ability to navigate and prefill, not the domain fact that a job application
  was submitted. Preserve submission confirmation as an application-owned,
  explicitly human-recorded event, with any confirmation-page evidence
  attached as provenance. This is an inference from the documented API scope.

## LangGraph: a later orchestration runtime

* **Orchestration rather than connectors.** LangGraph describes itself as a
  low-level runtime for long-running, stateful workflows, with durable
  execution, streaming, human-in-the-loop, and persistence. Its documentation
  does not present Gmail intake or browser control as native capabilities;
  those remain application nodes/tools behind the intake and browser-session
  boundaries. This is an inference from the documented runtime scope.
  [LangGraph overview](https://langchain-ai.github.io/langgraph/)

* **Durable review interaction.** `interrupt()` pauses execution for external
  input. It requires a checkpointer and `thread_id`; its JSON-serializable
  payload reaches the caller, and `Command(resume=...)` continues the same
  thread. Event streaming surfaces interrupt/state information, which a custom
  review UI can consume. This maps directly to a durable review-decision
  boundary, provided the application keeps its own opportunity and browser
  session identifiers in graph state or referenced records. [Interrupts](https://langchain-ai.github.io/langgraph/how-tos/human_in_the_loop/breakpoints/)

* **Replay constraint.** On resumption, a LangGraph node starts again from its
  beginning. Operations before an interrupt can repeat, so documentation calls
  for idempotent side effects or for placing effects after the interrupt/in a
  separate node. Browser creation, prefill requests, external writes, and
  notifications must therefore have application-owned idempotency keys rather
  than relying on a graph pause as an exactly-once boundary. [Interrupt rules](https://langchain-ai.github.io/langgraph/how-tos/human_in_the_loop/breakpoints/#rules-of-interrupts)

* **Persistence boundary.** Checkpointers retain thread-scoped graph state for
  interruption and fault tolerance, while stores retain application-defined
  data across threads. Keep durable opportunity identity, audit history, and
  submission status independently meaningful so a later runtime change does
  not require treating a LangGraph checkpoint as the system of record.
  [Persistence](https://langchain-ai.github.io/langgraphjs/how-tos/cross-thread-persistence-functional/)

## Cross-tool implications (without choosing a stack)

1. **Use the application as the system of record.** n8n execution IDs,
   Browser Use session/profile references, and LangGraph thread IDs are
   integration identifiers. Map them to an application-owned opportunity and
   review record; do not use any one as the sole identity for the job
   opportunity or submission.
2. **Separate retrieval from browser rendering.** An email URL and an HTTP
   response can be sufficient for some assessments, but neither establishes
   that an authenticated, dynamically rendered job page is available. Make
   retrieval result/provenance explicit before assessment.
3. **Make review and submission distinct.** n8n and LangGraph can pause for
   approval; with local Browser Use, the product stops automation and leaves
   the visible browser to the person. Those mechanics should authorize only
   the next bounded operation; they do not turn a prefill or approval into an
   application submission.
4. **Design every external effect for retries.** Email polling, workflow
   re-runs, browser-session expiry, and LangGraph node replays all mean that
   intake, session start, prefill, notification, and tracking updates need
   deduplication/idempotency at their respective boundaries.

## Source quality

Every linked source above is official product documentation or the product's
own source repository. Statements marked as an inference are limited to the
integration boundary implied by the stated product scope; they are not a
recommendation or an architectural decision.
