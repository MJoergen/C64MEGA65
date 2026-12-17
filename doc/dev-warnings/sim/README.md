# Simulation scenarios of issue #213

The scenarios with which the warning windows of `../SPEC.md` were checked on the real firmware. They run with the full-system simulation of `doc/dev-a22x3/sim/` (its `README.md` describes the tool set, the layout of the work folder and the commands `vddirty` and `vdreg`, the option `--board` and the card options of `make_sd2.py` that these scenarios need). Each run of a scenario boots the firmware and leaves its logs and video RAM dumps in `<work>/out/A/runs/<scenario>[-<tag>]/NEW_nvc/`.

```
python3 make_sd2.py                                                    # sd/card_full.blk
python3 make_sd2.py --name jd --jd                                     # sd/card_jd.blk: with /c64/jd-c64.bin
python3 make_sd2.py --name reu --on C64_OSM_SIM_REU                    # REU on, Use hardware slot
python3 make_sd2.py --name reucrt --on C64_OSM_SIM_REU --on C64_OSM_SIM_CRT --off C64_OSM_EXP_PORT_HW
S=../../../wtA/doc/dev-warnings/sim
python3 sim.py run $S/wa_reu.stim NEW --sim nvc --sd sd/card_full.blk
python3 blkapply.py sd/card_full.blk ../runs/wa_reu/NEW_nvc sd/card_box2.blk
python3 sim.py run $S/wl_box2.stim NEW --sim nvc --sd sd/card_box2.blk
python3 sim.py run $S/wc_crtcfg.stim NEW --sim nvc --sd sd/card_reucrt.blk --board R3 --tag r3
python3 sim.py run $S/wc_crtcfg.stim NEW --sim nvc --sd sd/card_reucrt.blk --board R6 --tag r6
python3 sim.py run $S/wf_jiffy.stim NEW --sim nvc --sd sd/card_jd.blk --tag jd
python3 sim.py run $S/wi_shortcut.stim NEW --sim nvc --sd sd/card_reu.blk
python3 sim.py run $S/wm_flush.stim NEW --sim nvc --sd sd/card_reu.blk
python3 sim.py run $S/<other scenario>.stim NEW --sim nvc --sd sd/card_full.blk
python3 evalsteps.py ../runs/wa_reu/NEW_nvc          # menu bits per step, config file writes
python3 osmtext.py --summary ../runs/wa_reu/NEW_nvc  # every screen as one line
```

| Scenario | Card | What it shows |
|---|---|---|
| `wa_reu` | `card_full` | The window of the REU and its keys: a key is marked as soon as it is pressed, the last key once more is ignored, a wrong cursor key starts again, Help and F1 are ignored, Space, Run/Stop and Enter go back without a change and without a reset; the box (F13 and Enter ticks and unticks it, any other key after F13 counts as usual); after the fourth key the REU is on, the menu is back with the cursor on the same line and only then the C64 is reset; REU off and on again without a window once the box was ticked; a ticked box of a window that was left is not saved; closing the menu writes the config file once (the REU byte and byte 333, flag 0), and closing it without a change writes nothing |
| `wl_box2` | the card after `wa_reu` | A warning whose box was ticked does not come back after a new start, the others do (REU and simulated cartridge, IEC, JiffyDOS) |
| `wb_crt` | `card_full` | The REU together with a simulated cartridge: REU on while "Simulate cartridge" is selected, "Simulate cartridge" while the REU is on, "Use hardware slot" while the REU is on (window of the REU), the CRT line with Space while "Use hardware slot" is selected (window, go back: no file browser; confirm: file browser, load); replacing a loaded `.crt`, unloading it and loading the next one show no window |
| `wc_crtcfg` | `card_reucrt` | The first `.crt` after a start with the REU and "Simulate cartridge" in the config file; no window at the start; the notes: a second SID at DF00 in the windows of the second SID, of the REU and of the REU with the cartridge, and on R3 also the note about the HyperRAM in the last one. Run it with `--board R3` and `--board R6` |
| `wd_rrnet` | `card_full` | RR-Net from Off to On (window), from one On item to another and back to Off (no window); the note about a second SID at DE00 in both directions |
| `we_sid` | `card_full` | The second SID: the port first (DE00 with a mono SID: no window, then a stereo SID: window) and the stereo SID first; from DE00 to DF00 and from DF00 to DE00: window again; to D420 and to a mono SID: no window |
| `wf_jiffy` | `card_full`, `card_jd` | JiffyDOS: with the card without `/c64/jd-c64.bin` the window has the note about the missing file, with `card_jd` it has none; Games System shows no window |
| `wg_hdmi` | `card_full` | HDMI Frame Sync: Raw in PAL and in NTSC; switching the model between PAL and NTSC shows no window, and no selection of this scenario resets the C64 |
| `wh_iec` | `card_full` | IEC: the text about the drives of the core with drive 8 on, drives 8 and 9 on, drive 9 on, and both off (then without the advice to switch them off) |
| `wi_shortcut` | `card_reu` | The keyboard shortcut Load CRT (F10) while the REU is on: the window appears over the C64; going back switches the on-screen display off and connects the keyboard to the C64 again after 333 ms, without a change; going on opens the file browser and loads the `.crt` |
| `wj_hold` | `card_full` | Keys held in real time (`cycspeed 1`): Down held for 2 s as the fourth key keeps the window open until it is released and does not move the cursor of the menu; Return held for 1 s opens the window, which stays open |
| `wk_dirty` | `card_full` | Rule 3 with the dirty flag of the model (`vddirty`): "Please wait" for a setting without a warning (Kernal, CRT line with the REU off while "Use hardware slot" is selected) and after a confirmed warning (JiffyDOS, REU, CRT line with the REU on), its end by itself and its cancellation (Space, Run/Stop, Enter); nothing changes while it waits, the reset comes at the end, and a ticked box counts only if this window is not cancelled either; HDMI Raw (no reset) shows no "Please wait" |
| `wm_flush` | `card_reu` | Rule 3 with a real write-back of a mounted D64 (`vdreg` sets the flush start flag): the firmware saves the image inside the window "Please wait", in the visible menu and in the session of the keyboard shortcut Load CRT; the deepest use of the stack and of the register banks by the warning windows |

Two things to know when writing a scenario: a change of the dirty flag makes the open menu draw itself anew, and a key of 3 ms that is pressed during that redraw is lost, so wait after `vddirty` (`wait_ms 30`, then `wait_quiet`: a `wait_quiet` alone can end at once, because it counts from the last activity before it); and the text `Unloaded CRT/ROM #` is sent while the Space key is still held, so its `wait_uart` ends with a timeout that does no harm (as in `r2`).

A simulated second takes about seven minutes on an idle computer (nvc) and the boot is 0.63 s; the scenarios simulate 1.8 to 5.3 s each, `wm_flush` 8.0 s (the mount and two write-backs of a D64).
