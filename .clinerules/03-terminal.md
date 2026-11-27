# Terminal rules (Windows 11, PowerShell)

- Use `python`, not `python3`. Chain commands with `;`, never `&&`.
- Run tests from the project root:
  `python -m unittest discover -s tests -v`
- The full test suite must finish in under 10 seconds.
- NEVER start `sniffer.py` or `tools/send_test.py` without `--duration N` (N <= 5).
  Without it they run forever and you will hang.
- Never delete files or folders with shell commands.
- Git: only `git status` and `git diff` are allowed. The user commits and pushes.
- Do not change environment variables, system settings or firewall rules.
