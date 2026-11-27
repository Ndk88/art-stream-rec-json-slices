# T01 — Art-Net protocol module

## Goal
Implement packet constants, dataclasses, parsing and building as specified in
`docs/ARCHITECTURE.md` sections 3 and 4.1. No sockets, no printing.

## Files
- create `artnet/__init__.py` (empty)
- create `artnet/protocol.py`
- create `tests/__init__.py` (empty)
- create `tests/test_protocol.py`
- update `docs/progress.md`

## Implement in artnet/protocol.py
Exactly the names from ARCHITECTURE.md 4.1:
`ARTNET_ID, ARTNET_PORT, PROTOCOL_VERSION, OP_POLL, OP_POLL_REPLY, OP_DMX, OP_NZS,
OP_SYNC, OPCODE_NAMES, MAX_DMX_LENGTH, CHANNELS_PER_CHIP, ArtNetParseError,
ArtNetPacket, ArtDmxPacket, parse_packet, build_artdmx, get_chip`.

Hints:
- OpCode: `struct.unpack_from("<H", raw, 8)`.
- ArtDmx header after OpCode: `struct.unpack_from(">HBBBBH", raw, 10)`
  -> (protver, sequence, physical, sub_uni, net, length).
- `ArtDmxPacket.name`: `"ArtDmx"` if opcode == OP_DMX else `"ArtNzs"`.
- `port_address`, `universe_label`, `name` are `@property` methods.

## Tests (tests/test_protocol.py) — all required
1. build -> parse round trip: port_address 0, 1, 255, 256, 32767; data of length 1, 416, 512.
2. Byte check: `build_artdmx(0, b"\x01\x02", sequence=5)` equals exactly
   `b"Art-Net\x00" + b"\x00\x50" + b"\x00\x0e" + b"\x05\x00" + b"\x00\x00" + b"\x00\x02" + b"\x01\x02"`.
3. universe_label: port_address 0 -> "0.0.0"; 0x0123 -> "1.2.3"; 32767 -> "127.15.15".
4. Each validation error from ARCHITECTURE.md 3.3 raises ArtNetParseError with the exact message.
5. Extra trailing bytes are ignored (`data` length == Length field).
6. ArtNzs packet (opcode bytes `00 51`) parses with name "ArtNzs".
7. ArtPoll / ArtSync / unknown opcode (0x9999) -> ArtNetPacket with correct name ("Unknown" for 0x9999).
8. Net high bit is masked: Net byte 0xFF -> `net == 0x7F`.
9. get_chip: data `bytes(range(8))` -> chip 0 = (0,1,2,3), chip 1 = (4,5,6,7), chip 2 = None;
   data of 6 bytes -> chip 1 = None.
10. build_artdmx raises ValueError for port_address 32768, empty data, 513 bytes, sequence 256.

## Acceptance
- `python -m unittest discover -s tests -v` passes, finishes in < 2 s.
- No imports outside the standard library.
- `docs/progress.md`: T01 = done, one note line.
