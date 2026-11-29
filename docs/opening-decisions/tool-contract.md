# Tool contract: result shape and reason codes

Milestone: M2
Status: open. The owner decides it from a decision brief at the start of M2, before the first code that depends on it.

## Question

What single shape does every tool follow, so that Telmi, the owner-only form page and the MCP server can all call the same functions?

[plan.md](../../plan.md) section 5 lists the tools: catalogue search, implant details, load capacity, fit check, order, custom build check, document search, suburb lookup, clinic booking, booking change and cancel. The rule is "the model proposes, the code decides". The fit check is written in M2 before Telmi exists, wrapped as a tool in M3 and exposed read-only through MCP in M10, so the contract crosses milestones.

Decide:

1. **The result.** One shape for a tool result: pass or fail, a reason code, and data.
2. **Reason codes.** How they are named, where the list lives, and how a code changes without breaking evals.
3. **Errors.** How a tool reports bad input against a failure of its own.
4. **Visit state.** How a tool reads the body record from the server and never from the model's arguments.
5. **Read and write.** Which tools only read and which write, and how that split is enforced for the MCP server.
6. **Three callers.** How one function serves Telmi's tool-use loop, the owner-only form page and the MCP server without three copies of the rules.
7. **What Telmi sees.** Which part of a result goes back to the model, and which part goes only to the trace.

Depends on [MCP transport and hosting facts](../research/mcp-facts.md) for the shape MCP expects.
