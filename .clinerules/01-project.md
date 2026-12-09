# Project: art-stream-rec-json-slices

Records Art-Net light shows into the JSON format (version 2) (zip of part files) and unpacks
them on the server for Unreal Engine.

Modules (all under `modules/`, which is the import root):
- `common/` — shared pure logic: Art-Net protocol, JSON format, validation.
- `recorder/` — tkinter app that records Art-Net into a v2 zip and exports the patch CSV as MVR.
- `zip_worker/` — console unpacker: incoming zip -> validated show folder.
- `artnet_sniffer/` — finished experiment. FROZEN: never read or change it unless the task says so.

Every task names ONE module. Before starting, read in this order:
1. the task file `modules/<module>/docs/tasks/<ID>-*.md`
2. `docs/JSON-SPEC.md` (format version 2, shared by all modules)
3. `modules/<module>/docs/ARCHITECTURE.md` (design source of truth for the module)
4. `modules/<module>/docs/progress.md`

Do ONLY what the current task file says.
Target: Python 3.13, Windows 11, PowerShell.
Architecture is decided by the user (with a separate reviewer). Your job is implementation.
