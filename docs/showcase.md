# Showcase

A visual tour of AgentStack. Screenshots are dropped in by maintainers as the
TUI, CLI, and HTTP surfaces stabilize. Each section below lists what the image
should show and how to reproduce it so the gallery stays accurate across
releases.

> Real PNGs are not yet committed. The HTML comments below are placeholders;
> uncomment the image line once a real screenshot lands in `docs/img/`.

---

## TUI in cream theme

The default theme. Warm cream background (`#faf9f6`), charcoal text
(`#1a1a1a`), burnt-orange accent (`#c2410c`). The screenshot should show the
splash banner, a populated slot status row (all four slots loaded), a short
chat exchange where the router dispatched a coding question to the `coder`
slot, and the input bar with the mode button visible.

How to reproduce: `agentstack` on a fresh checkout with the default config;
ask `"write a python function that returns the nth fibonacci number,
memoized"` and screenshot once the response finishes streaming.

<!-- ![AgentStack TUI in cream theme, showing a routed coder response](img/tui-cream.png) -->

---

## TUI in dark theme

Same content as the cream shot, captured immediately after pressing `ctrl+t`
once. The point of this image is to prove the theme system swaps the entire
palette in one keystroke — including chat history coloring, not just the
chrome.

How to reproduce: from the cream shot, press `ctrl+t`, wait for repaint,
screenshot.

<!-- ![AgentStack TUI in dark theme, same session as the cream screenshot](img/tui-dark.png) -->

---

## TUI in nord theme

Nord palette — cool blues and grays, the same accent role played by a muted
frost color. Captured after a second `ctrl+t`.

How to reproduce: from the dark shot, press `ctrl+t`, wait for repaint,
screenshot. The chat history must remain intact across the swap.

<!-- ![AgentStack TUI in nord theme, same session as the cream and dark screenshots](img/tui-nord.png) -->

---

## Headless CLI

`agentstack-cli ask` running a one-shot prompt in `ask` mode. The screenshot
should show the command, the routed slot label, and the streamed response
ending in a token-rate footer. No TUI chrome — this is pure terminal output.

How to reproduce:

```bash
agentstack-cli ask "explain confidence-scored routing in two paragraphs" --mode ask
```

<!-- ![agentstack-cli ask, one-shot prompt with streamed response](img/cli-ask.png) -->

A second shot covers `agentstack-cli chain`, running a `code_review` chain
against a real file:

```bash
agentstack-cli chain code_review --file src/router.py
```

<!-- ![agentstack-cli chain code_review on src/router.py](img/cli-chain.png) -->

---

## HTTP API in curl

The optional FastAPI server is reachable at `http://localhost:8000` once
`agentstack-cli serve` is running (or `docker compose up -d`). The screenshot
shows two `curl` calls in a single terminal: a health check and an
OpenAI-compatible chat completion.

How to reproduce:

```bash
curl -s http://localhost:8000/v1/health | jq
curl -s http://localhost:8000/v1/chat/completions \
  -H 'content-type: application/json' \
  -d '{"model":"auto","messages":[{"role":"user","content":"hello"}]}' \
  | jq '.choices[0].message.content'
```

<!-- ![Two curl calls against the AgentStack HTTP server: health and chat completion](img/http-curl.png) -->

---

## RAG search results

The retrieval slot in action. The screenshot should show an `/ingest` call
against a small folder of markdown notes, the chunk count, and then a follow-up
question that the router dispatches to the brain with retrieval context — with
the top-k chunk citations rendered inline before the answer.

How to reproduce:

```
> /ingest ~/notes/attention-papers
[ingest]   extracted 11 pages, 23,418 characters
[ingest]   chunked into 21 pieces (1500 chars / 200 overlap)
[ingest]   embedded with bge-m3
[ingest]   stored 21 chunks in collection `default`

> what does scaled dot-product attention compute?
[router]    confidence=0.71 -> brain (retrieval-augmented)
[retrieval] top 3 chunks: attention-is-all-you-need.pdf:p2,p3,p4
[brain]     ...
```

<!-- ![RAG retrieval citations and a brain-slot answer grounded in the ingested notes](img/rag-results.png) -->

---

## File tools in action

The coder slot writing and editing files inside the workspace sandbox. The
screenshot should show a `build` mode prompt that produces a plan, executes
two `write_file` tool calls, and runs a `pytest` invocation — all inside
`$AGENTSTACK_WORKSPACE`. The TUI's route bar should show the active tool
calls as they fire.

How to reproduce:

```
> /mode build
mode: build

> save a fibonacci function to fib.py and add a quick unit test

[plan]
 - write fib.py with fib() implementation
 - write test_fib.py with a few asserts
 - run the test

[build]    write_file fib.py          ok
[build]    write_file test_fib.py     ok
[build]    run pytest test_fib.py     2 passed in 0.04s
```

<!-- ![Coder slot in build mode writing files and running pytest in the sandbox](img/file-tools.png) -->

---

When you add real screenshots, drop them under `docs/img/`, keep filenames
descriptive, and prefer PNG at the natural terminal size (no upscaling).
