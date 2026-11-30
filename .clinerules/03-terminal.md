# Terminal rules (Windows 11, PowerShell)

- Use `python`, not `python3`. Chain commands with `;`, never `&&`.
- Always run commands from the repository root.
- Run the tests of one module (replace `<module>` with `common`, `recorder` or `zip_worker`):
  `python -m unittest discover -s modules/<module>/tests -t modules -v`
- The full test suite of a module must finish in under 10 seconds.
- NEVER start GUI apps (`modules/recorder/run_recorder.py`) or long-running loops
  (`modules/zip_worker/run_unpacker.py` without `--once`). They run forever and you will hang.
- Never delete files or folders with shell commands.
- Git: only `git status` and `git diff` are allowed. The user commits and pushes.
- Do not change environment variables, system settings or firewall rules.
