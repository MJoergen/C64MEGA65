# Tools of the Fix 2 assessment

Benches and scripts behind `FIX2-ASSESSMENT.md`. Simulator: nvc 1.21 (VHDL-2008).

| Folder | What it is |
|---|---|
| `lockstep/` | Two VIC-II versions side by side with the bus model of the core; every output compared in every clock; stimulus classes, attribution of differences to the hunk groups of Fix 2, the DEN sweep. |
| `directed/` | Short directed runs on top of the lockstep bench for the write cycles and pixels that the assessment names. |
| `irq/` | Raster interrupt bench with a model of VICE's rule. |
| `refpics/` | Scripts that measure VICE's modesplit reference pictures. |

The VIC-II sources that the benches compare are not in these folders: Fix 1 is `CORE/C64_MiSTerMEGA65/rtl/video_vicII_656x.vhd` of WIP-V6-A29, Fix 2 is the same file at commit `e08fc06` of https://github.com/Videodr0me/C64_MiSTer.

The example commands in the READMEs use the paths of the working folder in which the tools were written (`../../vic/vic_fix1.vhd` and so on). Give the paths of your own copies of the two VIC-II files instead. `directed/tb_lockstep.vhd` is the bench of `lockstep/` with a few additions that its README lists.
