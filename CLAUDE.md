# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

This is a **nano Claude Code-like agent** learning project - a 0->1 implementation demonstrating 12 progressive sessions that build an AI coding agent from a simple loop to isolated autonomous execution.

## Common Commands

### Python Agent Development

```bash
# Install dependencies
pip install -r requirements.txt

# Run individual sessions (progressive learning path)
python agents/s01_agent_loop.py       # Start here: basic loop
python agents/s02_tool_use.py         # Tool dispatch
python agents/s03_todo_write.py       # Planning/todos
python agents/s04_subagent.py         # Subagents
python agents/s05_skill_loading.py    # Skills
python agents/s06_context_compact.py  # Context compression
python agents/s07_task_system.py      # Task persistence
python agents/s08_background_tasks.py # Background tasks
python agents/s09_agent_teams.py      # Agent teams
python agents/s10_team_protocols.py   # Team protocols
python agents/s11_autonomous_agents.py # Autonomous agents
python agents/s12_worktree_task_isolation.py  # Worktree isolation

# Full capstone (all mechanisms combined)
python agents/s_full.py

# Run tests
python tests/test_unit.py
python tests/test_v0.py  # and other version tests: v1, v2, v3, v4, v5, v6, v7, v8a, v8b, v8c, v9
```

### Web Platform (Next.js)

```bash
cd web
npm install
npm run dev      # Development server at http://localhost:3000
npm run build    # Production build
npm run start    # Start production server
npm run extract # Extract content for docs
```

### Environment Setup

Copy `.env.example` to `.env` and configure:
- `LLM_PROVIDER` - Required provider (`anthropic`, `openai`, `gemini`, `glm`, `minimax`, `deepseek`)
- `LLM_API_KEY` - Required API key
- `LLM_MODEL` - Required model name
- `LLM_BASE_URL` - Optional custom endpoint
- `LLM_TEMPERATURE` - Optional, defaults to `0.1`
- `LLM_MAX_TOKENS` - Optional, defaults to `4096`

## Architecture

```
learn-claude-code/
├── agents/              # Python reference implementations (s01-s12 + s_full)
├── docs/{en,zh,ja}/    # Mental-model-first documentation (3 languages)
├── web/                # Interactive learning platform (Next.js 16)
├── skills/             # Skill files loaded via s05
└── .github/workflows/ # CI (typecheck + build) and test pipelines
```

## Core Pattern

The fundamental agent loop (from s01):

```python
def agent_loop(messages):
    while True:
        response = client.messages.create(
            model=MODEL, system=SYSTEM,
            messages=messages, tools=TOOLS,
        )
        messages.append({"role": "assistant", "content": response.content})

        if response.stop_reason != "tool_use":
            return

        results = []
        for block in response.content:
            if block.type == "tool_use":
                output = TOOL_HANDLERS[block.name](**block.input)
                results.append({
                    "type": "tool_result",
                    "tool_use_id": block.id,
                    "content": output,
                })
        messages.append({"role": "user", "content": results})
```

Each session layers one mechanism on top without changing the loop itself:
- **s01**: Basic loop with stop_reason
- **s02**: Tool dispatch map
- **s03**: TodoWrite for planning
- **s04**: Subagents with fresh message lists
- **s05**: Skill injection via tool_result
- **s06**: 3-layer context compression
- **s07**: File-based task persistence
- **s08**: Background daemon threads
- **s09**: Persistent teammate agents with JSONL mailboxes
- **s10**: Team protocols (shutdown, plan approval FSM)
- **s11**: Autonomous task claiming
- **s12**: Git worktree isolation per agent

## Key Implementation Notes

- Tools register via dispatch map (name -> handler function)
- Subagents maintain independent message lists to avoid context pollution
- Skills are loaded via tool_result, not system prompt
- Context compression uses three strategies: summary, deletion, collapse
- Team communication uses JSONL file-based mailboxes
- Worktree isolation binds task IDs to git worktree directories
