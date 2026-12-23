# Case study: the 3.3V pin that put out 4.7 volts

**In short:** a tester's low-cost ST-Link clone put 4.7 V on the pin marked 3.3V. The dryer's chip is
rated for 3.6 V at most. The kit now makes you measure that pin before it goes any further.

## What happened

The ST-Link is the small USB programmer that connects a computer to the dryer's board. The kit's
instructions already said never to use its 5V pin. They trusted the pin marked 3.3V.

A tester put a meter on that pin and read 4.7 V. Following the instructions exactly could have
destroyed a dryer.

**One dryer was hurt.** A tester's dryer got about 4.5 V from a faulty clone during setup, with a kit
from before this check existed. Its programming connection no longer works, and it still hasn't been
flashed. I have a possible repair plan, but it needs soldering to very small parts, so it's on hold.

## What I changed

The old instructions warned about the 5V pin, but nothing checked the 3.3V pin. V8.8(b), finished on
3 December 2026, added a gate:

| Meter reading on the 3.3V pin | What the kit does |
| --- | --- |
| Above 3.6 V | Stops, and says not to use that ST-Link |
| 3.0 to 3.6 V | Goes on, and saves the reading in the log |
| Below 3.0 V | Asks you to check the meter and measure again |

- The reading is taken with the ST-Link **not wired to the dryer**.
- Every step that connects to the dryer opens with a red NO 5V screen and waits for an answer.
- A multimeter moved from optional to required.
- The test report form asks for the reading, so I can see how common these clones are.

## Proof

An automated test types in good and bad readings on every change, and checks that a high one stops
the step. My own ST-Link reads 3.13 to 3.22 V and passes.

## What isn't proven

- The kit can't measure the voltage itself. It depends on an honest, correct reading.
- I don't know how many clones do this. I have reports from testers, not a survey.

## What I took from it

A label on a part isn't a measurement. When one mistake can destroy someone's hardware, the tool
should stop them, not just warn them.
