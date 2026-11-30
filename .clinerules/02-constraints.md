# Hard constraints (never break these)

1. Python standard library ONLY. Never run `pip`, never create requirements.txt,
   never import third-party packages (no pytest, numpy, colorama, rich, etc.).
2. Touch ONLY the files listed in the task's "Files" section.
   If another file must change, STOP and ask the user.
3. Read-only for you: `.clinerules/`, `docs/`, every `modules/*/docs/ARCHITECTURE.md`,
   every `modules/*/docs/tasks/`, and the whole `modules/artnet_sniffer/`.
4. Do not change public names/signatures defined in ARCHITECTURE.md or the task.
5. Edit existing files with `replace_in_file`. Use `write_to_file` only for new files.
6. Keep each source file under ~250 lines (test files under ~350).
   If a file ends up longer, do NOT shorten or compress it: keep it readable
   and report the line count under "Deviations from task".
7. Everything in English: code, comments, docstrings, output messages.
8. Do not add features, options or files that the task does not ask for.
9. Imports between modules use the import root `modules/`:
   `from common.format import make_layout`. Never use relative imports across modules.
   `common` must never import from `recorder` or `zip_worker`.
10. Network in tests: bind only to 127.0.0.1, use port 0 (OS-assigned), always close sockets.
11. Files in tests: only inside `tempfile.TemporaryDirectory()`. Never write into the repo.
