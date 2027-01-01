# How Claude runs the factory

A Claude cloud session follows [`foreman.md`](foreman.md). It starts a fresh agent for each stage of
[the blueprint](../../factory/factory.yaml), and [`runtime/factory.py`](../factory.py) checks each result against GitHub before the run
moves on. The state of a run is the list of comments on its issue, so another session can continue it.

Start it by hand with this message, or store the message as a scheduled task that starts a new session and fire it:

> Follow `runtime/claude/foreman.md` in jburns24/software-factory for this request: `<issue>`

The triggers in `factory/automations/` are not connected yet.

The definition never depends on this folder, so another vendor can be added as `runtime/<vendor>/`.
[How to write a request](../../docs/runbooks/build-an-application.md).
