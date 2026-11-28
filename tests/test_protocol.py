"""Exercise the compiled production protocol helpers against Touch8 wire data.

GINF and UDCL offsets come from touch8/main/include/dfr_mcu_reference.h.
The frame footer checks follow touch8/main/usb_dfr.c's find_footer().
Run: python tests/test_protocol.py path/to/protocol-tests.dll
"""
import ctypes as ct
from pathlib import Path
import struct
import sys
import unittest

LIB = ct.CDLL(str(Path(sys.argv.pop(1)).resolve()))
LIB.DfrFrameRequestSize.argtypes = [ct.c_size_t]
LIB.DfrFrameRequestSize.restype = ct.c_size_t
LIB.DfrBuildGenericRequest.argtypes = [ct.c_void_p, ct.c_uint32]
LIB.DfrBuildGenericRequest.restype = None
LIB.DfrBuildFrameRequest.argtypes = [
    ct.c_void_p, ct.c_size_t, ct.c_uint64,
    ct.c_uint16, ct.c_uint16, ct.c_uint16, ct.c_uint16,
    ct.c_void_p, ct.c_size_t,
]
LIB.DfrBuildFrameRequest.restype = ct.c_int
LIB.DfrValidateInformation.argtypes = [ct.c_void_p, ct.c_size_t]
LIB.DfrValidateInformation.restype = ct.c_int
LIB.DfrValidateFrameAcknowledgement.argtypes = [
    ct.c_void_p, ct.c_size_t, ct.c_uint64,
]
LIB.DfrValidateFrameAcknowledgement.restype = ct.c_int

# Captured 65-byte response, independent of the C structure definitions.
GINF = bytes.fromhex("""
02 00 12 01 00 00 00 00 00 00 00 00 31 00 00 00
46 4e 49 47 00 00 00 00 00 00 00 00 31 00 00 00
7a 08 00 00 3c 00 00 00 18 6e 19 00 00 00 00 00
00 00 00 00 00 41 42 47 52 d7 a3 08 41 fc a9 71 3e
""")


def validate_ginf(data):
    return bool(LIB.DfrValidateInformation(ct.create_string_buffer(data), len(data)))


def udcl(frame_id):
    response = bytearray(40)
    struct.pack_into("<I", response, 0, 0x01120002)
    struct.pack_into("<I", response, 12, 24)
    struct.pack_into("<II", response, 16, 0x5544434C, frame_id & 0xFFFFFFFF)
    struct.pack_into("<IQ", response, 28, 24, frame_id)
    return response


def validate_udcl(data, frame_id):
    return bool(LIB.DfrValidateFrameAcknowledgement(
        ct.create_string_buffer(bytes(data)), len(data), frame_id))


class ProtocolTests(unittest.TestCase):
    def test_initialization_commands_use_firmware_keys(self):
        # GINF / REDY / CLRD in the firmware command dispatch.
        for key in [0x47494E46, 0x52454459, 0x434C5244]:
            request = ct.create_string_buffer(32)
            LIB.DfrBuildGenericRequest(request, key)
            self.assertEqual(request.raw, struct.pack(
                "<8I", 0x15120002, 0, 0, 16, key, 0, 0, 16))

    def test_captured_ginf_and_legacy_header(self):
        self.assertEqual(len(GINF), 65)
        self.assertTrue(validate_ginf(GINF))
        legacy = struct.pack("<I", 0x01140000) + GINF[4:]
        self.assertTrue(validate_ginf(legacy))

    def test_ginf_rejects_short_and_oversized_responses(self):
        for length in range(65):
            self.assertFalse(validate_ginf(GINF[:length]), length)
        self.assertFalse(validate_ginf(GINF + b"\0"))

    def test_ginf_rejects_invalid_device_information(self):
        for offset, fmt, value in [
            (0, "<I", 0), (12, "<I", 48), (16, "<I", 0x5544434C),
            (28, "<I", 48), (32, "<I", 0), (32, "<I", 65536),
            (36, "<I", 0), (40, "<B", 32), (41, "<I", 1),
            (53, "<I", 0),
        ]:
            with self.subTest(offset=offset, value=value):
                data = bytearray(GINF)
                struct.pack_into(fmt, data, offset, value)
                self.assertFalse(validate_ginf(bytes(data)))

    def test_acknowledgement_preserves_all_frame_id_bits(self):
        for frame_id in [0, 1, 255, 256, 0x123456789ABCDEF0, 2**64 - 1]:
            self.assertTrue(validate_udcl(udcl(frame_id), frame_id))
            self.assertFalse(validate_udcl(udcl(frame_id), frame_id ^ (1 << 40)))

    def test_acknowledgement_rejects_wrong_tag_header_and_lengths(self):
        data = udcl(42)
        for length in range(40):
            self.assertFalse(validate_udcl(data[:length], 42), length)
        self.assertFalse(validate_udcl(data + b"\0", 42))
        for offset in [0, 12, 16, 28]:
            broken = bytearray(data)
            struct.pack_into("<I", broken, offset, 0)
            self.assertFalse(validate_udcl(broken, 42), offset)

    def test_frame_round_trips_through_firmware_layout(self):
        for width, height in [(1, 1), (2, 3), (2170, 60)]:
            with self.subTest(width=width, height=height):
                pixels = bytes((i % 251 for i in range(width * height * 3)))
                size = LIB.DfrFrameRequestSize(len(pixels))
                buffer = ct.create_string_buffer(size)
                pixel_buffer = ct.create_string_buffer(pixels)
                frame_id = 0x123456789ABCDEF0
                self.assertEqual(LIB.DfrBuildFrameRequest(
                    buffer, size, frame_id, 0, 0, width, height,
                    pixel_buffer, len(pixels)), 1)
                wire = buffer.raw
                self.assertEqual(size % 16, 0)
                self.assertEqual(struct.unpack_from("<IIII", wire),
                                 (0x00120002, 9, 0, size - 16))
                self.assertEqual(wire[18], frame_id & 255)
                self.assertEqual(struct.unpack_from("<HHHHI", wire, 48),
                                 (0, 0, width, height, len(pixels)))
                self.assertEqual(wire[60:60 + len(pixels)], pixels)
                footer = 60 + len(pixels)
                for offset, expected in [(12, 0xFFFE), (28, 0x80001),
                                         (52, 0x80002), (76, 0xFFFF)]:
                    self.assertEqual(struct.unpack_from("<I", wire, footer + offset)[0],
                                     expected)
                self.assertEqual(struct.unpack_from("<Q", wire, footer + 32)[0],
                                 frame_id)
                self.assertEqual(wire[footer + 80:], bytes(size - footer - 80))
                self.assertTrue(validate_udcl(udcl(frame_id), frame_id))

    def test_frame_rejects_short_capacity_and_invalid_pixels(self):
        pixels = ct.create_string_buffer(b"\xff\0\0")
        size = LIB.DfrFrameRequestSize(3)
        buffer = ct.create_string_buffer(b"\xa5" * size, size)
        for capacity, width, height, pixel_count in [
            (size - 1, 1, 1, 3), (size, 0, 1, 3),
            (size, 1, 0, 3), (size, 2, 1, 3), (size, 1, 1, 2),
        ]:
            self.assertEqual(LIB.DfrBuildFrameRequest(
                buffer, capacity, 1, 0, 0, width, height, pixels, pixel_count), 0)
            self.assertEqual(buffer.raw, b"\xa5" * size)

    def test_frame_envelope_length_and_size_overflow(self):
        for size in [0x1000000, 2**32, 2**64 - 1]:
            self.assertEqual(LIB.DfrFrameRequestSize(size), 0)
        for size in range(513):
            result = LIB.DfrFrameRequestSize(size)
            self.assertEqual(result % 16, 0)
            self.assertGreaterEqual(result, size + 140)
            self.assertLess(result, size + 156)


if __name__ == "__main__":
    unittest.main(verbosity=2)
