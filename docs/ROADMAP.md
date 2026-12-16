# Roadmap

This is a **directional** roadmap — themes we are working on or considering, in rough
priority order. No dates, no commitments: items can move, change shape, or be dropped
as we learn. The best way to influence it is to
[open or upvote an issue](https://github.com/avallavall/jaot/issues).

## Now

Since JAOS shipped as the fifth solver (3.11), the work has been on what surrounds a
solve rather than on new solving features. 3.12 brought:

- **Accounts look after themselves.** People change their own password and email
  address and can ask for the verification email again, and an account an administrator
  creates gets an invitation to choose a password.
- **Teams look after themselves.** An invite asks before it joins and works while
  registration is closed, members can leave, owners can delete a workspace or hand over
  the organization, and the bell reports all of it.
- **Run history you can search.** The executions list and a trigger's run history can be
  filtered by solver, searched and sorted, and solve analytics has a per-solver view.
- **Less to run and less to explain.** Plausible analytics and the onboarding email
  sequence are removed, and the cookie banner is a plain notice, because JAOT sets
  essential cookies only.
- **The AI assistant runs on Claude Sonnet 5.5 / Opus 5.5.**

## Next

Nothing is queued right now.

## Later / Exploring

- **Optimization for Odoo** — a module that brings real optimization to Odoo, where the
  decisions worth optimizing already live (purchasing, inventory, production, delivery
  routes, workforce planning are the obvious candidates). Like JAOS, it has its own
  open-source repository, [jaom](https://github.com/avallavall/jaom), rather than being part
  of this one. Nothing is designed yet — including the first question, which is whether it
  talks to a JAOT instance over the public API or stands on its own.

## Not planned (for now)

Things we have considered and deliberately set aside — so you don't have to guess:

- **Multi-provider LLM support** (OpenAI-compatible endpoints, local models, etc.).
  The AI assistant currently targets the Anthropic API, including bring-your-own-key
  per organization. A full provider abstraction is designed but on hold.
- **Live data connectors in triggers** (databases, spreadsheets, HTTP feeds re-feeding
  models automatically). The complexity outweighs the value for now; importing data as
  datasets stays the supported path.
- **A live JModel view of canvas edits.** Previously listed under Next. "Derive draft"
  already turns a canvas or imported model into a JModel source on demand, and it only
  offers a draft that provably round-trips — recomputing that on every keystroke buys
  little for a view you read once.

---

*Shipped work is tracked in the [Changelog](CHANGELOG.md).*
