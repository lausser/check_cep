# Worked examples (few-shot exemplars)

Hand-written, **proven** (intent → ideal test) pairs that anchor the authoring
skill. Each passes deterministically against the eval sample app (see each
pair's `VERIFICATION.md`).

Read these to learn the target shape of a good authored test:

- **`MultiPageJourney/`** — the flagship. A realistic multi-page distraction
  journey (busy landing → non-obvious "Online Banking" entry → interstitial →
  login wall → dashboard). Shows: targeting non-obvious elements by stable ids
  amid noise, a login flow, snake_case `test.step()` titles, the one
  requested value as perfdata, and **never** asserting a dynamic value (the "Last login"
  timestamp).

- **`StableVsDynamic/`** — everyday value-capture discipline. Asserts the stable
  identity literally, captures the requested balance as perfdata
  (`NagiosPerfData: 'available_balance'=<number>`), and leaves the ticking
  session clock unasserted.

Both emit only the value their intent's `## Values to Capture` requests, and
their `VERIFICATION.md` lists it under `## Custom metrics` with the quoted
request.

> Each example is a service workspace without its pages: the test opens the
> sample app's `journey/` or `probes/` pages from the workspace folder, as a
> deployed check does. The tests in `tests/authoring-eval/golden/` of the
> check_cep repository are the eval twins of these examples.
