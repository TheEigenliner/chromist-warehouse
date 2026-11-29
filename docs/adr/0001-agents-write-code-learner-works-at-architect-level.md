---
status: superseded in part by 0002
---

# Coding agents write the code; I work at architect level

I have written very little code, but I can read and explain it, and I understand OOP, databases, networks and LLM concepts in theory. I want both portfolio projects to look like shipped systems, which is more than I could hand-write in a reasonable time. So coding agents write the application code, and I do the parts that show judgement: I make every design decision, write the specs and ADRs, review every diff, debug failures, write every eval label by hand, and explain each piece of agent-written code back before moving on. Each milestone ends with a quiz gate I have to pass, and some milestones include a hand drill (under 150 lines, no AI) because timed tests and no-AI interview rounds still exist.

## Why not just let the agents build it

- An Anthropic trial found that the AI-assisted group scored 50% on a follow-up quiz against 67% for the group without AI. The biggest gap was in debugging. People who asked the AI to explain its code scored well. So I use agents to write code, and I make explanation and debugging my job. (Source: [How AI assistance impacts the formation of coding skills](https://www.anthropic.com/research/AI-assistance-coding-skills), Anthropic, 29 January 2026.)
- Canva grades candidates on finding and fixing flaws in AI-written code, and calls code fluency an absolute requirement. (Source: [Yes, You Can Use AI in Our Interviews. In fact, we insist](https://www.canva.dev/blog/engineering/yes-you-can-use-ai-in-our-interviews/), Canva Engineering Blog, 11 June 2025.)
- The main worry hiring managers raise is "can this person debug without the agent?". My evidence has to answer that.

## Why not hand-write everything

It would take too long to reach a system worth showing, and the roles I am aiming at expect people to work with coding agents anyway. The skill I need to prove is directing and checking agents, plus enough unaided skill to survive the interview.

## Skills I must be able to do without an agent

Review a diff critically. Debug from logs and stack traces. Write SQL and KQL. Explain and apply security basics (authentication, authorisation, secrets, database access rules). Say what a test must prove and spot a weakened test. Use git and the terminal. Reason about system design and trade-offs. Write a 50-150 line program alone.

## Consequences

- Progress is slower than letting agents run, because every milestone waits on my review, explain-back and quiz gate.
- From day one I keep small commits (never one giant commit), a rejected-diff log, at least one documented bug I caught in agent-written code, and ADRs in my own plain words.
- Public pages say: "I directed coding agents to write the implementation. I wrote the specs, ADRs and every eval label, and I reviewed every diff." Never "built from scratch".
- Session setup: the main assistant orchestrates and teaches; Opus 5.5 high-effort subagents do research and build work.
