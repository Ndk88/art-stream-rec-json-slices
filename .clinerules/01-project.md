# Project: artnet-sniffer

Experimental Art-Net receiver. Listens on UDP 0.0.0.0:6454, parses Art-Net packets,
shows a live in-place table in the terminal (per universe: packets/s, sequence loss,
first 2 RGBW chips as color swatch + dec + hex).

- Design source of truth: `docs/ARCHITECTURE.md`. Read it at the start of every task.
- Project status: `docs/progress.md`. Read it at the start of every task.
- Work items: `docs/tasks/Txx-*.md`. Do ONLY what the current task file says.
- Target: Python 3.13, Windows 11, PowerShell.
- Architecture is decided by the user (with a separate reviewer). Your job is implementation.
