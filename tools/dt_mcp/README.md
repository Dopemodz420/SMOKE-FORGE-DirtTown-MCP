# dt_mcp — Dirt Town modding MCP server

A small MCP (Model Context Protocol) server that lets an AI client use the project's Dirt Town tools:
stock game files, `.mesh` info/convert, walk files, mod checks, BeamNG wheel reading, mesh lint and
turnaround renders.

Python 3.11 only, no packages to install. Runs on stdio (newline-delimited JSON-RPC 2.0).

## Start

```
tools\python\python.exe tools\dt_mcp\server.py
```

Environment (optional):

| Variable | Default |
|---|---|
| `DT_GAME_DIR` | `E:\Games Folder\DirtTown Game Files\Dirt Town` (the folder with `dirttown.exe` and `data.pack`) |
| `DT_BLENDER` | `C:\Program Files\Blender Foundation\Blender 5.2\blender.exe` |

## Client setup

Add this to your MCP client config (Claude Desktop, Codex, Cursor, ...). Use the full paths on your PC.

```json
{
  "mcpServers": {
    "dirt-town-mods": {
      "command": "C:\\DopesAIProjects\\GameBuilding\\tools\\python\\python.exe",
      "args": ["C:\\DopesAIProjects\\GameBuilding\\tools\\dt_mcp\\server.py"]
    }
  }
}
```

Freebuff Desktop reads its connectors from `~/.agents\mcp.json`. The `dirt-town-mods` entry is
installed there. Open Connectors in Freebuff, approve the connector and its tools, and turn it on.

## Tools

| Tool | What it does |
|---|---|
| `stock_list` | list files in `data.pack` (pattern, e.g. `machines/`, `machines/*.toml`) |
| `stock_get` | copy stock files to the cache `work\game_ref` (read only from the game folder) |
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

Paths in tool calls are from the project root (`C:\DopesAIProjects\GameBuilding`). Outputs must stay inside
the workspace. The server never writes to the game folder and cannot run the game, so in-game behaviour is
still untested.

## Check

```
tools\python\python.exe tools\dt_mcp\selfcheck.py
```

Runs the server and calls every tool on real project files; exit code 0 when all pass.

## Files

- `server.py` — stdio loop, tool list, schemas
- `stock.py` — stock file cache on top of `tools/dt_files.py`
- `jbeam.py` — BeamNG jbeam/pc reader
- `lint.py` — mesh lint
- `turnaround.py` + `render_turnaround.py` — OBJ + Blender render script
- `dtlib.py` — shared paths, subprocess helpers
- `selfcheck.py` — end-to-end check
