# Architecture

```mermaid
flowchart TB
    you(["You in a terminal<br/>./agent.sh -p prompt"])
    llm["LLM API<br/>OpenRouter by default"]

    subgraph main ["app/main.py"]
        loop["Agent loop<br/>build_conversation, run_agent"]
        tools["Tool runner<br/>Read, Write, Bash, Skill, LSP"]
    end

    skills[("Skills<br/>app/skills.py reads<br/>.claude/skills/*/SKILL.md")]
    project[("Your project<br/>files and shell")]
    lspc["LSP client<br/>app/lsp_client.py"]
    server["Language server<br/>behind an HTTP bridge"]

    you <-->|prompt / answer| loop
    llm <-->|history + tool list| loop
    loop <-->|tool calls / results| tools
    loop -->|catalog, /slash prompts| skills
    tools -->|Skill tool| skills
    tools -->|Read, Write, Bash| project
    tools -->|lookups, edit sync| lspc
    lspc -.->|new diagnostics| loop
    lspc <-->|JSON over HTTP| server

    classDef focal stroke:#bf4520,stroke-width:2px
    class loop focal
```

*The agent loop is the hub: it talks to the LLM, hands tool calls to the tool runner, and reaches a language server only when `LSP_URL` is set.*
