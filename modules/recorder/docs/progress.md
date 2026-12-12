# Progress — recorder

| Task | Title                                    | Status |
| ---- | ---------------------------------------- | ------ |
| R01  | core/assembler.py + tests                | done   |
| R02  | core/session.py + tests                  | done   |
| R03  | core/writer.py + tests                   | done   |
| R04  | core/fields.py + tests                   | done   |
| R05  | core/settings.py + tests                 | done   |
| R06  | core/worker.py + tests                   | done   |
| R07  | ui/form.py + tests                       | done   |
| R08  | ui/status_view.py + tests                | done   |
| R09  | ui/app.py + run_recorder.py + tests      | done   |
| R10  | name length limit + file name in summary | done   |
| R11  | ignored universes (assembler, worker)    | done   |
| R12  | status panel layout                      | done   |
| R13  | big buttons + state indicator            | done   |
| R14  | output folder check + disk errors        | done   |
| R15  | core: tips.py, slices wording, P/Sec     | done   |
| R16  | form: tip column, output file name       | done   |
| R17  | status view: U labels, P/Sec, log times  | done   |
| R18  | app: colored buttons, state log, size    | done   |
| R19  | progress_bar.py: canvas bar with text    | done   |
| R20  | status view: bar, ignored line, clear    | done   |
| R21  | app + form: hover, hand cursor, clear    | done   |
| R22  | writer: compression methods + log line  | done   |
| R23  | core: compression field, version 0.1.1   | done   |
| R24  | form: Sequence (Show), slots, Output     | done   |
| R25  | app: buttons inside the form blocks      | done   |
| R26  | core/patch_csv.py + tests                | done   |
| R27  | core: patch mode in fields.py, LZMA default, 0.1.2 | done   |
| R28  | form: patch CSV row, log warning colour      | done   |
| R29  | app: patch log, re-read at Start server      | done   |
| R30  | core/mvr_export.py + csv_rows + tests        | done   |
| R31  | form + app: Export MVR button, 0.1.3         | done   |
| R32  | core: X/Y/Z at load, export from patch, mvr_dir | done   |
| R33  | form: MVR block (folder, file, export, tip)  | done   |
| R34  | MVR always next to the CSV (no folder)       | done   |
| R35  | assembler: shared / per-universe sequence    | done   |
| R36  | worker + writer: sender IP, seq_mode, 0.1.4  | done   |
| R37  | status panel: "-" and lost text with mode    | done   |
| R38  | start recording on the first DMX change      | done   |

## Notes

<!-- One line per finished task: date, task, short note. Agent appends here. -->

2026-11-30: R01 done — FrameAssembler per ARCHITECTURE section 4, 11 unittest tests all pass.
2026-11-30: R02 done — RecordingSession + FrameClock per task R02, 15 unittest tests all pass.
2026-11-30: R03 done — PartWriter (streaming parts, meta.json, level-9 zip) per ARCHITECTURE section 6, 7 new unittest tests, full recorder suite of 33 tests all pass.
2026-11-30 Review fix (reviewer): writer uses new zip_base_name(inst, seq, version); test_writer names updated.
2026-12-01: R04 done — fields.py (input filters, validate_form, parse_form, summary_line, RecordConfig) per ARCHITECTURE section 7, 14 new unittest tests, full recorder suite of 47 tests all pass.
2026-12-01: R05 done — settings.py (load_settings never raises, atomic save with ensure_ascii=False) per ARCHITECTURE section 8, 6 new unittest tests, full recorder suite of 53 tests all pass.
2026-12-01: R06 done — worker.py (threaded UDP loop, command queue, 10 Hz status, start/stop/shutdown, temp cleanup) per ARCHITECTURE section 9, 8 new unittest tests with real UDP on 127.0.0.1:port 0, full recorder suite of 61 tests all pass in ~2.2 s.
2026-12-01: R07 done — ui/form.py FormPanel (ARCHITECTURE section 10.1: sections, typing filters, errors, summary, lock) + ui/**init**.py, 7 new unittest tests with hidden Tk windows, full recorder suite of 68 tests all pass in ~2.5 s.
2026-12-01: R08 done — ui/status_view.py (pure universe_row/status_line/progress_percent + StatusView widget: tree table, status line, progressbar, capped log) per ARCHITECTURE section 10.2, 9 new unittest tests, full recorder suite of 77 tests all pass in ~2.9 s.
2026-12-01: R09 done — ui/app.py RecorderApp (form + button row + StatusView layout, 100 ms polling, close saves settings) and run_recorder.py per ARCHITECTURE section 10.3; record-flow test race fixed by requiring the server button to be normal before treating saving as finished; approved deviation: root.after_cancel(app.\_poll_id) in test tearDown (inside the try) to drop the benign Tcl "after" warning from the mandated destroy, 6 new unittest tests, full recorder suite of 83 tests all pass in ~4.5 s, 3 runs in a row.
2026-12-01 Review fix (reviewer): app.py layout per ARCHITECTURE 10.3 (status view in the right column, buttons in a row); R09 task/ARCHITECTURE updated with the approved tearDown after_cancel and the record-flow predicate.
2026-12-01 Review fix (reviewer): run_recorder.py handles Ctrl+C like closing the window; manual check step 5 sets chips 384.
2026-12-01 Review change (user request): writer names parts seq_slice_NNNN.json from 0; tests updated.
2026-12-01: R10 done — name fields capped at MAX_NAME_LENGTH (allow_name_input + validate_form check) and summary line ends with the file name from zip_base_name; summary label wraps at SUMMARY_WRAP, 4 new/updated unittest tests, full recorder suite of 87 tests all pass in ~4.7 s, 3 runs in a row.
2026-12-01: R11 done — FrameAssembler.ignored_ports() (ArtDmx ports outside the layout, kept across reset_counters) and WorkerStatus.ignored per ARCHITECTURE 11.2, 2 new/updated unittest tests, full recorder suite of 88 tests all pass in ~6.4 s, 3 runs in a row.
2026-12-01: R12 done — status_view per ARCHITECTURE 11.3: 5-column table (universe/packets/lost/age/length) with N.S.U & Number labels, progress bar on top, status line, pannable table + log each with a vertical scrollbar, ignored-universes suffix on the status line, 4 new/updated unittest tests, full recorder suite of 92 tests all pass in ~4.7 s, 3 runs in a row.
2026-12-01: R13 done — Big.TButton style (bold, +3 size, ▶/■/● symbol texts) + colored dot indicator with state word per ARCHITECTURE 11.4, 2 new unittest tests, full recorder suite of 94 tests all pass in ~5.0 s, 3 runs in a row.
2026-12-01: R14 done — worker prepare_output_dir (mkdir + .write_test probe) checked in app.start_server, OSError in _record_step aborts the recording and the worker keeps listening (new message "error: recording lost: {exc}", Worker.is_alive), app._poll resets a dead worker ("server stopped unexpectedly", form unlocked), 5 new unittest tests, full recorder suite of 99 tests all pass in ~5.7 s, 3 runs in a row.
2026-12-01: R15 done — new core/tips.py (output_file_name, FIELD_TIPS, field_tip), "slices" wording in fields.py, per-universe packets-per-second (PPS_WINDOW, arrivals) in assembler.py, 6 new unittest tests, full recorder suite of 106 tests all pass in ~5.7 s.
2026-12-01: R16 done — form.py per ARCHITECTURE 12.2: shared tip column (Tip.TLabel/TipError.TLabel styles, tip_labels, field_tip/capitalize), output file name row and hidden folder_error label, hint_var/error_labels removed, 4 new/updated unittest tests, full recorder suite of 109 tests all pass in ~5.9 s.
2026-12-01: R17 done — status_view.py per ARCHITECTURE 12.3: 6-column table (universe/packets/pps/lost/age/length) with "N.S.U (U{p})" labels and a "P/Sec" column (f"{pps:.0f}"), self.line_label with a <Configure> wraplength bind, log_text with TkDefaultFont/wrap="none"/LOG_COLORS tags, log_stamp ("[HH:MM:SS:mmm]") + log_kind (error/success/normal) + StatusView.messages() (log without stamps), 4 new/updated unittest tests (test_pps_default, test_stamp, test_kind, test_log_colors), full recorder suite of 113 tests all pass in ~5.6 s.
2026-12-01: R18 done — app.py per ARCHITECTURE 12.4: classic tk.Button with BUTTON_COLORS ready/stop/locked (green/red/grey) via _make_button/_paint, indicator dot + state word + BUTTON_STYLE removed, "state: ..." logged once per change (_log_state, initial "stopped" not logged), initial_geometry (1600x950 capped by screen) set via root.geometry, 2 new unittest tests (test_initial_geometry, test_button_colors), 2 indicator tests deleted, full recorder suite of 113 tests all pass in ~5.7 s, 3 runs in a row.
2026-12-01 Review fix (reviewer): form.py — fps_custom entry width=5 (the default 20 made the "Show" input column wider, the tip column was not one line); column 0 minsize from a probe label (Post-processing tip was 2 px left); test_form: added the required test_labels and test_fps_row (+ width 5) and test_tip_column_aligned.
2026-12-02: R19 done — new ui/progress_bar.py per ARCHITECTURE 13.1 (BarView/EMPTY, bar_view, pulse_span, ProgressBar canvas widget with pulse animation), 14 new unittest tests, full recorder suite of 130 tests all pass in ~6.6 s, 3 runs in a row.
2026-12-02: R20 done — status_view.py per ARCHITECTURE 13.2 (ProgressBar instead of ttk.Progressbar via bar_view, state words + "server stopped" line, orange bold ignored-universes line under the status line, saved_name, outcome set in log, clear()), progress_percent deleted, 4 new/updated unittest tests, full recorder suite of 135 tests all pass in ~6.7 s, 3 runs in a row.
2026-12-02: R21 done — app.py per ARCHITECTURE 13.3 (hover colors via <Enter>/<Leave> + _hover, _paint early-return keeps the hover color, POINTER cursor, status_view.clear() on stop_server and dead worker, _poll_once logs before show) and form.py (POINTER cursor on checkboxes, FPS radios and Browse, cleared while locked), 3 new/updated unittest tests, full recorder suite of 138 tests all pass in ~6.9 s, 3 runs in a row.
2026-12-02 Review fix (reviewer): test_form.test_labels expects the Title Case labels from the user's manual rename (commit "Handle Renaming Fileds Titles").
2026-12-07: R22 done — writer.py per ARCHITECTURE 14.1 (ZIP_METHODS/COMPRESSION_METHODS/DEFAULT_COMPRESSION/COMPRESSION_LABELS/MIB, ZIP_LEVEL deleted, finish(compression=...) with raw_bytes, compression_line), 4 new unittest tests, full recorder suite of 142 tests all pass in ~7.6 s.
2026-12-07: R23 done — fields.py (compression DEFAULTS key, validate_form check, RecordConfig.compression), settings.py (compression fallback to default), tips.py (duration_s tip), worker.py (RECORDER_VERSION 0.1.1, compression line after "saved:"), 4 new/updated unittest tests, full recorder suite of 146 tests all pass, 3 runs in a row.
2026-12-07: R24 done — form.py per ARCHITECTURE 14.3 (Sequence (Show) block with renamed labels + Developer Notes row + record_slot, Input Mapping regrouped, server_slot in Network, Output block with compression radios in _compression_radios, TIP_WIDTH 50), 5 new/updated unittest tests, full recorder suite of 151 tests all pass, 2 runs in a row.
2026-12-07: R25 done — app.py per ARCHITECTURE 14.4 (button row deleted; record button packed fill="x" in form.record_slot, server button in form.server_slot; right column holds only the StatusView), 3 new unittest tests, full recorder suite of 154 tests all pass, 3 runs in a row.
2026-12-08: R26 done — new core/patch_csv.py per ARCHITECTURE 15.1 (PatchResult, parse_patch 6 steps never raising, read_patch, patch_summary/patch_tip/patch_log_lines), 13 new unittest tests all pass; other recorder tests (test_fields/test_form/test_app) still fail on the removed Layout.chips_per_universe until R27, as expected.
2026-12-08: R27 done — fields.py per ARCHITECTURE 15.2 (patch_csv DEFAULTS key, is_patch_mode, _layout, per_universe_text; validate_form/parse_form/summary_line take an optional patch, patch mode skips LAYOUT_KEYS checks), writer.py DEFAULT_COMPRESSION "lzma", worker.py RECORDER_VERSION 0.1.2, 5 new + 6 updated unittest tests, full recorder suite of 172 tests all pass in ~8.6 s, 3 runs in a row; fields.py is 306 lines (allowed by the task, target was about 285).
2026-12-08: R28 done — form.py per ARCHITECTURE 15.3 (Patch CSV row with readonly entry + Browse.../Unlink, mapping entries show the CSV values disabled in patch mode, load/reload/unlink patch, on_patch callback), status_view.py warning log colour, tips.py patch_csv tip, 8 new + 2 updated unittest tests, full recorder suite of 180 tests all pass in ~9.4 s, 3 runs in a row; form.py is 491 lines (target was about 475).
2026-12-08: R29 done — app.py per ARCHITECTURE 15.4 (logs the loaded patch via _log_patch/patch_log_lines, logs unlink, re-reads the CSV at Start server and passes the patch to validate_form/parse_form), 5 new unittest tests (PatchAppTests), full recorder suite of 185 tests all pass in ~9.7 s, 3 runs in a row.
2026-12-09: R30 done — new core/mvr_export.py per ARCHITECTURE 16.3 (ChipPoint/MvrResult, make_uuid, absolute_address, chip_points, gdtf_description, scene_xml, mvr_bytes, export_mvr, mvr_log_lines) + csv_rows in patch_csv.py (used by parse_patch step 2), 16 new unittest tests, full recorder suite of 201 tests all pass in ~9.9 s; mvr_export.py is 333 lines (target was about 235, kept readable).
2026-12-09: R31 done — form.py per ARCHITECTURE 16.4 (Export MVR (1.5) button under Browse/Unlink, on_export callback, patch_path property, _apply_export_state in refresh/set_locked), app.py (on_export = export_mvr, public export_mvr with reload + mvr_log_lines), worker.py RECORDER_VERSION 0.1.3, 3 new test_form + 2 new test_app tests, full recorder suite of 206 tests all pass in ~10 s, 3 runs in a row; form.py is 531 lines (target was about 525).
2026-12-09 Review fix (reviewer): mvr_export.mvr_bytes writes zip entries with a fixed date_time (ZIP_DATE_TIME, _zip_entry), so the same CSV gives the same bytes and test_mvr_zip/test_export_ok cannot fail across a second boundary; new test_zip_date_time; ARCHITECTURE 16.1 updated.
2026-12-09: R32 done — patch_csv.py per ARCHITECTURE 16.5 (ChipPoint/XYZ_COLUMNS/chip_points(rows) moved here, PatchResult.points/mvr_errors/mvr_error_count, parse_patch step 7, patch_log_lines MVR warnings), mvr_export.py (export_mvr takes the loaded PatchResult, MvrResult.replaced, mvr_target/mvr_file_text/mvr_status), fields.py (mvr_dir DEFAULTS key), app.py (export_mvr from self.form.patch), 15 new + 4 updated unittest tests, full recorder suite of 215 tests all pass in ~10.3 s; mvr_export.py is 324 lines and patch_csv.py 290 lines (target was about 235, kept readable).
2026-12-09: R33 done — form.py per ARCHITECTURE 16.6 (new MVR block after Input Mapping: MVR Folder entry + Browse..., MVR File label, Export MVR button with mvr_tip status via mvr_file_text/mvr_status/TIP_STYLES, dialog-free _export_mvr via mvr_target, _mvr_browse_button locked in set_locked, MVR_FILETYPES deleted), 4 new + 1 updated test_form tests (test_export_dialog deleted), full recorder suite of 217 tests all pass in ~10.7 s, 3 runs in a row; form.py is 568 lines (target was about 550).
2026-12-09 Review fix (reviewer): mvr_export.py no longer imports the unused MAX_PATCH_ERRORS (left over after R32 moved the X/Y/Z check to patch_csv); ARCHITECTURE 16.5 updated.
2026-12-09: R34 done — mvr_export.py per ARCHITECTURE 16.7 (mvr_target/mvr_file_text take only csv_path, .mvr always next to the patch CSV, short ".../<folder>/<name>.mvr" text), fields.py (mvr_dir DEFAULTS key deleted), form.py (MVR block is now two rows: "Path" + short path + Export MVR in column 2, mvr_tip row 1 columnspan 2; mvr_dir entry, _mvr_browse_button and _browse_mvr deleted), 2 new + 4 updated tests, full recorder suite of 216 tests all pass in ~10.7 s, 3 runs in a row; form.py is 551 lines.
2026-12-12: R35 done — assembler.py per ARCHITECTURE 17.1 (SEQ_* constants, SourceTrack with mode()/lost(), per-source sequence counting in _count_sequence, sequence_mode(), UniverseStatus.lost int|None, reset keeps mode), 8 new TestSequenceModes tests + updated test_status, full recorder suite of 224 tests all pass in ~11 s.
2026-12-12: R36 done — worker.py per ARCHITECTURE 17.2 (RECORDER_VERSION 0.1.4, WorkerStatus.seq_mode, _receive passes addr[0] to on_packet, _publish_status/_save pass sequence_mode), writer.py (finish seq_mode param -> build_debug), 2 new tests + updated Sender/test_version/test_title/test_duration_recording/test_finish, full recorder suite of 226 tests all pass in ~12 s, 3 runs in a row.
2026-12-12: R37 done — status_view.py per ARCHITECTURE 17.3 (LOST_NOTES, universe_row Lost cell "-" when u.lost is None, new lost_text with seq-mode note, status_line uses lost_text), 2 new tests (test_lost_not_countable, test_lost_modes), full recorder suite of 228 tests all pass in ~12 s, 3 runs in a row.
2026-12-12: R38 done — session.py per ARCHITECTURE 17.4 (idle_text, start_on_change: idle frames dropped until the first changed frame, _arm wait-off gate on self.changed), fields.py (start_on_change DEFAULTS/BOOL_KEYS/RecordConfig/parse_form, default on), worker.py (6th arg, "record armed (...)" + idle line, "recording started" on arm), form.py (Network "Start on first DMX change" checkbox, server_slot row 4), 5 new test_session + 1 new test_form tests + updated test_fields/test_worker, full recorder suite of 234 tests all pass in ~12 s, 3 runs in a row.
