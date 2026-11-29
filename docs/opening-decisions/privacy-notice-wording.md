# Privacy notice wording and the notices a customer must see

Milestone: M3
Status: open. The owner decides it from a decision brief at the start of M3, before the first code that depends on it.

## Question

What may the privacy notice truthfully say, and which other notices must a customer see?

[plan.md](../../plan.md) section 7 says the privacy notice "must be true word for word". The research in [Claude API facts](../research/claude-api-facts.md) and [Embedding source facts](../research/embedding-sources.md) found that the draft is not true as written:

- The draft says each visit "is deleted within 24 hours". The model provider may keep messages for up to 30 days by default, and for up to 2 years if a message is flagged. The 24-hour promise can cover only the project's own storage.
- The draft names one AI model provider. A hosted embedding source would process the customer's question as well.
- The provider's usage policy requires telling a customer that they talk to an AI, at the start of each chat or in the interface.
- The draft has no notice that an answer may be wrong.
- An answer that recommends treatment or a dose would count as a high-risk use under the provider's usage policy.

The notice is written in M11, but what it promises fixes what the system may store from M3 onward, so the promise is decided at the start of M3.

Decide:

1. **The promise.** What the project itself stores, for how long, and the exact claim the notice makes about it.
2. **The providers.** How the notice describes the model provider's own retention, and whether a second provider may ever see a customer's words.
3. **The AI disclosure.** Where a customer is told that Telmi is an AI: the welcome line, the interface, or both.
4. **The accuracy notice.** Whether the permanent fiction banner covers "answers may be wrong", or a separate line is needed.
5. **Health-like questions.** How Telmi answers a question about a real body or a real treatment without giving advice, and whether that is the real-world gate's job or a separate rule.
6. **The unconfirmed fact.** The provider's documents disagree on the default retention (30 days or none). Who confirms it, and what the notice says until then.

The findings are in [research/claude-api-facts.md](../research/claude-api-facts.md) and [research/embedding-sources.md](../research/embedding-sources.md).

## Notes

It must be decided before M3 stores the first customer message.
