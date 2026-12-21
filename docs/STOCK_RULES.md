# Stock model rules: part names and `.coarse` files

Read from Dirt Town's `data.pack`: `machines/*.toml`, the part lists of the stock machine
`.mesh` files and the stock `*.walk.toml` files. Use `stock_parts` (or `stock_list` +
`stock_get` + `mesh_info`) to check your own game build: game files change between builds.

## Part names the game moves

The game finds parts by name and moves them: wheels turn and steer, wipers sweep, the
tailgate swings. Everything else stays where it is in its parent part. With the
`stock_parts` tool, give a stock class name:

```
stock_parts {"mesh": "truck"}
stock_parts {"mesh": "machines/hooklift.mesh"}
```

| Stock class | Parts in its stock `.mesh` |
|---|---|
| `truck` (58 parts, v4) | `body`; `wheel_fl/fr/rl/rr`; `wiper_l/r` + `_axis`; cab parts `cab_seat`, `cab_belt_l/r` (+ `_hinge`, `_tip`), `cab_dial_rev/speed`, `cab_mirror`, `cab_needle_rev/speed` (+ `_axis`), `cab_pedal_brake/throttle` (+ `_axis`, `_pad`), `cab_shifter` (+ `_axis`, `_axis2`, `_grip*`), `cab_tell_beacon/brake/lights`, `cab_wheel` (+ `_axis`, `_grip_l/r`); recovery rings `tow_ring_l/r`, `tow_ring_back_l/r` (+ `_face`, `_hinge`, `_tip`) |
| `tipper` (4, v2) | `tipper`, `tailgate`, `tailgate_lip`, `chain_link` |
| `hooklift` (96, v2) | `body`, `cabin`, `leg`, `lock`, `slide`, `tip_frame`, `ram_barrel_l/r`, `ram_rod_l/r`, `axle_f/m/r`, `link_m_bogie_l/r`, `link_m_shaft`, `link_r_bogie_l/r`, `link_f_spring_*`, the `cab_*` set (dash, seats, key fob, curtains, nets, switch box), `wheel_fl/fr/ml/mr/rl/rr`, `wiper_l/r` + `_axis` |
| `hauler` (55) | `front`, `rear`, `bed`, `tailgate`, `chain_link`, `tip_barrel_l/r`, `tip_rod_l/r`, `tip_sleeve_l/r`, `bogie_l/r`, `axle_m/r`, wheels, cab parts, wiper |
| `dirtbike` (10, v4) | `frame`, `steer`, `fork_lower`, `swingarm`, `shock_barrel`, `shock_rod`, `stand`, `kick`, `wheel_f`, `wheel_r`. The only stock shock names are `shock_barrel` / `shock_rod` |
| others | `forward_station` (frame, jack_leg, 4 wheels), `compactor` (drum, front, rear, steer arms, 2 wheels), `tiltrotator` (14), `rock_claw` (8), `breaker` (2), `binder` (8), `large_loader` (58), `dozer` (336), `excavator` (188), `feeder` (419), `screener` (252), `wheeled_crusher` (224) |

No stock `bale_trailer` or `tractor` model is in `data.pack`.

## Extra parts: `bumper`, `shock_*_shaft`, `driveshaft_f`, pickup `tailgate`

No stock class mesh has a part named `bumper`, `driveshaft*` or `shock_*_shaft`, and
`tailgate` exists only on `tipper` and `hauler`. So no stock name rule makes these move.
The names are safe, but nothing moves them by name.

- **Loader stock-class mods** (game build 0.1.0): the game moves only the names its class
  model and spec use, plus the loader extras (`hh_steer`, `hh_needle_rpm/speed`,
  `hh_stage1..9`, `tandem_*`). Extra parts stay fixed in their parent.
- **Format 2 mods** (the game's own format): a mesh part moves only when the item has a
  `[[body]] part = "<name>"` row and a `[[joint]]` row that moves it. Many moving parts
  (driveshafts, steering link, shock shafts, levers) use one hinge body per part at the
  part pivot. No format 2 key ties a joint to an axle: a part that must follow the
  suspension needs a ram driven by a `[scripts] step` script, or it hangs on its hinge.
- **Cab lists:** stock `truck.toml` `[mesh]` has `inside = [cab_belt, cab_needle,
  cab_pedal, cab_shifter, cab_wheel]` (cab parts) and `lit = [cab_needle, cab_dial,
  cab_tell_lights]` (lit parts); `[[tell_tale]] part = cab_tell_brake / cab_tell_beacon`;
  lamps and `warning_light part = body`. Format 2 `[model]` takes the same `inside` and
  `lit` lists. A model that keeps its cab parts in `body` has nothing to list.
- **Stock walk files:** `truck.walk.toml` has 94 hulls: `body = 0` boxes for `body` plus
  one box each for the 4 wheels and the 2 wipers. `hooklift.walk.toml` uses bodies 0..3
  (`leg`, `lock`, `slide`, `tip_frame` have own bodies). `tipper.walk.toml` has 92
  `tipper` boxes on body 0 plus `tailgate` and `tailgate_lip` on bodies 1 and 2.
  `body = N` follows the physics body of a moving part, `part` names the mesh part.
  No stock walk file for `forward_station`.

## `.coarse` files (far copy / LOD)

- All 23 stock `machines/*.mesh` files have a same-name `.coarse` (binder, breaker,
  compactor, dirtbike, dozer, excavator, feeder, forward_station, hauler, hooklift,
  large_loader, the 3 buckets, rock_claw, screener, tiltrotator, tipper, tow_eye, truck,
  wheeled_crusher, winch).
- Format is `DIGC`, u32 version 1 (not `DIGM`). Made by the game's `tools/mod_coarse.py`
  from the mod kit (`dirt-town-mods.zip`). Size: `tow_eye.coarse` 2,356 B vs `.mesh`
  9,900 B; `hooklift.coarse` 2.13 MB vs `.mesh` 14.49 MB.
- Optional in format 2: `[model] coarse = "<file>.coarse"` beside `file` and `walk`.
  `dt_check.py` accepts a `.coarse` (limit 8 MB) and does not require it. The walk file is
  optional too (some stock machines have none, e.g. dirtbike).
- A mod without `.coarse` draws the full mesh at all distances. That should work but costs
  more triangles far away. Not tested in game: if many trucks in view slow the game down,
  make `.coarse` files with `mod_coarse.py` from the kit.
