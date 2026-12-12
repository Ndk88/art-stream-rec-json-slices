"""Tests for common.format (task C01)."""

import unittest

from common.format import (
    DEBUG_KEYS,
    MAP_SRC_MANUAL,
    META_KEYS,
    SEQ_MODE_KEY,
    SEQ_MODES,
    Layout,
    PartInfo,
    ShowInfo,
    UniverseSlice,
    build_debug,
    build_meta,
    decode_part,
    dumps_compact,
    encode_part,
    layout_from_struct,
    make_layout,
    max_chips_per_universe,
    part_file_name,
    plan_parts,
    sanitize_name,
    zip_base_name,
    MAX_SHOW_NAME_LENGTH,
)


class TestFormat(unittest.TestCase):
    def test_max_chips_per_universe(self) -> None:
        for sc, expected in ((1, 128), (2, 127), (5, 127), (9, 126), (509, 1)):
            with self.subTest(start_channel=sc):
                self.assertEqual(max_chips_per_universe(sc), expected)

    def test_make_layout_slices(self) -> None:
        layout = make_layout(300, 0, 1, 0)
        self.assertEqual(layout.chips, 300)
        self.assertEqual(layout.universes, 3)
        self.assertEqual(layout.stride, 1200)
        self.assertEqual(
            layout.universe_slices(),
            [
                UniverseSlice(0, 0, 128, 0),
                UniverseSlice(1, 128, 128, 0),
                UniverseSlice(2, 256, 44, 0),
            ],
        )
        self.assertEqual(layout.universe_slices()[-1].byte_count, 176)

    def test_make_layout_single_universe(self) -> None:
        layout = make_layout(104, 0, 1, 0)
        self.assertEqual(layout.universes, 1)
        self.assertEqual(layout.stride, 416)

    def test_make_layout_partial_universes(self) -> None:
        layout = make_layout(10, 5, 9, 4)
        self.assertEqual(layout.universes, 3)
        self.assertEqual(layout.universe_slices()[-1], UniverseSlice(7, 8, 2, 8))

    def test_make_layout_value_errors(self) -> None:
        bad = [
            (0, 0, 1, 0),
            (1, 0, 0, 0),
            (1, 0, 510, 0),
            (1, -1, 1, 0),
            (1, 32768, 1, 0),
            (1, 0, 1, 129),
            (1, 0, 2, 128),
            (1, 0, 1, -1),
            (300, 32766, 1, 0),
        ]
        for args in bad:
            with self.subTest(args=args):
                with self.assertRaises(ValueError):
                    make_layout(*args)
        self.assertIsInstance(make_layout(256, 32766, 1, 0), Layout)

    def test_layout_from_struct(self) -> None:
        layout = layout_from_struct([(1, 1, 101), (2, 1, 82), (5, 9, 3)], "p.csv", "ab")
        self.assertEqual(
            layout.universe_slices(),
            [
                UniverseSlice(1, 0, 101, 0),
                UniverseSlice(2, 101, 82, 0),
                UniverseSlice(5, 183, 3, 8),
            ],
        )
        self.assertEqual(layout.chips, 186)
        self.assertEqual(layout.universes, 3)
        self.assertEqual(layout.stride, 744)
        self.assertEqual(layout.source, "p.csv")
        self.assertEqual(layout.source_sha, "ab")
        manual = layout_from_struct([(0, 1, 128)])
        self.assertEqual(manual.source, MAP_SRC_MANUAL)
        self.assertEqual(manual.source_sha, MAP_SRC_MANUAL)

    def test_layout_from_struct_errors(self) -> None:
        bad = [
            [],
            [(-1, 1, 1)],
            [(32768, 1, 1)],
            [(1, 1, 1), (1, 1, 1)],
            [(2, 1, 1), (1, 1, 1)],
            [(0, 0, 1)],
            [(0, 510, 1)],
            [(0, 1, 0)],
            [(0, 1, 129)],
            [(0, 2, 128)],
        ]
        for struct in bad:
            with self.subTest(struct=struct):
                with self.assertRaises(ValueError):
                    layout_from_struct(struct)
        self.assertIsInstance(layout_from_struct([(0, 509, 1)]), Layout)
        self.assertIsInstance(layout_from_struct([(32767, 1, 128)]), Layout)

    def test_make_layout_is_manual(self) -> None:
        layout = make_layout(300, 0, 1, 0)
        self.assertEqual(layout.source, MAP_SRC_MANUAL)
        self.assertEqual(layout.source_sha, MAP_SRC_MANUAL)
        self.assertEqual(
            layout,
            layout_from_struct([(0, 1, 128), (1, 1, 128), (2, 1, 44)]),
        )

    def test_part_file_name(self) -> None:
        self.assertEqual(part_file_name(0), "seq_slice_0000.json")
        self.assertEqual(part_file_name(9999), "seq_slice_9999.json")
        for index in (-1, 10000):
            with self.subTest(index=index):
                with self.assertRaises(ValueError):
                    part_file_name(index)

    def test_plan_parts(self) -> None:
        self.assertEqual(
            plan_parts(9000, 3600),
            [
                PartInfo("seq_slice_0000.json", 1, 3600),
                PartInfo("seq_slice_0001.json", 3601, 3600),
                PartInfo("seq_slice_0002.json", 7201, 1800),
            ],
        )
        self.assertEqual(plan_parts(3600, 3600), [PartInfo("seq_slice_0000.json", 1, 3600)])
        self.assertEqual(plan_parts(1, 3600), [PartInfo("seq_slice_0000.json", 1, 1)])
        with self.assertRaises(ValueError):
            plan_parts(0, 10)

    def test_build_meta(self) -> None:
        info = ShowInfo(
            "Crystal Links Model 1", "crystal_links_model_1_chip", "Random Loop", 2
        )
        meta = build_meta(
            info,
            make_layout(104, 0, 1, 0),
            60,
            plan_parts(360, 3600),
            "3f2a1b4c-9d0e-4f61-8a2b-0c1d2e3f4a5b",
            "2026-11-30T14:32:10+03:00",
            "0.1.0",
        )
        self.assertEqual(tuple(meta), META_KEYS)
        self.assertEqual(meta["seq_d"], "6.000")
        self.assertEqual(meta["seq_f"], "360")
        self.assertEqual(meta["seq_f_s"], "416")
        self.assertEqual(meta["seq_v"], "2")
        self.assertEqual(
            meta["parts"], [{"file": "seq_slice_0000.json", "first_f": "1", "frames": "360"}]
        )

    def test_build_meta_fps_and_parts(self) -> None:
        info = ShowInfo(
            "Crystal Links Model 1", "crystal_links_model_1_chip", "Random Loop", 2
        )
        layout = make_layout(104, 0, 1, 0)
        meta = build_meta(
            info,
            layout,
            44,
            plan_parts(100, 44),
            "3f2a1b4c-9d0e-4f61-8a2b-0c1d2e3f4a5b",
            "2026-11-30T14:32:10+03:00",
            "0.1.0",
        )
        self.assertEqual(meta["seq_d"], "2.273")
        self.assertEqual(len(meta["parts"]), 3)
        for fps in (0, 61):
            with self.subTest(fps=fps):
                with self.assertRaises(ValueError):
                    build_meta(
                        info, layout, fps, plan_parts(10, 10),
                        "id", "2026-11-30T14:32:10+03:00", "0.1.0",
                    )
        with self.assertRaises(ValueError):
            build_meta(
                info, layout, 60, [], "id", "2026-11-30T14:32:10+03:00", "0.1.0"
            )

    def test_build_meta_map(self) -> None:
        info = ShowInfo(
            "Crystal Links Model 1", "crystal_links_model_1_chip", "Random Loop", 2
        )
        layout = layout_from_struct([(1, 1, 101), (2, 1, 82)], "p.csv", "f" * 64)
        meta = build_meta(
            info, layout, 60, plan_parts(10, 10),
            "3f2a1b4c-9d0e-4f61-8a2b-0c1d2e3f4a5b",
            "2026-11-30T14:32:10+03:00", "0.1.0",
        )
        self.assertEqual(meta["fr_v"], "2")
        self.assertEqual(meta["chips_c"], "183")
        self.assertEqual(meta["seq_f_s"], "732")
        self.assertEqual(meta["map_c_p_c"], "4")
        self.assertEqual(meta["map_u_c"], "2")
        self.assertEqual(meta["map_src"], "p.csv")
        self.assertEqual(meta["map_src_sha"], "f" * 64)
        self.assertEqual(
            meta["map_struct"],
            [
                {"u": "1", "c": "1", "n": "101", "f": "0"},
                {"u": "2", "c": "1", "n": "82", "f": "101"},
            ],
        )
        manual = build_meta(
            info, make_layout(300, 0, 1, 0), 60, plan_parts(10, 10),
            "3f2a1b4c-9d0e-4f61-8a2b-0c1d2e3f4a5b",
            "2026-11-30T14:32:10+03:00", "0.1.0",
        )
        self.assertEqual(manual["map_src"], MAP_SRC_MANUAL)
        self.assertEqual(manual["map_src_sha"], MAP_SRC_MANUAL)
        self.assertEqual(
            manual["map_struct"][2], {"u": "2", "c": "1", "n": "44", "f": "256"}
        )
        for key in ("map_s_u", "map_s_c", "map_c_p_u"):
            self.assertNotIn(key, meta)

    def test_build_debug(self) -> None:
        debug = build_debug({"missing_frames": 7, "lost_packets": 2}, "notes")
        self.assertEqual(tuple(debug), DEBUG_KEYS)
        self.assertEqual(debug["missing_frames"], "7")
        self.assertEqual(debug["late_frames"], "0")
        self.assertEqual(debug["developer_notes"], "notes")
        for counters in ({"nope": 1}, {"developer_notes": 1}):
            with self.subTest(counters=counters):
                with self.assertRaises(ValueError):
                    build_debug(counters, "notes")

    def test_build_debug_seq_mode(self) -> None:
        self.assertNotIn(SEQ_MODE_KEY, build_debug({}, ""))
        for mode in SEQ_MODES:
            with self.subTest(mode=mode):
                debug = build_debug({"lost_packets": 3}, "", mode)
                self.assertEqual(tuple(debug), DEBUG_KEYS + (SEQ_MODE_KEY,))
                self.assertEqual(debug["seq_mode"], mode)
                self.assertEqual(debug["lost_packets"], "3")
        with self.assertRaises(ValueError):
            build_debug({}, "", "nope")

    def test_encode_part(self) -> None:
        a = bytes([1, 2, 3, 4])
        b = bytes([5, 6, 7, 8])
        self.assertEqual(
            encode_part([a, a, a, b, b, a], 4),
            {"seq": [
                {"d": [1, 2, 3, 4]}, {}, {}, {"d": [5, 6, 7, 8]}, {}, {"d": [1, 2, 3, 4]},
            ]},
        )
        self.assertEqual(encode_part([a], 4), {"seq": [{"d": [1, 2, 3, 4]}]})
        with self.assertRaises(ValueError):
            encode_part([], 4)
        with self.assertRaises(ValueError):
            encode_part([a[:3]], 4)

    def test_round_trip(self) -> None:
        frames = [bytes([i % 3] * 8) for i in range(10)] + [bytes(8)] * 5
        self.assertEqual(decode_part(encode_part(frames, 8)), frames)

    def test_dumps_compact(self) -> None:
        self.assertEqual(
            dumps_compact({"seq": [{"d": [1, 2]}, {}]}), b'{"seq":[{"d":[1,2]},{}]}'
        )
        self.assertEqual(dumps_compact({"n": "Тест"}), '{"n":"Тест"}'.encode("utf-8"))

    def test_sanitize_name(self) -> None:
        cases = [
            ("Random Colored Loop", "Random_Colored_Loop"),
            ("  a--b  ", "a--b"),
            ("Тест", "show"),
            ("", "show"),
            ("a//b..c", "a_b_c"),
            ("_-x-_", "x"),
            ("x" * 50, "x" * 40),
            ("a" * 39 + " b", "a" * 39),
        ]
        for text, expected in cases:
            with self.subTest(text=text):
                self.assertEqual(sanitize_name(text), expected)

    def test_zip_base_name(self) -> None:
        self.assertEqual(
            zip_base_name("Crystal Links Model 1", "Random Colored Loop", 2),
            "Crystal_Links_Model_1_Random_Colored_Loop_v2",
        )
        self.assertEqual(zip_base_name("", "Тест", 1), "show_show_v1")

    def test_sanitize_max_length(self) -> None:
        self.assertEqual(sanitize_name("x" * 120, 100), "x" * 100)
        self.assertEqual(sanitize_name("x" * 120), "x" * 40)
        longest = zip_base_name("a" * 50, "b" * 50, 9999)
        self.assertEqual(len(longest), 87)
        self.assertEqual(sanitize_name(longest, MAX_SHOW_NAME_LENGTH), longest)


if __name__ == "__main__":
    unittest.main()