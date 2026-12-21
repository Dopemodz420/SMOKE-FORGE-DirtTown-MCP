# dt_mcp — Dirt Town modding MCP server

A small MCP (Model Context Protocol) server that lets an AI client use the Dirt Town tools:
stock game files, `.mesh` info/convert, walk files, mod checks, BeamNG wheel reading, mesh lint and
turnaround renders.

Python 3.11 only, no packages to install. Runs on stdio (newline-delimited JSON-RPC 2.0).

## Start

From the repo folder (the folder that holds `tools\`):

```
python tools\dt_mcp\server.py
```

If the repo has its own Python, use `tools\python\python.exe` instead of `python`.

Environment (optional):

| Variable | Default |
|---|---|
| `DT_GAME_DIR` | `E:\Games Folder\DirtTown Game Files\Dirt Town` (the folder with `dirttown.exe` and `data.pack`) |
| `DT_BLENDER` | `C:\Program Files\Blender Foundation\Blender 5.2\blender.exe` |

## Client setup

Add this to your MCP client config (Freebuff Desktop, Claude Desktop, Codex, Cursor, ...). Use the full
paths on your PC.

```json
{
  "mcpServers": {
    "dirt-town-mods": {
      "type": "stdio",
      "command": "C:\\Path\\To\\python.exe",
      "args": ["C:\\Path\\To\\SMOKE-FORGE-DirtTown-MCP\\tools\\dt_mcp\\server.py"],
      "env": {
        "DT_GAME_DIR": "E:\\Games Folder\\DirtTown Game Files\\Dirt Town",
        "DT_BLENDER": "C:\\Program Files\\Blender Foundation\\Blender 5.2\\blender.exe"
      }
    }
  }
}
```

Freebuff Desktop reads its MCP servers from `%USERPROFILE%\.agents\mcp.json`. Add the `dirt-town-mods` entry
there, restart Freebuff, open **Integrations**, approve the connector and turn it on.

## Tools

| Tool | What it does |
|---|---|
| `stock_list` | list files in `data.pack` (plain text match, e.g. `machines/` or `machines/hooklift`) |
| `stock_get` | copy stock files to the cache `work\game_ref` (read only from the game folder) |
| `stock_parts` | list the parts of a stock class mesh (`truck`, `hooklift`, `tipper`, ...): name, parent, pivot, triangles |
| `mesh_info` | `dt_mesh.py info`: parts, pivots, parents, sizes, materials, colours |
| `mesh_toobj` | `.mesh` to OBJ + MTL (default `work\dt_mcp_out\<name>.obj`) |
| `mesh_obj` | OBJ to `.mesh`; `like` takes a stock class name (`truck`, `hooklift`, `tipper`, ...) or `.mesh`; `pivot`, `scale`, `turn`, `linear_colours` |
| `walk_make` | `dt_walk.py make`: walk file with `main`, `into`, `box`, `boxb`, `offset`, `cell` |
| `walk_rehash` | put the new mesh hash into a walk file |
| `walk_check` | check every `.mesh` in a folder for a walk file and hash |
| `mod_check` | `dt_check.py` on a format 2 mod folder (or `all`) |
| `jbeam_wheels` | BeamNG folder + `.pc`: wheel hub, rim, tire radius, mesh offsets/turns, wheel centre in Dirt Town axes, ground shift |
| `mesh_lint` | rules check + comparison with a stock class mesh + walk hash check |
| `render_turnaround` | Blender workbench renders (PNG returned as image blocks), default `work\dt_mcp_out\<name>_turnaround\` |

Paths in tool calls are relative to the repo folder. Outputs must stay inside the repo folder. The server
never writes to the game folder and cannot run the game, so in-game behaviour is still untested.

## Check

```
python tools\dt_mcp\selfcheck.py
```

Runs the server and calls the tools. Exit code 0 when all pass. Tests that need an optional input are
skipped when it is missing: Blender for `render_turnaround`, BeamNG files for `jbeam_wheels`, a finished
mod folder for `mod_check`.

## Files

- `server.py` — stdio loop, tool list, schemas
- `stock.py` — stock file cache on top of `tools/dt_files.py`
- `jbeam.py` — BeamNG jbeam/pc reader
- `lint.py` — mesh lint
- `turnaround.py` + `render_turnaround.py` — OBJ + Blender render script
- `dtlib.py` — shared paths, subprocess helpers
- `selfcheck.py` — end-to-end check

The server calls `tools/dt_mesh.py`, `tools/dt_walk.py`, `tools/dt_check.py` and `tools/dt_files.py`
from the repo's `tools\` folder.
