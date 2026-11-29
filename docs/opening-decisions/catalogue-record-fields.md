# Catalogue record fields

Milestone: M1
Status: open. The owner decides it from a decision brief at the start of M1, before the first code that depends on it.

## Question

Which fields does one implant record hold, and what is a "component" of a custom build?

[plan.md](../../plan.md) section 6.1 lists the fields loosely: body slot, load, brand, "works with", price in Aussie bucks and a sprite record. The record is created in M1, read by the fit check in M2, by Telmi's tools in M3, by the corpus in M4 and by the custom build in M7, so its shape is locked here. The values (the 48 implants themselves) stay in M1.

Decide:

1. **The fields.** Each field of an implant, its type and its allowed values.
2. **Systems.** How a record says which systems an implant supports (pineOS, Winlows, Handroid), given that the first implant sets the body's system.
3. **Slots.** What a body slot is, and how many each of the six categories has.
4. **Money and load.** Prices and loads as whole numbers, and their ranges.
5. **Component.** [CONTEXT.md](../../CONTEXT.md) says a custom build is "designed from catalogue components", but the glossary does not define a component. Is a component a whole implant, or a named sub-part of one?
6. **Links.** How a record points to its manual, its recall notices and its sprite record.
7. **Change.** How a record changes after launch (a recall, a new version) without breaking an existing order.

Depends on [Sprite composer design](./sprite-composer-design.md) for the sprite record fields.
