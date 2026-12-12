"""Tests for common.validate (tasks C02, C04)."""

import copy
import json
import unittest
from collections.abc import Callable

from common.format import (
    ShowInfo,
    build_debug,
    build_meta,
    encode_part,
    layout_from_struct,
    make_layout,
    plan_parts,
)
from common.validate import MAX_ERRORS, validate_meta, validate_part, validate_zip_listing


def good_doc() -> dict:
    info = ShowInfo("Inst", "tag", "Show", 1)
    meta = build_meta(info, make_layout(300, 0, 1, 0), 60, plan_parts(9000, 3600),
                      "3f2a1b4c-9d0e-4f61-8a2b-0c1d2e3f4a5b", "2026-11-30T14:32:10+03:00", "0.1.0")
    return {"meta": meta, "debug": build_debug({}, "")}


def part_fixture() -> dict:
    a = bytes([1, 2, 3, 4] * 2)
    b = bytes([255] * 8)
    return encode_part([a, a, b, b, a], 8)


class TestValidateMeta(unittest.TestCase):
    def test_validate_meta_good(self) -> None:
        self.assertEqual(validate_meta(good_doc()), [])
        self.assertEqual(validate_meta(json.loads(json.dumps(good_doc()))), [])

    def test_validate_meta_shape(self) -> None:
        for doc in (None, [], {"meta": {}}, {"debug": {}}, {"meta": [], "debug": {}}):
            with self.subTest(doc=doc):
                self.assertEqual(
                    validate_meta(doc),
                    ["meta.json: must be an object with 'meta' and 'debug' objects"],
                )

    def test_validate_meta_keys_and_types(self) -> None:
        doc = good_doc()
        del doc["meta"]["seq_fps"]
        doc["meta"]["chips_c"] = 300
        del doc["debug"]["lost_packets"]
        self.assertEqual(
            validate_meta(doc),
            [
                "meta: 'chips_c' must be a string",
                "meta: missing key 'seq_fps'",
                "debug: missing key 'lost_packets'",
            ],
        )

    def test_validate_meta_single_changes(self) -> None:
        cases = (
            ("fl_f", "zip", "meta: fl_f must be 'json'"),
            ("fr_v", "1", "meta: fr_v must be '2'"),
            ("seq_v", "1.0", "meta: 'seq_v' is not an integer"),
            ("chips_c", "0300", "meta: 'chips_c' is not an integer"),
            ("seq_fps", " 60", "meta: 'seq_fps' is not an integer"),
            ("seq_fps", "61", "meta: seq_fps must be in 1..60"),
            ("map_c_p_c", "3", "meta: map_c_p_c must be 4"),
            ("seq_f_s", "1204", "meta: seq_f_s must equal chips_c * 4"),
            ("map_u_c", "0", "meta: map_u_c must be >= 1"),
            ("map_u_c", "2", "meta: map_struct has 3 universes, map_u_c is 2"),
            ("map_src", "", "meta: map_src must not be empty"),
            ("map_src_sha", "abc", "meta: map_src_sha must be 'manual' when map_src is 'manual'"),
            ("map_src", "x.csv", "meta: map_src_sha must be 64 lowercase hex characters"),
            ("seq_d", "150.0", "meta: seq_d must equal seq_f / seq_fps with 3 decimals"),
            ("seq_f", "9001", "meta: seq_d must equal seq_f / seq_fps with 3 decimals"),
        )
        for key, value, message in cases:
            with self.subTest(key=key, value=value):
                doc = good_doc()
                doc["meta"][key] = value
                self.assertIn(message, validate_meta(doc))

    def test_validate_meta_missing_parts(self) -> None:
        doc = good_doc()
        del doc["meta"]["parts"]
        self.assertEqual(validate_meta(doc), ["meta: missing key 'parts'"])

    def test_validate_meta_map_source(self) -> None:
        doc = good_doc()
        doc["meta"]["map_src"] = "x.csv"
        doc["meta"]["map_src_sha"] = "a" * 64
        self.assertEqual(validate_meta(doc), [])
        doc = good_doc()
        doc["meta"]["map_src"] = "x.csv"
        doc["meta"]["map_src_sha"] = "A" * 64
        self.assertEqual(
            validate_meta(doc), ["meta: map_src_sha must be 64 lowercase hex characters"]
        )
        doc = good_doc()
        doc["meta"]["map_src"] = 5
        self.assertEqual(validate_meta(doc), ["meta: 'map_src' must be a string"])

    def test_validate_meta_struct(self) -> None:
        def with_meta(mutate: Callable[[dict[str, object]], None]) -> list[str]:
            doc = good_doc()
            mutate(doc["meta"])
            return validate_meta(doc)

        cases = (
            (lambda m: m.__setitem__("map_struct", []),
             ["meta: 'map_struct' must be a non-empty list"]),
            (lambda m: m.__setitem__("map_struct", "x"),
             ["meta: 'map_struct' must be a non-empty list"]),
            (lambda m: m["map_struct"][0].__setitem__("u", 0),
             ["meta: map_struct 0 must have string keys u, c, n, f"]),
            (lambda m: m["map_struct"][0].__setitem__("x", "1"),
             ["meta: map_struct 0 must have string keys u, c, n, f"]),
            (lambda m: m["map_struct"][0].__setitem__("u", "32768"),
             ["meta: map_struct 0 u must be in 0..32767"]),
            (lambda m: m["map_struct"][1].__setitem__("u", "0"),
             ["meta: map_struct 1 u must be greater than 0"]),
            (lambda m: m["map_struct"][0].__setitem__("c", "510"),
             ["meta: map_struct 0 c must be in 1..509"]),
            (lambda m: m["map_struct"][0].__setitem__("n", "129"),
             ["meta: map_struct 0 n must be in 1..128"]),
            (lambda m: m["map_struct"][0].__setitem__("c", "2"),
             ["meta: map_struct 0 n must be in 1..127"]),
            (lambda m: m["map_struct"][1].__setitem__("f", "127"),
             ["meta: map_struct 1 f must be 128"]),
            (lambda m: m["map_struct"].pop(2),
             ["meta: map_struct has 2 universes, map_u_c is 3"]),
            (lambda m: m["map_struct"][2].__setitem__("n", "45"),
             ["meta: map_struct covers 301 chips, chips_c is 300"]),
        )
        for mutate, expected in cases:
            with self.subTest(expected=expected):
                self.assertEqual(with_meta(mutate), expected)
        doc = good_doc()
        del doc["meta"]["map_struct"]
        self.assertEqual(validate_meta(doc), ["meta: missing key 'map_struct'"])

    def test_validate_meta_patch_layout(self) -> None:
        info = ShowInfo("Inst", "tag", "Show", 1)
        layout = layout_from_struct([(1, 1, 101), (2, 1, 82), (5, 9, 3)], "p.csv", "0" * 64)
        meta = build_meta(info, layout, 60, plan_parts(9000, 3600),
                          "3f2a1b4c-9d0e-4f61-8a2b-0c1d2e3f4a5b", "2026-11-30T14:32:10+03:00", "0.1.0")
        doc = {"meta": meta, "debug": build_debug({}, "")}
        self.assertEqual(validate_meta(doc), [])
        self.assertEqual(validate_meta(json.loads(json.dumps(doc))), [])

    def test_validate_meta_seq_mode(self) -> None:
        for mode in ("universe", "shared", "mixed", "off"):
            with self.subTest(mode=mode):
                doc = good_doc()
                doc["debug"]["seq_mode"] = mode
                self.assertEqual(validate_meta(doc), [])
        for bad in ("", "Shared", 1):
            with self.subTest(bad=bad):
                doc = good_doc()
                doc["debug"]["seq_mode"] = bad
                self.assertEqual(
                    validate_meta(doc),
                    ["debug: seq_mode must be one of universe, shared, mixed, off"],
                )

    def test_validate_meta_parts(self) -> None:
        cases = (
            ([], "meta: 'parts' must be a non-empty list"),
            (
                [{"file": "seq_slice_0000.json", "first_f": 1, "frames": "9000"}],
                "meta: part 0 must have string keys file, first_f, frames",
            ),
            (
                [{"file": "seq_slice_0001.json", "first_f": "1", "frames": "9000"}],
                "meta: part 0 file must be 'seq_slice_0000.json'",
            ),
            (
                [
                    {"file": "seq_slice_0000.json", "first_f": "1", "frames": "3600"},
                    {"file": "seq_slice_0001.json", "first_f": "3602", "frames": "5400"},
                ],
                "meta: part 1 first_f must be 3601",
            ),
            (
                [{"file": "seq_slice_0000.json", "first_f": "1", "frames": "0"}],
                "meta: part 0 frames must be >= 1",
            ),
            (
                [{"file": "seq_slice_0000.json", "first_f": "1", "frames": "8999"}],
                "meta: parts cover 8999 frames, seq_f is 9000",
            ),
        )
        for parts, message in cases:
            with self.subTest(parts=parts):
                doc = good_doc()
                doc["meta"]["parts"] = parts
                self.assertEqual(validate_meta(doc), [message])


class TestValidatePart(unittest.TestCase):
    def test_validate_part_good(self) -> None:
        doc = part_fixture()
        self.assertEqual(validate_part(doc, "seq_slice_0000.json", 8, 5), [])
        self.assertEqual(
            validate_part(json.loads(json.dumps(doc)), "seq_slice_0000.json", 8, 5), []
        )

    def test_validate_part_shape(self) -> None:
        for doc in (None, {"seq": {}}, {"seq": [], "x": 1}, {"d": []}):
            with self.subTest(doc=doc):
                self.assertEqual(
                    validate_part(doc, "seq_slice_0000.json", 8, 5),
                    ["seq_slice_0000.json: must be an object with only a 'seq' list"],
                )
        self.assertEqual(
            validate_part(part_fixture(), "seq_slice_0000.json", 8, 6),
            ["seq_slice_0000.json: has 5 frames, expected 6"],
        )

    def test_validate_part_frame_errors(self) -> None:
        bad_first = "seq_slice_0000.json: frame 1: first frame must be full"
        bad_shape = "seq_slice_0000.json: frame 2: must be {} or an object with only a 'd' list"
        cases = (
            (0, {}, [bad_first]),
            (1, {"d": [1] * 8, "f": "2"}, [bad_shape]),
            (1, {"d": "AAAA"}, [bad_shape]),
            (
                2,
                {"d": [1] * 7},
                ["seq_slice_0000.json: frame 3: d has 7 values, expected 8"],
            ),
            (
                3,
                {"d": [1] * 7 + [256]},
                ["seq_slice_0000.json: frame 4: values must be integers 0..255"],
            ),
            (
                4,
                {"d": [1] * 7 + [-1]},
                ["seq_slice_0000.json: frame 5: values must be integers 0..255"],
            ),
            (
                4,
                {"d": [1] * 7 + [0.5]},
                ["seq_slice_0000.json: frame 5: values must be integers 0..255"],
            ),
            (
                4,
                {"d": [1] * 7 + ["1"]},
                ["seq_slice_0000.json: frame 5: values must be integers 0..255"],
            ),
        )
        for index, element, expected in cases:
            with self.subTest(index=index, element=element):
                doc = copy.deepcopy(part_fixture())
                doc["seq"][index] = element
                self.assertEqual(validate_part(doc, "seq_slice_0000.json", 8, 5), expected)

    def test_validate_part_error_cap(self) -> None:
        doc = {"seq": [{"d": [1] * 8}] + [{"d": [1]}] * 30}
        errors = validate_part(doc, "p", 8, 31)
        self.assertEqual(len(errors), MAX_ERRORS + 1)
        self.assertEqual(errors[-1], "p: too many errors, stopped")


class TestValidateZipListing(unittest.TestCase):
    def test_validate_zip_listing_good(self) -> None:
        self.assertEqual(
            validate_zip_listing([("meta.json", 10), ("seq_slice_0000.json", 100)], 10, 1000), []
        )

    def test_validate_zip_listing_errors(self) -> None:
        cases = (
            (([("seq_slice_0000.json", 1)], 10, 100), ["zip: missing meta.json"]),
            (([("meta.json", 1)], 10, 100), ["zip: no part files"]),
            (
                ([("meta.json", 1), ("seq_slice_0000.json", 1), ("../x.json", 1)], 10, 100),
                ["zip: unexpected entry '../x.json'"],
            ),
            (
                ([("meta.json", 1), ("shows/seq_slice_0000.json", 1)], 10, 100),
                ["zip: unexpected entry 'shows/seq_slice_0000.json'", "zip: no part files"],
            ),
            (
                ([("meta.json", 1), ("seq_slice_0000.json", 1), ("seq_slice_0000.json", 1)], 10, 100),
                ["zip: duplicate entry names"],
            ),
            (
                ([("meta.json", 1), ("seq_1.json", 1), ("seq_slice_0000.json", 1)], 10, 100),
                ["zip: unexpected entry 'seq_1.json'"],
            ),
            (
                ([("meta.json", 60), ("seq_slice_0000.json", 50)], 10, 100),
                ["zip: uncompressed size 110 exceeds limit 100"],
            ),
            (
                (
                    [("meta.json", 1)] + [(f"seq_slice_{i:04d}.json", 1) for i in range(10)],
                    10,
                    100,
                ),
                ["zip: 11 entries, limit is 10"],
            ),
        )
        for args, expected in cases:
            with self.subTest(args=args):
                self.assertEqual(validate_zip_listing(*args), expected)


if __name__ == "__main__":
    unittest.main()