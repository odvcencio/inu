# Inu (犬 · β&)

Inu is a Kuda coding agent. Pipe in a task, drive a tool loop from your harness, or assign a batch to an Eusocia swarm. Each task gets a separate Cells workspace. Inu is Japanese for dog, paired here with β Andromedae.

## Try it without a model

On Linux, put Cells 0.8.0 and its shim on your path. Run these commands in a project directory. The first command assumes you are in the Inu checkout or extracted source archive.

```sh
mkdir -p dist
kuda build -o dist/inu cmd/inu
export PATH="$PWD/dist:$PATH"

printf 'Read the CLI tests.\n' | inu assign birch | inu run --harness /bin/cat --json
```

The echo harness returns the prompt verbatim. The JSON result includes the agent name, Cells workspace, exit code and output. Keep the workspace name for review. Plain mode writes the output to stdout and the review command to stderr.

## Run a coding task

Start a local server that accepts non-streaming chat completions at `http://127.0.0.1:11434/v1/chat/completions`. Replace `my-model` with a model it serves. Set INU_PORT if it listens on a different port.

For a trusted Kuda Glimmer server on your tailnet, specify its address on the command line. Replace the sample IP with the server’s tailnet IPv4 address. Inu sends the prompt and tool history to that server. Cell commands stay offline. The same option works with swarm, plan, chat and resume.

    inu assign birch -p 'Read the tests and summarize coverage.' |
      inu run --local muse-glimmer-1.5-30b-nvfp4 --peer 100.64.0.1:8421 --progress

Only addresses in 100.64.0.0/10 are accepted. Use a trusted route and restrict access to the server. The IP range alone does not authenticate a peer. Inu rejects incomplete or multiple choices before executing an action.

```sh
inu --local my-model -p 'Find the CLI entry point and explain how it validates tasks.'
inu assign maple -p 'Add a regression test for an empty task and run it.' |
  inu run --local my-model --json
```

The supervisor sends the prompt and previous tool results to the selected endpoint. Choose a server you trust with the project data. Inu requests one JSON action at a time and executes each tool through Cells. A tool failure is visible to the model. A failed launch or invalid response leaves a session you can inspect and resume. Add `--verify './check'` to require a successful check before accepting a final answer. Inu runs this command inside the same cell, records its result and sends failures back to the model.

## Choose how much reasoning to use

For a Glimmer server, try automatic reasoning first on a multi-step task.

    inu run --local muse-glimmer-1.5-30b-nvfp4 --reasoning auto --progress

Without `--reasoning`, Inu leaves the choice to the server. The native Glimmer server answers directly by default. `auto` asks for medium reasoning during planning and review, and after the latest command fails. It goes back to the server default after a successful command. Use `low`, `medium`, `high` or `xhigh` to request a fixed effort on every turn. Extra reasoning takes time and consumes context. These options also work with `swarm` and require `--local`. Other models must support the requested effort.

With `--progress`, Inu shows prompt, cached, completion and reasoning token counts when the server supplies usage. After each turn, a native Glimmer server with phase timings also reports milliseconds spent processing the prompt, reasoning and generating the answer. Inu writes these measurements to stderr so pipelines can read the result from stdout. A Glimmer worker uses its Cells workspace ID as a prompt cache key. Inu marks its fixed system instructions as public with `share_system_prompt`. Glimmer can copy matching blocks of these instructions across workers. Assignments, file contents and tool results stay in the user message under the worker’s own cache key. The parallel Kuda server shares each decode step across up to four workers. With `--progress`, the peak batch size and the number of shared steps show whether requests overlapped.

### Run a short Kuda script

Ask Glimmer to “Find the lines containing ERROR in events.log.” Inu prompts
Glimmer to use Kuda for searches, calculations and one-off scripts. You can
still request a specific tool or language. Plan and review keep their
inspection limits and reject scripts.

A controller using `--stdio` can send the same action on one line.

```json
{"kuda":"let data = fs.mmap_ro(\"events.log\")?\ndefer fs.munmap(data)\nprintln(\"{} bytes\", data.len)"}
```

Inu wraps the body in a fallible `main` with file access, stdout and stderr.
It imports `std.text` when the body uses `text.`. Start with `pkg ` to provide
a complete source file instead. Put a trusted standalone `kuda` on PATH
or set `INU_KUDA` to its absolute path. Inu stages the compiler and source
read-only and runs both compilation and execution in the task's offline
Cell. The session records the source, exit code and output. Use
`inu session export SESSION` to see them.

To test the default, build the Kuda test runner from the repository root.
The `script` check asks for matching lines without naming a tool. It checks
the script, exit code, final answer, trace and workspace diff.

```sh
kuda build -o dist/inu-live tests/glimmer
INU_PORT=8421 dist/inu-live script
```

Use `--peer IP:PORT` instead of `INU_PORT` for a trusted tailnet server.
The live checks use synthetic files and a private Cells state directory.
They remove their workspaces after each run.

### Inspect a Glimmer turn

Add `--trace` when using the native Glimmer server. For example, run a review and use its workspace ID to inspect the result.

```sh
inu review --local muse-glimmer-1.5-30b-nvfp4 --reasoning medium --trace --progress -p 'Explain the failing test.'
inu session trace ID
inu session export ID
```

The trace prints one JSON line per traced model response. Each line identifies the action, requested effort, token counts, timings and shared decode steps. Expand the `trace` array to see prompt processing, reasoning and answer generation. Each point counts tokens in its phase and milliseconds since the server began processing the prompt. Glimmer records a point every 32 generated tokens and at phase changes. Direct turns may have no reasoning phase.

The session export contains the visible answers, tool results and coordinator exchanges. Inu stores the counters separately in `inu.trace.jsonl` and excludes them from model prompts. Trace records contain no private reasoning text. The server returns them after a turn completes. If tracing is unavailable, Inu warns on stderr and continues the task.

For a swarm, add `--trace` to `inu swarm` and use the workspace ID from each worker’s result. Repeat the flag on resume to append new turns.

For Glimmer, Inu sends a 12 KiB window of recent steps plus the assignment and retains the latest user follow-up when it falls outside that window. Long tool output keeps the beginning and end, with `output_omitted_bytes` recording the size of the gap. Use a focused command to inspect any missing lines. When the most recent tool records are identical, Glimmer sees one copy and the count in `consecutive_identical_results`. The `inu_feedback` field flags repetitions and failed Kuda actions. It never stops the worker or skips a tool call. The journal keeps the original captured tool results. The stdio protocol and other models keep their existing context window.

## Keep working in the same cell

```sh
inu chat --local my-model --progress
inu plan --local my-model -p 'Add a parser regression test.'
inu session list
inu session status SESSION
inu execute SESSION --local my-model --verify './check'
inu resume SESSION --local my-model -p 'Explain the final diff.'
inu session export SESSION > history.jsonl
```

Replace `SESSION` with the workspace ID from the relevant run. Use `/session` and `/quit` in plain chat. The commands `inu info` and `inu doctor` print defaults and dependency information.

Planning and review accept `--local` or `--stdio` and allow only the listed inspection programs in `cmd/inu/operator.kd`. Pipe a diff into `inu review --local my-model` to supply review context. Running `execute` on a completed plan enables editing in its cell. Subsequent turns keep the execution mode and the saved verification command.

On interruption, run `inu session status SESSION`, inspect `cells ws diff SESSION`, and read the exported log. If a tool may have changed files without recording a result, Inu requires `--ack-pending` on resume. Confirm the workspace state before acknowledging. Inu does not automatically replay the command.

The journal lives beside Cells workspace metadata. It records prompts, tool arguments, output and answers. Keep that directory private and outside your checkout. Removing the workspace also removes the journal. A session can hold one active controller. Use the same Cells state directory when resuming.

## Use a harness

| Mode | Contract |
| --- | --- |
| `--harness /absolute/path` | Run one offline executable in Cells. It reads the raw prompt on stdin. The agent name is in `INU_AGENT`. Set `INU_HARNESS` to make this the default. |
| `--model /absolute/path` | Run an offline decision adapter in Cells once per turn. It reads the history object and prints one action. |
| `run --stdio` | Connect your own controller over newline-delimited JSON. It supplies the assignment and each action. Inu runs the tools. |
| `--local MODEL` | Use the local chat server for decisions. The model name accepts letters, digits, period, slash, colon, underscore and hyphen. |

Inu stages one executable up to 256 MiB and the current input in a private directory. Use a standalone binary or script with a system interpreter. Adjacent files and host provider credentials are not supplied to adapters. Cells combines the program's stdout and stderr, so an adapter should write only its reply.

### Drive one conversation over pipes

```sh
{
  inu assign cedar -p 'Check which files are here.'
  printf '%s\n' '{"argv":["/bin/ls","-a"]}'
  printf '%s\n' '{"final":"Directory listing captured."}'
} | inu run --stdio
```

A live controller follows the same sequence.

1. Write one assignment and a newline. Flush the pipe.
2. Read a JSON line with `name`, `workspace`, `prompt` and `steps`. Tool steps record `argv` or `kuda`, `exit_code` and `output`. A follow-up can include prior `final`, `user` and `interrupted` records. Respect the optional `mode` field.
3. Write exactly one action and a newline. Use `{"argv":["/bin/cat","README.md"]}` for a tool or `{"final":"answer"}` to finish. Flush the pipe.
4. Repeat from step 2 until the line contains `workspace` and `exit_code`. Check the process exit status as well.

For `inu resume SESSION --stdio`, skip step 1. The restored context arrives first. A verification failure also produces a new context line.

The executable path must be absolute. Arguments go directly to Cells. A model can request a shell inside its cell. The current directory and files persist across turns. Shell variables and process state do not.

## Schedule a swarm

Use an Eusocia build that schedules independent local steps concurrently and honors explicit step timeouts. Check the active version with `inu doctor`. The installed 0.10.2 supports concurrent steps. For native 0.11, use the build with concurrent literal `exec` support and leave `--worker-timeout-ms` at its default of zero. Earlier 0.11 builds could serialize workers or end a step after one minute.

Run the following from the project you want the workers to inspect.

```sh
{
  inu assign birch -p 'Map the public API.'
  inu assign cedar --after birch -p 'Find the integration tests.'
  inu assign oak --after birch -p 'Check the API examples against the implementation.'
} | inu swarm --local my-model
```

To inspect a recipe before running it, use the bundled example in the Inu checkout.

```sh
inu swarm --harness /bin/cat --emit < examples/jobs.jsonl > jobs.eus
eusocia check jobs.eus
eusocia run --no-cache --format json jobs.eus
```

Eusocia runs up to four independent workers at once by default. Set `--concurrency` to a number from 1 to 32 to match the capacity of your model server. For a server that batches eight prompts, run `inu swarm --local my-model --concurrency 8 < jobs.jsonl`. The same limit appears in the recipe from `--emit`.

Each assignment has a unique `name`, a `prompt` and optionally one earlier name in `after`. Names start with a lowercase ASCII letter and contain up to 32 lowercase letters, digits or underscores. Inu validates the entire batch before dispatch. Eusocia returns its JSON run report. Each worker reports its own workspace. A dependency gates execution on success. It does not transfer edits or output between workspaces.

Emitted recipes use absolute paths and contain reversible Base64 task data. Treat them, process arguments and Eusocia history as project data. Keep credentials out of prompts. Re-emit the recipe if an executable moves.

## Talk to workers during a run

Add `--coordinator /absolute/path` to `swarm`, `run` or `resume` with `--local` or `--model`. The coordinator is a trusted host executable that you choose. It runs outside Cells with your permissions. Keep it outside the project and handle worker messages as untrusted data. Use a separate state directory per swarm if you want to share information between calls.

Inu starts the program once per event and writes one JSON object to its stdin. Independent workers can call it at the same time. Each event includes `name`, `workspace`, `event` and `message`. Glimmer can also supply `peak_batch` and `batched_steps` for the preceding model turn.

| Event | Message | Coordinator response |
|---|---|---|
| `start` | Original assignment | Continue or add instructions |
| `tool` | Executable path, with `exit_code` in a separate field | Continue or redirect the worker |
| `ask` | Worker question sent with `{"ask":"Which label?"}` | Reply to the worker |
| `final` | Proposed answer after any required verification | Continue to accept or reply to request another turn |

Return exactly one JSON object and exit successfully. Use `{"continue":true}` or `{"reply":"Use the blue label."}`. A reply becomes a user step in the session journal. A revision keeps the previous answer as a proposal. An invalid response or unanswered question stops that worker. Supply the coordinator again when resuming.

A worker waits for each coordinator call. Avoid waiting on a dependent or queued worker. The following opt-in test uses two independent workers, a temporary host coordinator and a synthetic project. The coordinator passes each worker’s number to its peer. It checks both final answers and verifies that the server decoded them together. Run it with the parallel native Glimmer server on loopback, or add `--peer IP:PORT` for a trusted tailnet server.

```sh
kuda build -o dist/inu-live tests/glimmer
INU_PORT=8421 dist/inu-live swarm
INU_PORT=8421 dist/inu-live swarm --reasoning medium
```

## Review and keep changes

Every tool and adapter uses `cells ws run --tier=<1|2> --min-tier=<1|2> --network=none` (default `--tier=1`; never silently downgrading). Inu has no host fallback. The supervisor, external controller and Eusocia scheduler run outside Cells. Use trusted installations on your path and keep Cells state outside the project. Workers see project files, including any secrets stored there. Tier 1 shares the host kernel; `--tier=2 --warm` runs inside isolated KVM microVMs via `cells-vm-zygote`.

## Proof-Carrying Patch Verification, Multi-Model Forking & Tiered Escalation (v0.8)

- **Proof-Carrying Patch Verification (`inu verify-patch`)**:
  - `inu verify-patch [-C DIR] [--base REF] [--staged] [--pkg PATH] [--max-cap-delta none|allow-ro|any] [--require-verify] [--require-zero-alloc] [--diff-scope GLOB] [--egress-tape PATH] [--json]`
  - Compares `kuda explain --caps --json` on clean base vs candidate trees (zero repository mutation), enforces capability-delta limits (`none` / `allow-ro` / `any`), counts `kuda verify --json` `PROVED` blocks, validates `kuda build --facts` zero-allocation, checks `--diff-scope` globs, and emits a content-addressed `inu.proof/v1` JSON receipt.
  - Pass `--cap-policy FILE` (`cells.policy/v1`) or `--derive-sandbox` (deriving from `cells policy derive` / `kuda explain --caps --json`), plus `--max-cap-delta` and `--diff-scope` to `inu -p` / `inu run` to enforce least-privilege sandboxing and post-run capability/scope gates.
  - Pass `--proof-gate` (or `--proof-file FILE` / `--egress-tape PATH`) to `inu commit` (attaches `Inu-Proof-Digest`, `Inu-Verify-Blocks`, `Inu-Cap-Delta`, `Inu-Egress-Tape` trailers; fails closed on violations) and `inu pr` (merges a verified **Proof & Capability Summary** table cleanly into `## Evidence`, 100% grounded under `--strict`).
- **Mid-Run Multi-Model Forking & Unified `eusocia.tape/v1` Export**:
  - `inu replay TARGET --from-step N --fork SPEC1,SPEC2,... [--dir PATH] [--tier=1|2] [--warm] [--kuda] [--verify CMD] [--json]` replays steps `0..N-1` offline once, branches CoW workspaces via `cells ws branch`, runs all specified backends/models in parallel (`cursor:...`, `openrouter:...`, `bedrock:...`, `codex`, `claude`, `local:...`, `harness:/abs/path`), compares diffs/verifications/tokens/timings, and tears down workspaces cleanly.
  - `inu tape export SESSION --format eusocia [--egress-tape PATH] [-o FILE]` exports a canonical `eusocia.tape/v1` tape with `agent_tape_sha256`, `payload_sha256`, and optional HMAC-SHA256 (`EUSOCIA_PROVENANCE_KEY`) consumable directly by `eusocia replay` and `eusocia diff-runs`.
- **Cost-Aware Tiered Escalation & Precedent Memory**:
  - `--escalate <backend[:model]>` on `inu -p` / `inu run` runs the primary backend first and escalates automatically to the secondary backend in a clean Cells workspace if verification, capability-delta, or diff-scope checks fail (injecting a secret-scrubbed failure diagnostic and reporting combined token/timing telemetry).
  - `--context-file FILE` on `inu -p` / `inu run` injects bounded, HTML-comment-sanitized engineering precedent (e.g. from `eusocia memory recall`), failing closed before workspace creation if any secret pattern is detected.
  - `inu doctor` additionally reports `kuda explain --caps`, `kuda verify`, and `cells policy` readiness.

## Grounded Commits, Pull Requests & Multi-Provider Backends (v0.7.1)

`inu commit`, `inu pr`, and the native Inu agent loop (`inu -p`, `run`, `chat`, `plan`, `review`, `execute`, `resume`, `swarm`, `replay --from-step`) share a unified 100% pure-Kuda backend layer — with all workspace tool execution staying isolated inside Cells and zero secrets leaked to stderr, traces, tapes, or git messages:

- **`--cursor [MODEL]`** (default on `commit`/`pr`: `INU_CURSOR_MODEL` / `INU_MODEL` / `muse-ember-1.1-high`): invokes Cursor CLI strictly read-only (`--print --mode ask --output-format json --workspace <fresh-empty-0700-dir> --trust`) with prompt on stdin.
- **`--openrouter [MODEL]`** (default `INU_OPENROUTER_MODEL` / `OPENROUTER_MODEL` / `anthropic/claude-sonnet-5.6`): native pure-Kuda `std.https` POST to `https://openrouter.ai/api/v1/chat/completions` (`OPENROUTER_API_KEY`, `HTTP-Referer`, `X-Title`, `--effort` mapped to `reasoning.effort`). Override via `INU_OPENROUTER_BASE_URL` / `OPENROUTER_BASE_URL` (`https://` or loopback `http://127.0.0.1`/`localhost` only), or pass `--egress-model-sock` / `--egress-sock` (with optional `--egress-url` and `--egress-gateway NAME`) for zero-secret `k8d egress.sock` routing.
- **`--bedrock [MODEL]`** (default `INU_BEDROCK_MODEL` / `BEDROCK_MODEL` / `us.anthropic.claude-sonnet-5-6`): native pure-Kuda AWS Bedrock Converse API (`POST /model/<encoded-model-id>/converse`) with both Bedrock API Key (`AWS_BEARER_TOKEN_BEDROCK`) and native pure-Kuda **AWS SigV4** (`AWS_ACCESS_KEY_ID` + `AWS_SECRET_ACCESS_KEY` + optional `AWS_SESSION_TOKEN`, falling back to `~/.aws/credentials` & `~/.aws/config` via `--aws-profile` / `AWS_PROFILE` and `--aws-region` / `--bedrock-region` / `AWS_REGION`), plus `INU_BEDROCK_ENDPOINT` / `AWS_ENDPOINT_URL_BEDROCK_RUNTIME` override and zero-secret `k8d egress.sock` (`--egress-url` / `--egress-gateway NAME`) support.
- **`--codex [MODEL]`** (`INU_CODEX_BIN`, `INU_CODEX_MODEL` / `CODEX_MODEL`): invokes `codex exec --sandbox read-only --skip-git-repo-check --cd <empty-0700-ws> --color never --json --output-last-message <0600-file> -` with prompt on stdin, never touching the repo checkout.
- **`--claude [MODEL]` / `--claude-code [MODEL]`** (`INU_CLAUDE_BIN`, `INU_CLAUDE_MODEL` / `CLAUDE_MODEL`): invokes `claude -p --output-format json --tools "" --permission-mode plan --no-session-persistence --strict-mcp-config --setting-sources ""` in a fresh empty `0700` workspace (`--effort xhigh|max` maps to `max`) with prompt on stdin.
- **`--local MODEL`** (loopback / `--peer` / `k8d egress.sock`), **`--harness PATH`**, and **`--backend <cursor|openrouter|bedrock|codex|claude|claude-code|local|harness>`** (plus `INU_BACKEND` env on `commit`/`pr`). Conflicting backend flags fail closed with exit code `2`. Check local tool & provider readiness anytime with `inu doctor` (presence only; never prints secret values).

Both `inu commit` and `inu pr` default to `--no-push` and never interpolate shell commands.

- **`inu commit`**:
  - `-C DIR`, `--paths PATH` (repeatable; preserves partial staging and leaves unrelated staged files untouched via an exclusive sibling `GIT_INDEX_FILE` snapshot), `--exclusive` (fail closed if any staged file falls outside `--paths`), positional files after `--` (`--literal-pathspecs`).
  - Unbounded streaming SHA-256 diff hashing & conflict detection (handles staged diffs well over 512 KiB cleanly with prioritized per-file prompt diff budgeting) and upfront detached-`HEAD` refusal for `--push`.
  - `--dry-run`, `--yes`, `--push`/`--no-push` (default `--no-push`), `--allow-mixed`, `--breaking=auto|keep|never` (default `auto` drops `BREAKING CHANGE:` when only tests/fixtures/docs changed), `--context-trailer`/`--no-context-trailer` (default `true`: `Inu-Change-Digest` + `Inu-Change-Stats`), `--from-session WS`, `--strict`, `--json`.
  - `--split` previews deterministic directory groups as JSON (sub-bucketing `<dir>:tests` with `depends_on` after `<dir>` and root `.:docs`), with `-o/--output FILE` or `--split --split-plan FILE` to write a new plan file directly; `--split-plan FILE` validates exact digest, exact staged-set coverage, and dependency DAG (`depends_on`); `--split-apply [FILE] --yes` commits each group atomically in topological order and pushes once at the end when `--push` is set.
  - `--squash REF` requires a clean working tree and refuses protected branches (`main`/`master`) without `--force`; `--dry-run` restores `HEAD` intact; `--push` requires `--force-with-lease`.
- **`inu pr`**:
  - `-C DIR`, `--base BRANCH` (auto-detects `origin/HEAD` -> `main` -> `master` -> `develop`), `--head BRANCH` (`merge-base..head`, works cleanly even when another branch is checked out or the working tree is dirty), `--diff-budget BYTES` (default `300000`, prioritized source -> tests -> docs -> generated).
  - `--context-file PATH` (repeatable, oldest first): strips HTML comments once (rejecting unclosed or re-joined `<!--`), frames notes as untrusted data, copies sections headed `Testing`/`Test plan`/`Tests`, `Counters`, `Evidence`, `Not verified`, and `Known gaps` verbatim into the PR body, and preserves required repository PR template checkboxes alongside verbatim `## Testing` notes.
  - `--from-session WS` pulls verified `--verify` command results and workspace diff from the Cells session journal.
  - `--template`/`--no-template`/`--template=false` (default `true`) discovers repository PR templates, seeds template text into `--strict` grounding sources, and validates required headings and checkboxes; `--breaking=auto|keep|never` strips `Breaking Changes` on test/fixture/doc-only PRs.
  - `--strict` fails closed on ungrounded numbers, file paths, commands, decisions, or secrets before writing `--output` or calling `gh`.
  - `--dry-run`, `--output FILE` (`Title: ...\n\n<body>`), `--body-file FILE` (posts directly with zero model calls), `--title`, `--draft`, `--push`/`--no-push` (default `--no-push`), `--no-update`, `--yes`, `--json`. Passes PR bodies to `gh pr create`/`gh pr edit` via a private `0600` `O_EXCL` temp `--body-file`.

```sh
inu commit --cursor muse-ember-1.1-high --dry-run --strict
inu commit --paths cmd/inu/commit.kd --exclusive --yes --strict
inu commit --split -o plan.json && inu commit --split-apply plan.json --yes
inu pr --cursor muse-ember-1.1-high --base main --context-file notes.md --dry-run --output pr.md --strict
inu pr --body-file pr.md --draft --yes
```

## Tier-2 Warm KVM, Zero-Secret Egress & Time-Travel Replay (v0.6)

- **Tier-2 Warm KVM**: Pass `--tier=2 --warm [--vm-pool-sock PATH] [--kuda]` to `run`, `plan`, `review`, `chat`, `execute`, `resume`, `swarm` (forwarded into `--emit` recipes), or `replay`. `--network=none` remains strictly enforced on every cell invocation. When `--kuda` is passed, `/toolchain/kuda` is mounted read-only and documented in the agent system prompt.
- **Airgapped Capability & Zero-Secret L7 Egress**:
  - Pass `--factotum-sock PATH` and `--egress-sock PATH` (validated `S_IFSOCK` fail-closed) to forward capability bridges into `cells ws run`.
  - Pass `--local MODEL --egress-model-sock PATH --egress-url URL [--egress-gateway NAME]` (or `--openrouter`/`--bedrock` with `--egress-model-sock`/`--egress-sock` and optional `--egress-url`/`--egress-gateway NAME`) so Inu sends LLM requests over `k8d`'s `egress.sock` AF_UNIX protocol (`{"method":"POST","url":"...","gateway":"...","headers":{...},"cost_micros":0,"body":"..."}\n` -> `<status>\n<body>` + EOF). Host Vault/Factotum injects API keys out-of-band and enforces micro-USD budgets (`402 EUS5101`) so zero credentials enter Inu or the cell.
- **Deterministic Tape Export & Time-Travel Replay**:
  - `inu tape export SESSION [-o FILE]` exports an `inu.tape/v1` deterministic JSON tape containing the assignment, base `TreeDigest`, `base_files`, model decisions, recorded steps (`argv`/`kuda`, exit codes, outputs, SHA-256 digests), final answer, `workspace_diff`, and `workspace_digest`.
  - `inu replay SESSION-OR-TAPE [--tier=1|2] [--warm] [--json]` re-executes recorded steps offline in a fresh isolated CoW cell with zero LLM calls and reports exact match (exit `0`) or first divergence (exit `1`).
  - `inu replay SESSION-OR-TAPE --from-step N [--override-prompt TEXT] [--local M | --model P | --harness P | --stdio]` replays steps `0..N-1` offline to reconstruct exact workspace state at step `N`, then forks live execution from step `N` onward.

1. Run `cells ws diff WORKSPACE` to review changed paths. Substitute the workspace from the result.
2. Inspect specific files with `cells ws run --tier=1 --min-tier=1 --network=none WORKSPACE -- /bin/cat FILE`.
3. If you want to merge the edits, check the base for concurrent changes and run `cells ws apply WORKSPACE`. Inu never applies changes automatically.
4. Run `cells ws rm WORKSPACE` when you no longer need its edits. Workspaces persist even after a failed run.

## Limits and verification

Inu targets Linux. No session deadline, spend cap or tool count is imposed by default.

| Control | Behavior |
| --- | --- |
| `--max-tool-calls N` | Pause before action N+1. Verification counts as an action. Zero disables the limit. A resumed invocation has its own allowance. |
| `--timeout-ms N` | Request 1 to 3,600,000 ms per tool or adapter. The default is one hour, the Cells 0.8.0 shim ceiling. Cells may add shutdown time. |
| `--worker-timeout-ms N` | Set a whole worker deadline in the emitted recipe. The default is explicit zero, which turns off the local worker deadline in the patched Eusocia build. |
| `--progress` | Report session ID, model turns, tools and exit codes on stderr for individual runs. |
| Model waits | Stdio waits for the controller. The HTTP client uses Kuda’s largest signed network wait per operation, about 24.9 days. The live harness has no model read deadline. Provider limits still apply. |
| History | The model gets the original assignment and recent whole turns. After about 128 KiB of recent steps, `earlier_steps_omitted` marks a shortened context. Export the journal for older records. |

Prompts accept up to 8 KiB of UTF-8. Batches accept 256 KiB and 32 assignments. A command holds 24 arguments including the executable and 1,800 argument bytes. Cells returns up to 64 KiB per command. Inu flags possibly truncated tool output and omits binary content. Keep adapter replies below 64 KiB. Inspect oversized results in smaller pieces.

## Test Inu

These checks were built with Kuda 0.30.0 on Linux. Build `dist/inu` as shown above. The `quiet` check uses a temporary loopback server that sends no response bytes for 126 seconds. You can run it without model weights.

```sh
kuda check cmd/inu
kuda lint cmd/inu
kuda test --require-tests cmd/inu
kuda check tests/v06_live
kuda lint tests/v06_live
kuda check tests/commit_pr_live
kuda lint tests/commit_pr_live
kuda check tests/cursor_driver
kuda lint tests/cursor_driver
kuda test --require-tests tests/cursor_driver
kuda check tests/glimmer
kuda lint tests/glimmer
kuda build -o dist/inu-live tests/glimmer
dist/inu-live quiet
```

To drive `inu` live with Cursor CLI (default model `muse-ember-1.1-high`, running Cursor CLI read-only via `--print --mode ask --output-format json` in an isolated empty workspace while all tool execution stays inside Inu's offline Cells sandbox):

```sh
kuda build -o dist/inu-cursor tests/cursor_driver
./dist/inu-cursor test --model muse-ember-1.1-high --verbose
./dist/inu-cursor drive --model muse-ember-1.1-high --tier=2 --warm --kuda -p 'Inspect the repository and run tests.'
```

With Glimmer running on loopback, try two more tasks.

```sh
INU_PORT=8421 dist/inu-live table --reasoning medium
INU_PORT=8421 dist/inu-live edit --reasoning medium
```

The table check derives a rate from token counts and elapsed milliseconds. It includes an exact threshold and a final row with no newline. Both the script and the reply must give the right count, and the script must exit successfully. Try it without `--reasoning` to compare the server default.

The edit check asks Glimmer to fix a Kuda function that counts runs of equal bytes. The test supplies a copy of your standalone compiler, verifies four examples, checks that the original file, compiler and tests stayed intact, then rebuilds and runs a separate input in the same offline Cell. The swarm test needs Eusocia. Its two-party coordinator waits at most 90 seconds for the second worker to ask a question.

The older `python3 tests/integration.py` suite uses real Cells and Eusocia processes with scripted decisions. It covers session recovery after a forced stop, lock contention, context rollover, verification, chat, dependency failures and isolation of edits.

For a separate Python exercise over the stdio protocol, use `python3 tests/live.py --model MODEL` with a compatible chat server. The test defaults to loopback and accepts an explicit tailnet IPv4 address and port. It sends a synthetic two-file exercise and the resulting tool observations to the selected server. The test controller sets its own finite limits, then checks the changed function on a held-out input. It requires Python 3 in Cells.

Inu implements the CLI coding, swarm, replay, commit and PR workflows. Buckley's rich TUI, browser control, editor protocols, provider routing, full tool catalog and plugin system are still separate.
