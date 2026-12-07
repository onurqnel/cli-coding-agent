# Request flow

```mermaid
flowchart TD
    start(["You run<br/>./agent.sh -p prompt"]) --> build["Build the conversation<br/>skill catalog + expanded /skills"]
    build --> ask["Send the whole history<br/>and tool list to the LLM"]
    ask --> decide{"Tool calls<br/>in the reply?"}
    decide -- No --> done(["Print the answer to stdout"])
    decide -- Yes --> fork{"For each call:<br/>forked skill?"}
    fork -- No --> run["Run the tool<br/>an error becomes its result"]
    fork -- Yes --> sub["Subagent runs this same loop<br/>in a fresh conversation"]
    run --> append["Append one result per call<br/>plus new LSP diagnostics"]
    sub -->|final answer only| append
    append -->|next turn| ask

    classDef focal stroke:#bf4520,stroke-width:2px
    class decide focal
```

*One prompt becomes a loop: the model keeps calling tools until it replies with plain text, and a forked skill runs the same loop in a fresh conversation.*
