# Workflow for every task

1. Read the files listed in `01-project.md` (task, spec, module ARCHITECTURE, progress).
2. Write a short plan (3-6 lines): files you will create/change, functions you will write.
   The task, spec and ARCHITECTURE are already verified by the reviewer:
   do NOT re-check examples or test values in your reasoning, implement them as written.
3. Implement one file at a time: think briefly, write the file, run the module tests.
4. All tests of the module must pass before you finish.
   - If the same test fails after 3 fix attempts, STOP and report the failure. Do not loop.
5. If the task is unclear or contradicts ARCHITECTURE.md or the spec: STOP and ask. Do not guess.
6. As soon as all tests pass: update `modules/<module>/docs/progress.md`
   (task -> `done`, one note line) and finish. Do not refactor, optimize or
   re-read finished files after the tests pass.
7. Finish with `attempt_completion` using exactly this report:

```
## Done: <ID>
Files: <list>
Tests: <N passed> (python -m unittest discover -s modules/<module>/tests -t modules -v)
Deviations from task: none | <list>
Open questions: none | <list>
```
