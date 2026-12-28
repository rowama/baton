# `describe`: Profile the idea

- Run: `r_20261101_ab12`
- Recipe: `fit-check@8`
- State: **passed**
- Attempts: 2

## Attempt 1

- Worker: `owner`, dispatched by director:alice@host1 at 2026-11-01T12:00:11.000000Z
- Packet: `28afb4833efd85e3ea79c0d344798d4d1b87a0eb531f12f9e7e2489ab2937833` (worker profile `f318571584e4549a2c69d16523bef672ed295bce25dd2b7e42c18d086f690bf2`)
- Inputs:
  - input `idea` from `run.inputs.idea`: `867870c0b097c1d3983c49f69d1563b76116655255e7d973e766688bfdfdae5d`
- Result: completed at 2026-11-01T12:00:14.000000Z (`result.json` `7b3c949829cfaddf12f2bd006dd658546fafa8e88a2f83d22743b1b0e2185758`)
- Rejected:
  - output (root): 'scope' is a required property
  - output (root): 'work' is a required property
- Outcome: not accepted; ready for attempt 2

## Attempt 2

- Worker: `owner`, dispatched by director:alice@host1 at 2026-11-01T12:00:22.000000Z
- Packet: `73066bfcef99b8361a1e5ce05e3aa6fdba39877fc037e9097d387073744a2c59` (worker profile `f318571584e4549a2c69d16523bef672ed295bce25dd2b7e42c18d086f690bf2`)
- Retry guidance: Fill in every occurrence field.
- Inputs:
  - input `idea` from `run.inputs.idea`: `867870c0b097c1d3983c49f69d1563b76116655255e7d973e766688bfdfdae5d`
- Result: completed at 2026-11-01T12:00:25.000000Z (`result.json` `23d629895be099379cfcec28b66a21b261bc86982cf6bfe7dca6e14ede697546`)
- Gates:
  - provenance: passed
  - 0 schema: passed
- Outcome: **passed** at 2026-11-01T12:00:29.000000Z

## Accepted output

```json
{
  "scope": {
    "kind": "executing_a_process",
    "statement": "Review each vendor contract before signing."
  },
  "summary": "Vendor contract review",
  "work": {
    "bulk_processing": false,
    "dependent_reasoning": "high",
    "duration": "two days",
    "frequency": "a few per month",
    "handoffs": true,
    "human_signoffs": true,
    "judgment": "high",
    "latency_sensitive": false,
    "live_integration": false,
    "participants": [
      "legal agent",
      "owner"
    ],
    "record_value": "benefit"
  }
}
```
