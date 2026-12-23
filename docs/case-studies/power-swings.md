# Case study: a test that passed and shouldn't have

**In short:** my new heater control held the right temperature, so it passed. The log showed it was
cutting the heater to zero over and over. The simulator had missed it, and so had my pass rule.

**Status: solved on my dryer.** On 22 December 2026 the new control ran for about 3 hours with no
unnecessary cuts. It's in V8.14(b). The chambers were empty, and no other dryer has run it yet.

## What happened

A tester on the public V8.8(b) told me the left chamber's display was swinging between 92 and 98 °C on a
100 °C run. That was a big part of why I wanted a new heater control. I had one built for a development
version, V8.12.dev, and in simulation it was smooth.
On my dryer, on 20 December 2026, it held 100 °C with no error codes:

| Left chamber, 35 minutes of holding | Result |
| --- | --- |
| Air temperature, target 98 °C | 97.7 to 98.4 °C. **Pass** |
| Heater power | Cut to zero more than 100 times. **The pass rule didn't look at it** |

The calibration notes from the night before had already mentioned swings, as something to fix later.
That evening I saw the power jumping between 0 and 100 % on the graph of a 45 °C run. The next build,
V8.13.dev, had a fix for one cause of it. It still swung:

![Heater power cuts to zero 22 times in 20 minutes while the chamber air settles near 58 °C](../images/power-swings.png)

I stopped work on new features until this was solved.

## Why the simulator missed it

The heater control contained a model of the dryer, and the simulator tested it **against that same
model**. The control could only ever agree with itself.

The model was wrong in one important way. It assumed half the power gives half the heat. Seven logged
runs from my dryer say otherwise:

| Heater power | Share of full heat |
| --- | --- |
| 10 % | about 5 % |
| 20 % | about 14 % |
| 30 % | about 48 % |
| 45 % | about 88 % |

So the control kept overshooting, and a safety rule kept cutting the power.

## What changed

- **A better test.** The simulated chamber is now fitted to the seven real runs. The old control
  swings on it, as it does on the dryer.
- **A better pass rule.** I set it at no unnecessary cuts to 0 % power. Holding the temperature is no
  longer enough.
- **A new control** that uses the measured heat curve.

## Results in simulation

- No cuts at any setting, in either chamber.
- With heater strength, heat loss and sensors up to 50 % off at random, 57 of 4,200 runs still had
  cuts, 7 at most.

## Results on the real dryer (22 December 2026)

| Run, chambers empty | Unnecessary cuts | Air against target at the end |
| --- | --- | --- |
| Left, 100 °C, 89 minutes, lid opened once | 0 | within 0.2 °C |
| Left, 45 °C, 71 minutes, cooling down from 100 °C | 0 | 0.1 to 0.3 °C over |
| Left, 60 °C, 32 minutes | 0 | within 0.1 °C |
| Right, 60 °C, 74 minutes | 0 | within 0.1 °C |
| Right, 75 °C, 106 minutes | 0 | within 0.3 °C |

The left 60 °C run is the one that failed the night before:

![Before: heater power cuts to zero 24 times. After: it stays near 15 % with no cuts](../images/power-before-after.png)

The power also dropped to zero once when I stopped the left chamber and restarted it after 2 seconds, on purpose.
The fan stayed on.

## What isn't proven

- Chambers full of filament hold more heat than empty ones. I haven't run that yet.
- This is one dryer. The tester whose display swung hasn't run the new control, so I can't say it
  fixes theirs.

## What I took from it

A simulator that shares its assumptions with the thing it's testing can't find those mistakes. Test
against real measurements, and ask what your pass rule doesn't look at.
