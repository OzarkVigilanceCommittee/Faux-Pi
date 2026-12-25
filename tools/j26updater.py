# Faux Pi - Copyright (c) 2026 OzarkVigilanceCommittee - MIT license (see LICENSE.txt)
"""J26 updater (DEV, emulation-tested): lets later builds go in over the J26 cable (tools/j26flash.py).

Step 4 puts it on LAST, over every other patch, because it also writes a checksum of the finished
program; step 3 takes it out FIRST. Source: firmware/updater/ (C). This file is written by
dev/gen_updater_module.py, apart from the text and helpers here.

Flash (2 KB pages):
  0x00000-0x007FF  page 0: only the start address at 0x04 changes (-> updater). Never written over J26.
  0x00800-0x0E7FF  the program: every other Faux Pi patch must stay in here
  0x0E800-0x1C7FF  store: a new build waits here until it is complete and checked
  0x1C800-0x1D7FF  two record pages: checksum and name of the program that belongs on the dryer
  0x1D800-0x1EFFF  the updater
  0x1F000, 0x1F800 calibration points, settings: the updater never touches them

At every start the updater holds the heaters off, listens on J26 for 0.4 s and then starts the program,
if it matches its record. Usage: python j26updater.py <image.bin> [name]   (adds it, edits the file)
"""
import struct
import sys
import zlib

PAGE = 0x800
APP, APP_END = 0x00800, 0x0E800
STORE, STORE_END = 0x0E800, 0x1C800
REC_A, REC_B = 0x1C800, 0x1D000
CODE_OFF, CODE_END = 0x1D800, 0x1F000
VECTOR = 0x04
FACTORY_START = 0x08000241              # the factory's own start address
OUR_START = 0x08000000 + CODE_OFF + 16 + 1
STOCK_ZEROS = (0x1DDD0, 0x1DDF4)         # 36 zero bytes in some factory copies that nothing in the firmware uses
REC_MAGIC = 0x31435246
VERSION = 2
CODE = bytes.fromhex(
    "4655504402000000ffffffffffffffff0a48016842680a4b994209d16fea03039a4205d10021016041600648816808470548"
    "854600f0d2f8fee70000f07f002021214f4700d80108e07f0020074a084bd968c90701d5013afad1da68342112f0150fd960"
    "14bf01200020704700093d0000200240054b1a69120641bf044a5a6002f188325a603422da607047002002402301674582b0"
    "00230193019b032b01d902b07047019b0133f6e7f8b51c4a1d4f1d4e082410f0800f0cbf3b4633464ff400651d604ff48061"
    "fff7e4ffc2f8101cfff7e0ffc2f8141cfff7dcff4000013cc0b2e7d1d2f8043c23f4704343f40043c2f8043cc2f8105cfff7"
    "ccffc2f8101cfff7c8ffc2f8141cfff7c4ffd2f8043c23f4704343f40053c2f8043cf8bd00bf00000140140c0140100c0140"
    "70b5194c0e464ff400614ff48062c4f8101cfff7a9ffc4f8102cfff7a5ffc4f8141cfff7a1ff0546c4f8142c7e20fff79bff"
    "fff7a4ff2e4415f8010bfff79fffae42f9d14ff40062c4f8142cfff78cff4ff48063c4f8103cfff786ffc4f8102cbde87040"
    "80e700bf00000140044944f62063d1f80028520601d4013bf9d17047003001404ff000500649002240f8042b8842fbd3bff3"
    "4f8f034804490160bff34f8ffee7008000200ced00e00400fa05324b33499a6942f4804242f00d0210b59a619a694ff4c062"
    "c1f81428d1f8042822f47f6242f40872c1f80428294a2a4900208a4236d31a6842f480321a6049f640421968890301d4013a"
    "fad11a6892032bd41f4a04235360c023c2f8103cd2f8003c23f07f4343f00a43c2f8003c1b4b4522c3f808284ff0e02442f2"
    "0c02c3f80c2841f63f7363610023a3610523236100f0e6fcbff34f8f114bc4f80c3dbff34f8ffee702f8010bc3e75a6822f0"
    "030242f001025a604ff47a715a6802f00c02042ac6d00139f8d1c3e700bf0010024000000140004000201948002000300140"
    "0400fa054ff0e0231b6913f4803f034b1ebf1a6801321a601868704700400020054bd3f80028920646bfd3f80408c0b24ff0"
    "ff30704700bf00300140054a44f62063d2f80018090601d4013bf9d1c2f80408704700300140024b4af6aa221a60704700bf"
    "00300040044b054a013813f8011b00f8011f9342f9d17047e0f7ff1ff4f7ff1f38b5431e392b05461bd80f4cfff792fefff7"
    "7cfe236905f5803543f00203ed0223616561236943f040032361fff76efe236923f002032361236943f08003236138bd0120"
    "fce700bf00200240a0f50063b3f5e83f10b514d20b4cfff76bfe236900f1006043f0010323610160fff74efe236923f00103"
    "2361236943f08003236110bd0120fce700bf002002402c4af0b5d2f8003803f07063b3f1407f87b0044628d1274a2748274e"
    "4ff44063c2f8103cd2f8043c23f47f4343f40853c2f8043c0121fff793fe20480121fff78ffe1f480121fff78bfe6d460023"
    "1a4628460627142b05f8012b03f101011bd1fff77efe07b0f0bd4023c2f81038d2f80038144d23f0706343f04073c2f80038"
    "fff738ff4af6aa260146fff733ff431a132bc0d82e60f8e70e2909d9221e18bf012207fb0262134413f80b2c0b46d1e70022"
    "fbe70000014020e5010821e5010822e5010800300040104b4cf6cc421a6045f255521a6004225a6040f6ff729a6049f64042"
    "d96809b1013afbd14af6aa221a60074a0323c2f8103cd2f8003c23f0ff0343f02203c2f8003c70470030004000000140024b"
    "0322c3f8142c704700bf0000014008b50e4b9a68b2f1006f16d99b68b3f1082f12d2fff748fe094b0a4ac3f8f02f094ac3f8"
    "f42fbff34f8f4ff0e023074ac3f80c2dbff34f8ffee708bd00d801080070002021214f47dedeb0b80400fa0508b5fff729fe"
    "bde8084031e610b50244904201d1012010bd10f8014b11f8013b9c42f5d00020f6e7006870472de9f843244b17461a68244b"
    "9a4205460e463cd1fff7c8fe2846fff7dbfe0446002836d11e4b1b6803ebc52803f500634feac529424603ebc52052f8043b"
    "013327d19042f9d1a9eb06093546ab786a781b0443ea02232a781343ea7843ea02614b1c08d009eb0500fff7dafe18b10324"
    "2046bde8f8830435ab1b9f42e6d83a4631464046fff7acff0028f1d1efe70124eee70224ece700bf04400020dec0fe5a30e5"
    "010810b50b4cc0430a44914201d1c04310bd11f8013b584000f00f0354f8233083ea101303f00f0054f8200080ea1310ebe7"
    "94e501082de9f3411c4b00931c4badf80620154604221b798df804000c4600200deb02018df80530fff7d2ff2a462146fff7"
    "ceffe8460646002718f8010b0137fff73afe082ff8d12544ac4210d1f0b2fff732fec6f30720fff72efec6f30740fff72afe"
    "300e02b0bde8f041fff724be14f8010bfff720fee7e700bf46505502044000202de9f74f80468946fff7f8fd364d06460746"
    "4ff00c0a002408f2dc5b002c5bd0fff7ecfdc01bf9288cbf0020012008b9002047e0fff70cfefff7e0fd801b5845f6d8fff7"
    "e9fd031e0193e7dbfff7d6fd019b032c0746dab206d82449095d914202d0462b36d100242919072c04f101034a710bd1b5f8"
    "0b20c9f8002040f604018a4227d802f10c0a1c46c7e7072bfbd99a45f9d1d9f80020154904320020fff755ff05eb0a02d378"
    "91781b0443ea0123517812790b4343ea0263834205d1ab7a687a2b7103b0bde8f08f0a4900226e20fff756ff0023d7e7fff7"
    "90fd801b40452cbf00200120a2e70440002034e501080d40002009400020f8b50a4b1e6804464718002506ebc4214ff40062"
    "2846fff71dff01340546fff79bfda742f2d12846f8bd00bf30e501080b4bc2021b6810b59a5803ebc024094b9a420ad12146"
    "30220020fff703ff236b984218bf0024204610bd0024fbe700bf30e501084652433110b53920fff7e0ff04463a20fff7dcff"
    "34b130b1436862689b1a002bd8bf204610bd2046fce710b5fff7eaff044638b11c211d20fff7b0ffa468231a5842584110bd"
    "10b5fff7dcff044638b11c210120fff7a2ffa468231a5842584110bd1c4b2de9f341d3f800800546002408ebc42606f56846"
    "0134c5b94ff40062314608ebc420fff751fe00b301220df1070170208df80740fff7c4fe1c2ce7d1fff7d1ffb0fa80f04009"
    "c0000ce000274ff4006231462046fff748fe0028e5d00137032ff4d1082002b0bde8f0812f46eee700bf30e5010870b596b0"
    "fff792ff01aa00230446164619460133542b02f8011bfad102238df80430fff7a4ff0546fff793ff003818bf0120003d18bf"
    "01254ff4077345ea400502a8adf806308df80550fff7effc01210020fff737ff032107903b20fff732ff089074b163680993"
    "a3680a930df12b0204f10f032f3413f8011f02f8011fa342f9d11c211d20fff71dff4c22139031466920fff75bfe16b070bd"
    "2de9f0418eb00f4614468046fff741ff05463920fff721ff85422fd1002d14bf3a263926194b019355b36b680133cde90238"
    "0497631e0df113021f3413f8011f02f8011fa342f9d1302201a90020fff716fe34220d9001a93046fff7befd044680b9fff7"
    "16ff094b1b6803ebc623984218bf072420460eb0bde8f0813926d1e70123d4e70724f5e700bf4652433130e501082de9f04f"
    "91b000230293fff71aff784f784b3b600446fff72bfdb4fa84f04009fff7c2fcfff756fffff738fcdff8c881054604460126"
    "02a94ff47a70fff730fe814636b1fff72afc401b404502d9fff735fd0026b9f1000f13d1fff71ffc4ef65f23001b9842e6d9"
    "fff7ebfe002840f0b88087f80490fff72dfffff70ffc0446d9e7fff70bfc4ff0010ab9f14b0f04468df807a00bd1029a112a"
    "ccd157495848fff742fd0028c6d0fff714ffc3e7b9f1520f28d1029b082b3ad15148514bfff741fd01465048fff73dfd9942"
    "81460ad114282dd103a8fff713fc4a4603a97220fff79efda7e7b1f5003f21d2431eb3f5806f1dd20b18b3f5003f19d8434b"
    "1b6802461944ebe7b9f1570f16d1029a40f604039a420cd13a48fff714fd1b2807d839494ff400621d30fff70efd8df80700"
    "01220df107016120d2e7b9f1430f42d1029b282bf4d12e483149fff7fbfc83462d48fff7f7fc08aa814600239246013311f8"
    "010f02f8010b202bf8d101210020fff712fe814520d11c211d20fff70cfe83451cd1214b1b6803f56043d3f80038013316d0"
    "52464946fff7e9fe034610b9fff75dfe03468df80730fff74afeb0fa80f04009fff7f8fbbae70423f3e70523f1e70623efe7"
    "b9f1470fb1d1029b002baed1fff736fe38b10e4952466120fff71ffd11b0bde8f08f09238df807309fe704400020dec0fe5a"
    "20bf020039e5010811400020e0f7ff1f1540002030e5010818400020d4e501082de9f341304e0023019333603371fff70cfe"
    "054600bbfff7fafd2c4c2c4b002818bf1c46013c14f8010fb8b9fff72afb284fdff8a4800446fff724fb031bb3f5c87f0ed3"
    "0db3fff735fcfff7cdfe02b0bde8f041fff756bc204ce3e7fff72efbe1e701a93220fff70ffd4b28019ae3d1112ae1d14146"
    "3846fff74afc0028dbd0fff7b2fefff73efcd6e7fff7c0fd0028dbd0134b3360fff7dffb2846fff778fbfff7a2fd28b100f1"
    "1002d0e90201fff752fe0120fff7c7fd08b9fff723fcfff7b4fd0028bfd1c0e70440002067e501084be501081140002039e5"
    "010883e50108dec0fe5a9cc0727ace76ee1e9e7ace769e0606000000000846505501005550444154452d4641555850492d4a"
    "3236000d0a244650552c312c66696e697368696e67207570646174650d0a000d0a244650552c312c6e6f2076616c69642070"
    "726f6772616d0d0a000d0a244650552c312c73746172740d0a00000000006410b71dc8206e3bac30d9269041dc76f4516b6b"
    "5861b24d3c7105502083b8ed44930ff0e8a3d6d68cb361cbb0c2649bd4d2d38678e20aa01cf2bdbd0000ffff"
)


def code_for(start):
    return CODE[:8] + struct.pack("<I", start) + CODE[12:]


def _word(buf, off):
    return struct.unpack("<I", bytes(buf[off:off + 4]))[0]


def app_crc(buf):
    return zlib.crc32(bytes(buf[APP:APP_END]))


def page0_crc(buf):
    return zlib.crc32(bytes(buf[:PAGE]))


def make_record(seq, crc, crc0, name):
    r = struct.pack("<4I32s", REC_MAGIC, seq, crc, crc0, name.encode("ascii", "replace")[:31])
    return r + struct.pack("<I", zlib.crc32(r))


def record(buf):
    """The record in force: (seq, program crc, page 0 crc, name), or None."""
    best = None
    for o in (REC_A, REC_B):
        r = bytes(buf[o:o + 52])
        if _word(r, 0) == REC_MAGIC and zlib.crc32(r[:48]) == _word(r, 48):
            v = struct.unpack("<3I", r[4:16]) + (r[16:48].split(b"\0")[0].decode("ascii", "replace"),)
            if best is None or (v[0] - best[0]) & 0xFFFFFFFF < 0x80000000:
                best = v
    return best


def is_patched(buf):
    return _word(buf, VECTOR) == OUR_START and bytes(buf[CODE_OFF:CODE_OFF + 4]) == CODE[:4]


def is_current(buf):
    """This version of the updater, byte for byte."""
    return is_patched(buf) and bytes(buf[CODE_OFF:CODE_END]) == code_for(FACTORY_START).ljust(CODE_END - CODE_OFF, b"\xff")


def record_ok(buf):
    r = record(buf)
    return bool(r) and r[1] == app_crc(buf) and r[2] == page0_crc(buf)


def strip(buf):
    """Take it out (start address back, its pages blank)."""
    if is_patched(buf):
        buf[VECTOR:VECTOR + 4] = struct.pack("<I", FACTORY_START)
        buf[STORE:CODE_END] = b"\xff" * (CODE_END - STORE)
    return buf


def without(buf):
    return strip(bytearray(buf))


def apply(buf, name="Faux Pi"):
    strip(buf)
    if len(buf) != 0x20000 or _word(buf, VECTOR) != FACTORY_START:
        raise SystemExit("  [X] J26 updater: this isn't a firmware image of this kit. Nothing was changed.")
    a, b = STOCK_ZEROS
    if not any(buf[a:b]):
        buf[a:b] = b"\xff" * (b - a)
    if any(x != 0xFF for x in buf[STORE:CODE_END]):
        raise SystemExit(f"  [X] J26 updater: something in this image already uses 0x{STORE:05X}-0x{CODE_END - 1:05X}. Nothing was changed.")
    buf[CODE_OFF:CODE_OFF + len(CODE)] = code_for(FACTORY_START)
    buf[VECTOR:VECTOR + 4] = struct.pack("<I", OUR_START)
    rec = make_record(1, app_crc(buf), page0_crc(buf), name)
    buf[REC_A:REC_A + len(rec)] = rec
    assert is_current(buf) and record_ok(buf)
    return buf


def _cli(argv):
    path = argv[0]
    data = bytearray(open(path, "rb").read())
    apply(data, argv[1] if len(argv) > 1 else "Faux Pi")
    open(path, "wb").write(bytes(data))
    print("  J26 updater: added. Later builds can go in over the J26 cable.")
    return 0


if __name__ == "__main__":
    import os
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import kitlog
    kitlog.start()            # copies this run's output to the board's session_log.txt
    sys.exit(_cli(sys.argv[1:]))
