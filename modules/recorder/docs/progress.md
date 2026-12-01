# Progress — recorder

| Task | Title                                   | Status |
|------|-----------------------------------------|--------|
| R01  | core/assembler.py + tests               | done   |
| R02  | core/session.py + tests                 | done   |
| R03  | core/writer.py + tests                  | done   |
| R04  | core/fields.py + tests                  | done   |
| R05  | core/settings.py + tests                | todo   |
| R06  | core/worker.py + tests                  | todo   |
| R07  | ui/form.py                              | todo   |
| R08  | ui/status_view.py + ui/app.py + entry   | todo   |

## Notes
<!-- One line per finished task: date, task, short note. Agent appends here. -->
2026-11-30: R01 done — FrameAssembler per ARCHITECTURE section 4, 11 unittest tests all pass.
2026-11-30: R02 done — RecordingSession + FrameClock per task R02, 15 unittest tests all pass.
2026-11-30: R03 done — PartWriter (streaming parts, meta.json, level-9 zip) per ARCHITECTURE section 6, 7 new unittest tests, full recorder suite of 33 tests all pass.
2026-11-30 Review fix (reviewer): writer uses new zip_base_name(inst, seq, version); test_writer names updated.
2026-12-01: R04 done — fields.py (input filters, validate_form, parse_form, summary_line, RecordConfig) per ARCHITECTURE section 7, 14 new unittest tests, full recorder suite of 47 tests all pass.
