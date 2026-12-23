# Case study: an edge case that leaves the fan off

**In short:** this is an edge case on the Space Pi X4 Lite. Stopping a chamber and restarting it within
about 3 seconds can leave its heater at full power with its fan off, and no error code shows at first.
Normal use, with more time between runs, doesn't trigger it. I've seen it on one dryer, with factory
firmware V0.1.2.

**If you own one:** wait 10 seconds before you restart a chamber. If the fan goes quiet during a
run, stop the chamber right away. It applies to Faux Pi V8.8(b) and older too. V8.14(b) fixes it.

## How it was found

I was adding a longer fan run after a heating job. While the AI tool checked that change in an
emulator, it found that a quick restart could turn the fan off. The factory firmware behaved
the same way in the emulator.

An emulator isn't a dryer, so I tried it on mine.

## Checked on a real dryer (21 and 23 December 2026)

1. **On my development build**, which keeps the factory fan timing, I restarted a chamber quickly
   five times. The fan went off with the heater on twice: once for about 3 seconds, and once for
   2 minutes 12 seconds, until I stopped it.
2. **That left a question: was it my firmware?** So I put the factory firmware back, with one
   addition, a routine that sends a log. It happened on the first try. The fan was off for about
   41 seconds with the heater at 100 %. I heard it go quiet, and I stopped the chamber by hand.
3. **One try isn't much**, so on 23 December I did 11 more quick restarts on the factory firmware, 1 to
   2 seconds after a stop, at 50 °C with the chambers empty. The fan went off with the heater at 100 % in 8: 4 of
   6 in the right chamber and 4 of 5 in the left. In 7 of those it stayed off until I stopped the chamber. In
   the other it came back after about a second. When I waited 5 seconds or more, 7 of 7 starts were
   normal. No error codes showed.

![Log from the factory firmware test: the fan is off for about 41 seconds while the heater is at 100 %](../images/fan-off-heater-on.png)

In the first factory try, the heater's own sensor read only 25.5 °C after those 41 seconds, then kept climbing after the heat
was off. Without moving air it reacts late, so it can't be relied on as a warning.

## Cause and fix

Stopping a chamber starts a 5-second "fan off" countdown. Restarting doesn't cancel it, so it runs
out during the new run and turns the fan off.

The fix holds the countdown at zero while a chamber is running. On my dryer I repeated the quick
restart three times with the fix in, and the fan stayed on each time. The heater was on in only one
of the three, because the other chamber was still warm.

That wasn't enough, so on 22 December a laptop repeated it 20 times on V8.14.dev, 10 in each chamber, with 1 to 2 seconds
between stop and start. The heater came on and the fan output stayed on in all 20. That evening I did 6 more by hand, 3 in each
chamber, and the fans kept running in all 6.

## What isn't proven

- This is one dryer, and I was trying to trigger it.
- A cooler heater seems to matter. On 23 December, with the heater's sensor at 66 °C or lower at the restart, it
  happened in 7 of 7. At 71 °C or higher it happened in 1 of 4, for about a second.
- The 3-second limit comes from the emulator. In the 21 December logs, all three restarts about 2 seconds
  after the stop showed it, and none of the three at about 3 to 4 seconds did. The log is only
  good to about a second.
- In the emulator, the 140 °C heater cutoff still worked with the fan off. I haven't tested that on
  a dryer.
- I haven't checked newer factory firmware.
- The 20 laptop tries were read from the log. It shows that the fan was switched on, not that the blades
  turned.

## What I took from it

Edge cases like this are easy to miss: my own betas had it for weeks. I now have every build checked
against a list of dangerous edge cases.
