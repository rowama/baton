# Plan: Corner shop

In your words: "Ordering stock and the weekly sales summary are separate jobs, done by different people."

## Parts

1. Stock ordering (built now)
   Hands on to: Weekly sales summary, as order_list (what was ordered this week)
2. Weekly sales summary (later)
   Reads: order_list

## Alternatives considered

- One process for both: one approval instead of two, but the weekly summary would wait on every order.

## Remaining work

- Weekly sales summary
