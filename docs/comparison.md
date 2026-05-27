# Comparison

A longer, honest look at how AgentStack relates to other local-AI and
orchestration tools. The summary table from the README is reproduced below;
each tool then gets a paragraph on what it does well, what it doesn't aim to
do, and when AgentStack is — or isn't — the better fit.

The goal here is not to win. It's to save you the time of installing five
things to find out which one matches the shape of your problem.

| Capability                  | AgentStack | Ollama | LM Studio | LocalAI | AnythingLLM | LangChain | CrewAI | ChatGPT desktop | Claude Desktop |
| --------------------------- | :--------: | :----: | :-------: | :-----: | :---------: | :-------: | :----: | :-------------: | :------------: |
| Local-first                 |   yes      |  yes   |   yes     |   yes   |    yes      |   n/a     |  n/a   |       no        |      no        |
| Multi-model routing         |   yes      |  no    |   no      |   no    |    no       |   yes     |  yes   |       no        |      no        |
| File tools (sandboxed)      |   yes      |  no    |   no      |   no    |    partial  |   yes     |  yes   |       yes       |      yes (MCP) |
| RAG (built-in)              |   yes      |  no    |   no      |   yes   |    yes      |   yes     |  partial | yes           |      partial   |
| Agent modes                 |   yes      |  no    |   no      |   no    |    partial  |   yes     |  yes   |       partial   |      partial   |
| Plugin system               | partial (planned) | no | no      |   partial |  partial   |   yes     |  yes   |       yes (GPTs)|      yes (MCP) |
| License                     | Apache-2.0 |  MIT   | Proprietary | MIT   | MIT         | MIT       | MIT    | Proprietary     | Proprietary    |

"Partial" means the capability exists but is narrower than the comparable
feature elsewhere. "n/a" means the tool isn't itself local — it's a library
that you wire into something that is.

---

## Ollama

What it does well. Ollama is the simplest way to run a local LLM. One install,
`ollama pull <model>`, `ollama run <model>`, done. The model registry is
broad, the CLI is small, and the OpenAI-compatible HTTP endpoint at
`localhost:11434` is a de-facto standard that almost everything in the local-AI
ecosystem can target.

What it doesn't aim to do. Ollama runs one model at a time per request. It has
no router, no shared context across model swaps, no built-in RAG, no agent
modes, no sandbox for tool calls. That isn't a deficiency; it's deliberate
scope.

When AgentStack fits better. When you want several specialist models —
reasoning, code, vision, retrieval — cooperating on the same task with shared
context. AgentStack uses Ollama as a backend, so this isn't a versus: most
non-MLX AgentStack installs are talking to Ollama under the hood.

When Ollama fits better. When you want exactly one model, served reliably,
with the least possible ceremony. If you're going to wrap your own
orchestration anyway, run Ollama directly.

---

## LM Studio

What it does well. LM Studio is the polished GUI experience for local models.
Discovery is built in — browse Hugging Face inside the app, click download,
chat. Model parameter editing is exposed in a sensible UI, and it ships an
OpenAI-compatible server for everything else you'd want to point at it.

What it doesn't aim to do. It's a single-model chat interface plus a server.
There's no multi-model routing, no agent modes, no sandboxed file tools, and
no built-in retrieval pipeline beyond what you build yourself against the API.
The application is proprietary, which is a hard requirement for some
deployments.

When AgentStack fits better. When you want a TUI/CLI-driven workflow, want
routing across specialist slots, or need to ship in a context where
proprietary software is off-limits.

When LM Studio fits better. When you want a friendly desktop UI for model
discovery and one-off chats, especially on Windows where the GUI experience
is the smoothest path.

---

## LocalAI

What it does well. LocalAI is the broadest local OpenAI-compatible server.
It handles chat, embeddings, image generation, transcription, and TTS through
a single REST surface, and it has a usable web UI for chat and model
management. License is MIT, deployment is friendly to containers, and the
project is actively maintained.

What it doesn't aim to do. LocalAI is a serving layer, not an orchestrator.
It exposes models; it doesn't decide which one to call for a given prompt or
keep multi-model state coherent. Agent loops, file sandboxing, and RAG
pipelines are things you build on top.

When AgentStack fits better. When you want the orchestration, not just the
serving. AgentStack can sit on top of a LocalAI instance via the
OpenAI-compatible backend.

When LocalAI fits better. When you need a one-stop OpenAI-compatible server
for a heterogeneous workload (chat plus images plus audio) and you're going
to wire orchestration yourself or not at all.

---

## AnythingLLM

What it does well. AnythingLLM is RAG-first. Drop in documents, pick a model
provider, get a private chatbot grounded on your data with workspace
isolation, user management, and a usable web UI. It supports many model
providers (local and cloud) behind a unified interface.

What it doesn't aim to do. The mental model is "chatbot over your documents,"
not "orchestrate specialist models." Routing across multiple local models with
shared context, agent modes that take filesystem action, and a CLI/TUI-first
workflow are not where it puts its effort.

When AgentStack fits better. When the document chat is one of several jobs you
need the system to do — coding, vision, planning — and you want that to happen
in a terminal, not a browser.

When AnythingLLM fits better. When the job is exactly "private chat over my
documents, with users and workspaces" and you want a polished web app to give
to non-technical teammates.

---

## LangChain (as orchestrator)

What it does well. LangChain is the most mature general-purpose orchestration
library for LLM applications in Python. Its primitives — chains, agents,
tools, retrievers, memory — are well-known, and its integrations cover almost
every provider, vector store, and document loader you can name. If you're
building a custom application, it's a reasonable starting point.

What it doesn't aim to do. LangChain is a library, not an application. There
is no TUI, no CLI, no daemon, no built-in sandbox for tool calls — you write
the loop. Routing across specialist local models is something you build
against the abstractions; nothing is opinionated about which slot a prompt
goes to.

When AgentStack fits better. When you want an opinionated, runnable
application that ships with a router, slots, modes, tools, and a TUI out of
the box. AgentStack is what you'd build on top of LangChain if you were
building this exact application; the value is in not having to.

When LangChain fits better. When your application's shape doesn't match
AgentStack's — for example, a customer-support agent embedded in a SaaS
product, or a multi-tenant document chat with custom auth. Build with the
library.

---

## CrewAI

What it does well. CrewAI takes the "multiple cooperating agents" idea
seriously. Define roles, give each one a backstory and tools, and watch them
hand work between each other. The DSL is friendlier than LangChain's for
multi-agent specifically, and the project has good momentum.

What it doesn't aim to do. CrewAI is provider-neutral and cloud-first by
default. Local-first deployment is possible but not the focus, and the agents
are conceptually long-running collaborators rather than short-lived routed
calls. There's no TUI; the user-facing surface is whatever you wrap around it.

When AgentStack fits better. When you want local-first, short-lived,
single-prompt routing — "the right model for this one request" — rather than
a persistent crew of personas. Also, when you want the application surface
(TUI, CLI, server) included.

When CrewAI fits better. When the workflow really is multiple agents with
distinct personas collaborating over many turns — a fictional newsroom, a
multi-step research crew. AgentStack's slot metaphor is deliberately
narrower.

---

## ChatGPT desktop

What it does well. ChatGPT remains the highest-quality single chat assistant
available. Model quality is excellent, Code Interpreter / Tools / Tasks are
deeply integrated, the GPTs ecosystem is large, and the Mac/Windows clients
are polished. If raw output quality is the metric, this is the bar.

What it doesn't aim to do. It is not local. Every prompt leaves your machine,
data handling depends on OpenAI's policies, and you do not control the model
slot, version pinning, or routing. The desktop app is the front end on a
hosted service.

When AgentStack fits better. When data residency, offline operation, or
control over model selection is non-negotiable. When you want to swap a slot
to a smaller or finetuned model and not ask permission.

When ChatGPT fits better. When you want the best-quality general assistant and
the privacy / cost tradeoffs aren't a constraint for your work.

---

## Claude Desktop

What it does well. Claude Desktop is the polished native app for Anthropic's
Claude models, with strong writing and code quality and increasingly deep MCP
(Model Context Protocol) integrations for talking to local tools, file
systems, and external services. The MCP plugin model is genuinely good and
worth knowing.

What it doesn't aim to do. Like ChatGPT, it's a hosted-model front end — the
intelligence runs in Anthropic's datacenter. Local inference, slot swapping,
or routing across multiple model providers isn't its target.

When AgentStack fits better. When the work needs to run on hardware you
control, or when you want several specialist models (some of them small and
local) cooperating in one place. AgentStack's optional cloud fallback can
itself call Claude — they aren't mutually exclusive.

When Claude Desktop fits better. When you want top-tier model quality with a
polished desktop UX and don't need local inference. The MCP server ecosystem
is a real reason to choose it.

---

## In summary

AgentStack is opinionated about one thing: routing across multiple local
specialist models with shared context, packaged as a runnable application
(TUI, CLI, server) rather than a library. Almost every tool above is better
than AgentStack at *something* — Ollama at simplicity, LocalAI at serving
breadth, LM Studio at desktop polish, LangChain at general orchestration
flexibility, CrewAI at multi-agent personas, the hosted assistants at raw
model quality. AgentStack's bet is that nobody else is doing the exact
combination of "local-first, multi-specialist, shared-context,
batteries-included" and that combination is worth a project.

If the comparison above suggests another tool fits your problem better, use
that tool. We'd rather you ship.
