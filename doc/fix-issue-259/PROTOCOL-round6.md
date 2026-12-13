# Test round 6: Alpha 24X3 with a genuine 1764

Alpha 24X3 changes two things against Alpha 24X2. First: when the VIC-II interrupts a swap right before its last byte, that byte is no longer lost. It happens to about one swap in 800 with the screen on, so the tests of round 5 could not see it. Second: the core hands the bus over to the REU a little more cleanly at the start of every transfer; this might be the reason for the `Interrupt Register: err 1` that shows up in the CMD test now and then, but that is a guess. Three things need to be checked: that everything of round 5 still works, that the last byte of a swap now arrives, and how often the CMD test still reports the interrupt error.

Settings as in round 5: simulated REU off, everything else default. Start with a cold start (MEGA65 off for ten seconds).

## Part A: nothing may have changed (disk `reu-tests5.d64` of round 5, on Alpha 24X3)

Run these in a row and take a photo of each result:

1. `15-HEALTH`: `RESULT: REU AWAKE`, nine lines that end in `0 0`.
2. `13-SWAPCHK` (2 minutes): `RUNS OK: 20 OF 20, WRONG C64: 0 REU: 0`. This is the most important one of part A.
3. `3-VERIFY` (2 minutes): `0 FAULTS` in all five lines.
4. `12-POSITION` (two screens): `80 255 1` at the start of every line.
5. `1-FETCH` and `2-STASH` (2 minutes each): `RUNS OK: 20 OF 20, BAD BYTES: 0`.

## Part B: the last byte of a swap (`17-START`, on Alpha 24X3)

`17-START` is the test program of the C128 core team, on their disk `reu-tests6.d64` (`https://github.com/eilers/c128Mega65/tree/develop/test/reu-1764`). It runs for a few minutes and prints eight lines.

1. Run it three times on Alpha 24X3 and take a photo of each result. Expected: only zeros between the colon and `OF` in every line, for example `SWAP ON: 0 0 / 0 0 OF 2000` (in the swap lines the two numbers before the slash are wrong first and second bytes in the C64, the two after it wrong bytes in the REU).
2. If you still have Alpha 24X2 at hand: run it three times there as well. Expected: in the line `SWAP ON` the second number is above zero in most runs (2 or 3 on average), everything else zero. This shows that the test finds the fault that Alpha 24X3 removes.

## Part C: the CMD test

The patched CMD `REUTEST` at least ten times with the screen on (fifteen would be better). Please note for each run whether `Interrupt Register: err 1` shows up. On Alpha 24X2 it came in about one run of five. Ten runs without it would be a good sign, fifteen would make it very likely that the second change has removed it.
