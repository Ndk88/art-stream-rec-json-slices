# Workflow for every task

1. Read the task file, `docs/ARCHITECTURE.md` and `docs/progress.md`.
2. Write a short plan (3-6 lines): files you will create/change, functions you will write.
3. Implement one file at a time. Run the tests after each file.
4. All tests must pass before you finish.
   - If the same test fails after 3 fix attempts, STOP and report the failure. Do not loop.
5. If the task is unclear or contradicts ARCHITECTURE.md: STOP and ask. Do not guess.
6. Update `docs/progress.md`: set the task to `done`, add a line with notes.
7. Finish with `attempt_completion` using exactly this report:

```
## Done: Txx
Files: <list>
Tests: <N passed> (python -m unittest discover -s tests -v)
Deviations from task: none | <list>
Open questions: none | <list>
```
