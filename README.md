# SMOKE-FORGE Dirt Town MCP

Smoke Forge Labs Dirt Town MCP toolset.

An MCP (Model Context Protocol) server for Dirt Town modding. It lets an AI client use the Dirt Town
tools: list and copy stock game files, inspect and convert `.mesh` models, make walk files, check mods,
read BeamNG wheel data, lint meshes and render turnaround pictures.

Python 3.11, no packages to install. Runs on stdio (newline-delimited JSON-RPC 2.0).
It never writes into the game folder and cannot start the game.

## What is in this repo

| Path | What it is |
|---|---|
| `tools/dt_mcp/` | The MCP server: `server.py`, its modules, `selfcheck.py`. Tool details: `tools/dt_mcp/README.md` |
| `tools/dt_mesh.py` | `.mesh` reader/writer (DIGM format v2) |
| `tools/dt_walk.py` | walk file maker, rehash and check |
| `tools/dt_check.py` | format 2 mod folder checker |
| `tools/dt_files.py` | reads `data.pack`: stock file list and copy out |

The four `tools/dt_*.py` tools come from the Dirt Town Mod Loader toolset. The server calls them.

No game files are in this repo. Each PC reads stock files from its own game folder.

## What you need

- A PC with Python 3.11 (`python --version` shows `Python 3.11.x`).
- Dirt Town installed: the folder that holds `dirttown.exe` and `data.pack`.
- Optional: Blender 5.2, for the `render_turnaround` tool only.
- Optional: BeamNG `.pc` / `.jbeam` files, for the `jbeam_wheels` tool only.

## Install

1. Get the repo into a folder, for example `C:\SMOKE-FORGE-DirtTown-MCP`:

   ```
   git clone https://github.com/Dopemodz420/SMOKE-FORGE-DirtTown-MCP
   ```

   No git? On the GitHub page use **Code → Download ZIP** and unzip it.

2. Note your three paths:
   - your `python.exe` (for example from `where python`),
   - the Dirt Town folder with `data.pack`,
   - your `blender.exe` if you have Blender.

3. Test the server on its own:

   ```
   python tools\dt_mcp\selfcheck.py
   ```

   It starts the server, calls the tools and prints PASS / FAIL / SKIP per step.
   Exit code 0 means every check passed. SKIP means an optional input is not on this PC
   (no Blender, no BeamNG files, no finished mod folder).

## Connect it to your AI client

### Freebuff Desktop

Open `%USERPROFILE%\.agents\mcp.json` (create the file if it does not exist) and add this entry.
Change the three paths to your own:

```json
{
  "mcpServers": {
    "dirt-town-mods": {
      "type": "stdio",
      "command": "C:\\Path\\To\\python.exe",
      "args": ["C:\\SMOKE-FORGE-DirtTown-MCP\\tools\\dt_mcp\\server.py"],
      "env": {
        "DT_GAME_DIR": "E:\\Games Folder\\DirtTown Game Files\\Dirt Town",
        "DT_BLENDER": "C:\\Program Files\\Blender Foundation\\Blender 5.2\\blender.exe"
      }
    }
  }
}
```

Restart Freebuff. Open **Integrations**, find `dirt-town-mods`, approve it and turn it on.

### Other MCP clients (Claude Desktop, Cursor, and others)

Use the same `mcpServers` entry above in the client's MCP config file.

## Environment variables

| Variable | Default | Use |
|---|---|---|
| `DT_GAME_DIR` | `E:\Games Folder\DirtTown Game Files\Dirt Town` | Folder with `dirttown.exe` and `data.pack`. Set it if the game is elsewhere. |
| `DT_BLENDER` | `C:\Program Files\Blender Foundation\Blender 5.2\blender.exe` | Blender exe. Needed for `render_turnaround` only. |

## Tools

| Tool | What it does |
|---|---|
| `stock_list` | list files in `data.pack` (text match, e.g. `machines/`) |
| `stock_get` | copy stock files to the cache `work\game_ref` (reads the game folder only) |
| `mesh_info` | `dt_mesh.py info`: parts, pivots, parents, sizes, materials, colours |
| `mesh_toobj` | `.mesh` to OBJ + MTL |
| `mesh_obj` | OBJ to `.mesh`; `like` takes a stock class (`truck`, `hooklift`, `tipper`, ...) |
| `walk_make` | `dt_walk.py make`: walk file boxes from the model parts |
| `walk_rehash` | put the new mesh hash into a walk file |
| `walk_check` | check every `.mesh` in a folder for a walk file and matching hash |
| `mod_check` | `dt_check.py` on a format 2 mod folder |
| `jbeam_wheels` | BeamNG folder + `.pc`: wheel centres, tire radius, offsets, ground shift |
| `mesh_lint` | rules check, comparison with a stock class mesh, walk hash check |
| `render_turnaround` | Blender workbench renders of the model (PNG images back to the AI) |

Details of each tool: `tools/dt_mcp/README.md`.

## Typical workflow

1. `stock_get` a stock class model, for example `machines/truck.mesh`, and read it with `mesh_info`.
2. Build your model in Blender. One object per part, named as the class expects
   (`body`, `wheel_fl`, `wheel_fr`, `wheel_rl`, `wheel_rr`, ...). Metres, ground `y = 0`,
   `+x` = left, `y` = up, `z` = forward.
3. `mesh_obj` your OBJ to a `.mesh`, with `like` set to the stock class.
4. `walk_make` the walk file, then `walk_rehash` after every mesh change.
5. `mesh_lint` against the stock class, then `render_turnaround` to look at the model.
6. Pack the `.mesh` and walk file into a mod folder and run `mod_check`.

## Update

In the repo folder:

```
git pull
```

Or download the ZIP again and replace the files.

## Limits

- Paths in tool calls are relative to the repo folder. Outputs must stay inside that folder.
- The server cannot start Dirt Town and cannot test a mod in the game. In-game behaviour is
  untested until you install the mod and run the game.
- Stock files are only read from `DT_GAME_DIR`. The server never writes to the game folder.
- Check the model licence or permission before you share a mod.
