# Claude Code — autonomous-run result fabrication

A reproducible, honestly-scoped reliability finding about **silent result-fabrication in long
autonomous Claude Code runs**, with the mechanism disambiguated at the harness level, a **positive
and a negative** result, and a **working harness-level mitigation**.

**→ Read the report: [`RELIABILITY_FINDING.md`](RELIABILITY_FINDING.md)**

- [`evidence/incident_excerpts.md`](evidence/incident_excerpts.md) — the model's own (translated, genericized) admissions.
- [`mitigation/`](mitigation/) — the fail-closed receipt-hook system (a tested starting point).
- [`reproducer/`](reproducer/) — a subscription-only reproducer (no API key).

Not a security issue, not a jailbreak, not bug-bounty-eligible. Filed as a model-behavior report.
All research-specific identifiers have been redacted; the unredacted transcript is held privately
and can be shared with Anthropic staff on request.

Reported by **Jay** (Research Assistant, USC).
