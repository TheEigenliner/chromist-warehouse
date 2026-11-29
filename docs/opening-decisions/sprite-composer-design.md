# Sprite composer design

Milestone: M0
Status: open. The owner decides it from a decision brief at the start of M0, before the first code that depends on it.

## Question

How does the sprite composer turn a sprite record into a pixel image?

The sprite composer draws every catalogue implant and every custom build from one library of parts ([CONTEXT.md](../../CONTEXT.md)). [plan.md](../../plan.md) builds it in M7, but the M0 art test needs six implants from it and M1 stores a sprite record for each implant, so its design is locked here. Hosted image generation is out of scope; sprites are composed by code.

Make a rough, throwaway prototype to react to: a mock that composes three implants from a tiny part set, under the rules chosen in the starting art rules decision.

It must answer:

1. **A part.** What one part is, and how parts layer into an implant.
2. **The library.** How many parts each of the six categories needs (eyes, ears, arms, legs, brain, skin) for 48 implants that look distinct.
3. **Brands.** How a brand shows in a sprite without a copied logo or design.
4. **The makers.** Who draws the parts: code written by agents, the owner in a pixel editor, licence-checked packs, or a mix.
5. **The sprite record.** The fields it needs.
6. **Where it runs.** In the browser or at build time, and how the same record always gives the same image.
7. **Custom builds.** How the image of a custom build differs from a catalogue implant.
8. **The bar.** The test that says the sprites look like they come from one game.

Depends on [Starting art rules for the M0 art test](./starting-art-rules.md).

## Notes

It forms the first art slice of M0 together with [Starting art rules for the M0 art test](./starting-art-rules.md).
