# Faux Pi - Copyright (c) 2026 OzarkVigilanceCommittee - MIT license (see LICENSE.txt)
r"""Faux Pi commands on the J26 serial port (DEV, emulation-tested). Applied to every step 4
on-screen calibration image after the status line; step 3 strips it like the other patches.

Roadmap Stage 3 ("Faux Pi takes commands on J26"). Needs the status line (uartstat.py) applied first.

Receiving: the factory already turns on the receiver and its DMA request (USART0 CTL0 REN,
CTL2 DENR) but never sets up the DMA channel. We point DMA0 channel 4 (USART0 RX) at a 256-byte
ring in RAM, circular, no interrupts. Every 100 ms the tick reads what arrived. No vector table
or NVIC change. If anything turns the channel off, the next tick sets it up again.

Command line (from the bridge), checksum = XOR of every byte between '$' and '*', two hex digits:
  $FPC,<seq>,<op>,<chamber>,<temp C>,<minutes>*HH

    op P  ping (does this firmware take commands?)
       S  start chamber at temp for minutes (idle chamber only)
       X  stop chamber (always allowed; idle chamber = OK, nothing done)
       T  change the running target (not while annealing)
       M  set the minutes left of a running chamber (not while annealing)
    -- test controls (command set 2) --
    Q  query: replies $FPA,<seq>,0,<set>,<heat level C>,<faults>,<panel page>,<cal menu state>,<left points>,<right points>,
       <left safety stop>,<right safety stop>,<left limit test C>,<right limit test C> (last four: set 4)
    C  calibrate the chamber at its current reading: <temp C> = the probe reading in TENTHS of a
       degree (744 = 74.4 C, 200..1100). Same result as the on-screen CAL menu (one point at the
       current sensor reading, so the screen then shows the probe reading) and the same flash write
       (record page 0x0801F000, crc checked at start-up). Refused (8) while the panel or the
       CAL/Faux Pi menu is open; refused (14) if the change is outside the on-screen limits
       (-8..+15 C at this point). Exact to 0.1 C, where the screen rounds to 1 C.
    K  list a chamber's calibration points: one line per point
       $FPK,<seq>,<chamber>,<n>,<sensor C x10>,<correction C x10>, then $FPA,<seq>,0,<points>
    Z  clear a chamber's calibration points (same as the on-screen UP+DOWN hold in CAL);
       <minutes> must be 4321 (confirm number), else 13
    B  restart the dryer (same as unplugging it: clears E3 and every other latched fault; any
       running chamber stops); <minutes> must be 4321. Replies OK first, then restarts.
    E  heater limit test (command set 4; needs the safety stops, guard_build.py): <temp C> = heater element
       limit for this run, 130..136 C, 0 = back to normal. Only for a running chamber set to 90 C or more.
       Gone when the chamber stops, when its setting goes under 90 C and after a restart. Never saved.
       At 137 C the dryer stops the chamber.
    W  heater limit map (command set 5): <temp C> = fixed power in %, 15..100, 0 = back to normal control. Same
       conditions as E. Ends by itself 60 s after the last W, at 135 C, and near the setting. Never saved.
    H  heater watch and heater test (command set 5): <temp C> = 0 ask, 1 start the heater test on an idle, cool
       chamber (<minutes> must be 4321), 2 stop it, 3 practice cutout (heat off for 40 s on a running chamber, as if
       the heater had switched itself off), 4 forget the learned limits (<minutes> must be 4321). Replies
       $FPA,<seq>,<code>,<limit heating hard C>,<limit holding C>,<test: 0 not done, 1 passed, 2 holds less>,
       <held C>,<1 = test running>,<cutouts this run>.
  S is refused (15) while a safety stop is showing; X clears it (so does any key press on the dryer).
  Unused fields are 0. chamber 0 = left, 1 = right.
  P replies $FPA,<seq>,0,<set>: set = command set (2 = with the test controls, 3 = remote panel, 4 = heater limit test, 5 = fixed power, heater watch and test; set 1 sends no number).
Reply (always, one per command line):
  $FPA,<seq>,<code>\r\n
    0 OK, 1 bad line or checksum, 2 bad chamber, 3 temp out of range (45..flashed heat level),
    4 minutes out of range (1..2880), 5 chamber already running, 6 chamber not running,
    7 dryer reports a fault, 8 someone is using the panel menu, 9 unknown command, 10 annealing,
    12 saving to flash failed, 13 confirm number missing, 14 calibration change too big.
    15 a safety stop is showing (stop the chamber first), 16 limit test needs a setting of 90 C or more,
    17 chamber too warm to start the heater test (it must be under 50 C).
    (11 is used only by the laptop logger, for its own 48-hour remote limit.)

What a command does is what the panel does: START = the anneal module's proven start (Always On
off, chamber-changed flag, idle counter reset, time left, target via the firmware's own
0x08001118 call, which clamps 40..heat level). STOP = the factory long-press stop (time left back
to the saved setting, target 0, same call). Nothing is written to flash. Settings are not changed.
Every remote run has a time limit, so losing Wi-Fi never leaves a chamber heating forever.
Only C and Z write flash, and only the on-screen calibration's own record page, with its own
routine (erase + write with interrupts off, as the CAL menu does). Power lost during that write
leaves a record whose crc fails: the dryer then starts with no points, as if cleared.

Hook: the status line's call site in the on-screen calibration code (BL -> st_tick) is pointed
at cmd_tick, which calls st_tick and then reads commands.
Code 0x0800B000-0x0800CFFF (commands), 0x0800D000-0x0800DFFF (remote panel); 0x0800A000-0x0800AFFF
is kept free for heat control, 0x08009000-0x080097FF (the old place) for the status line. RAM: RX ring 0x20001D00-0x20001DFF, state 0x20001E00-0x20001E8F.

Generated by dev/gen_j26cmd_module.py from dev/j26cmd_build.py - edit the source, not this file.
Sites (file offset: kit bytes -> patched bytes):
  0x02F6E: 70b50546 -> 0af04db8
  0x0410C: 80680840 -> 08f07cbf
  0x07372: 01f045f8 -> 03f045fe
  0x0B000: blank (FF) -> 2224 bytes of code
  0x0D000: blank (FF) -> 526 bytes of code (remote panel, command set 3)

Usage: python j26cmd.py <image.bin>      (adds it, edits the file in place)
"""
import sys

CODE_OFF = 0x0B000
CODE_AREA = 0x2000          # reserved, blank (FF) beyond the code
CODE = bytes.fromhex(
    "2de9f84ffdf7fcf941f60064c2f2000400f01df84ff496756d1e14d040f25c00c4f202000068c0f58070c0b221788842"
    "09d041f60052c2f20002505c491c217000f040f8e8e701f0ddffbde8f88f40f25800c4f20200016811f0010f0cd043f6"
    "0002c4f20102516911f0400f04d0d16811f0040f00d0704743f60002c4f20102d16841f00401d160516941f040015161"
    "41f21403c4f20203196841f00101196000210160111d816041f60051c2f20001c1604ff480714160a121016000212170"
    "a1707047242804d1002161700121a1707047a178002912d00a280dd00d280bd061783f2905d204f110025054491c6170"
    "70470021a17070470021a17000e070472de9e04f5ff000095ff0010a67780c2fc0f07c8104f11006374417f8030c2a28"
    "40f07481a7f1030800203146414503d211f8012b5040f9e7834617f8020c00f092fb054617f8010c00f08dfb0f2d00f2"
    "5d810f2800f25a8140ea0510584540f05581306845f24601c2f64341884240f04d81361d00f05cfb002900f047812c2a"
    "40f04481814616f8015b16f8010b2c2840f03c8100f04cfb002900f037812c2a40f03481834600f043fb002900f02e81"
    "2c2a40f02b8180f31000a08100f038fb002900f023812a2a40f0208180f31000e0815ff0020abbf1010f00f217815ff0"
    "000a502d00f02481512d00f02b81432d00f068814b2d00f0ee815a2d00f0cf81422d00f01d82582d7dd0532d00f09f80"
    "542d00f0de804d2d00f0e980452d06d0572d26d0482d4ed001f0eafeeee000f0a1fabaf1000f40f0e980a789002f12d0"
    "5ff0030a822fc0f0e180882f00f2de805ff0100a40f25050c2f2000010f80b005a28c0f0d3805ff0000a00f044f84774"
    "cce000f07ffabaf1000f40f0c780a789002f12d05ff0030a0f2fc0f0bf80642f00f2bc805ff0100a40f25050c2f20000"
    "10f80b005a28c0f0b1805ff0000a42f20c00c2f200004ff4167120f81b1000f01af8c774a2e05846a189e289fef7a2fe"
    "8246412000f009fa504600f020fa002742f25c40c2f20000c05d00f018fa7f1c062ff5d390e042f21000c2f200005821"
    "01fb0b007047fff7f6ff0021017440f25050c2f2000010f80b00002876d040f24870c2f2000005210bfb0111405c40f2"
    "087100fb01f040f24051c2f2000141f82b0000f04cfa002100f063fa5ee05ff0070a40f26810c2f200000088002855d1"
    "5ff00f0afff7c7ff007c00284ed15ff0080a40f23450c2f200000078062845d141f60020c2f20000007800283ed15ff0"
    "050a40f25050c2f2000010f80b00002834d100f001fabaf1000f2fd100f00bfabaf1000f2ad100f012fa40f21000c2f2"
    "00000021016000f019faa18900f021fa1ce000f0cff9baf1000f17d100f0e4f9baf1000f12d1a18900f013fa0ee000f0"
    "c1f9baf1000f09d100f0e5f9baf1000f04d100f0ecf900f0f9f9ffe7412000f06cf9504600f083f900f08ef9baf1000f"
    "0cbf042108216058401c6050bde8e08f412000f05af9504600f071f9052000f06ef9e9e7412000f050f9504600f067f9"
    "052000f064f941f2ac00c0f60000007800f05df940f26810c2f20000008800f056f940f23450c2f20000007800f04ff9"
    "41f60007c2f20007387900f048f997f8440000f044f997f8450000f040f942f21007c2f20007387c00f039f997f86800"
    "00f035f9787c00f032f997f8690000f02ef9a9e700f0e6f8baf1000f9ed15ff0030aa089c82899d340f24c41884295d8"
    "5ff00e0a00ee100ab8ee400af2ee040a80ee203af0ee000a33ee603a41f60007c2f2000707f1200101eb8b01d1ed000a"
    "33ee603a47f60008c0f60008d8ed0c0ab4eee03af1ee10fafff670afd8ed0d0ab4eee03af1ee10fa3ff768af07f11801"
    "01eb8b01d1ed003a5846b0ee630afbf7adfdb0ee434a30ee033ad8ed0a0ab4eee03af1ee10fafff651afd8ed0b0ab4ee"
    "e03af1ee10fa3ff749af5846b0ee630af0ee430afbf7ccfd07f1200101eb8b01d1ed000a70ee840ac1ed000a12e000f0"
    "79f8baf1000f7ff431af00f094f8baf1000f7ff42baf41f64407c2f20007002007f80b00fbf732fe5ff0000a002818bf"
    "4ff00c0a1ae741f64008c2f2000808f1040111f80b5008f10808bbf1000f18bf08f160080027af4218d24b2000f075f8"
    "584600f08cf8384600f089f808ebc70191ed000a00f07bf808ebc70191ed010a00f075f800f088f87f1ce4e7412000f0"
    "5cf8504600f073f8284600f070f8ebe600f049f8baf1000f7ff4e0ae412000f04cf8504600f063f800f06ef843f60003"
    "c4f2010349f64041c0f20001186810f0400f01d1491ef9d1bff34f8f4ef60c50cef2000040f20401c0f2fa510160bff3"
    "4f8ffee75ff0080a40f23450c2f200000078062816d141f60001c2f20001086840f20102ccf61b2290420bd108790028"
    "08d141f60020c2f200000078002801d15ff0000a70475ff00d0ae08941f2e101884201d15ff0000a704700b504f15006"
    "242106f8011b462106f8011b502106f8011b06f8010b484600f009f800bdf2ee040a20ee200abdee400a10ee100a00b5"
    "2c2106f8011b002803da2d2106f8011b404200f0a7f800bd0d2006f8010b0a2006f8010b04f1500243f60003c4f20103"
    "b2420ed249f64041c0f20001186810f0800f02d1491ef9d103e012f8010b5860eee770475ff0060a40f25050c2f20000"
    "10f80b0000280ed05ff00a0a41f62020c2f2000000eb4b100078052801d0022801d25ff0000a70475ff0030aa0892d28"
    "08d341f2ac01c0f600010978884201d85ff0000a70475ff0040ae089012805d340f64031884201d85ff0000a704741f6"
    "3c00c2f20000002100f80b1040f2ae40c2f20000012100f80b107047e0893c2100fb01f040f24051c2f2000141f82b00"
    "704710b540f25052c2f2000202f80b10812040f24c51c2f20001f5f775fc10bd00200021464514d816f8012b2c2a0cd0"
    "2a2a0ad0b2f13003092b0ad8052908d2491c0a2200fb0230ece7002901d00121704700217047b0f13001092906d940f0"
    "2000b0f16101052902d80a3108467047ff20704730b583b06c460a25b0fbf5f101fb1502303204f8012b08000028f5d1"
    "14f8012d06f8012b6c45f9d103b030bd"
    )
# remote panel (command set 3): second code block and the two factory hooks it needs
EXT_OFF = 0x0D000
EXT_AREA = 0x1000
EXT_CODE = bytes.fromhex(
    "00f006b800f057b800f0beb800f0efb85ff0090a592d02d04c2d1cd0704700b500f02bf85ff0030aa0890f2812d800f0"
    "090109290ed0e189002908bf1e21022938bf0221322988bf3221517100f026f85ff0000a00bd00b500f00ff85ff0040a"
    "e1893c2908d840f2582001fb00f1d180ff2010725ff0000a00bd41f60072c2f20002106845f25201c4f64e41884204d0"
    "11600020506090605067704740f22003c2f200031b683233136782f87400012382f87530704770b5fff7dfff14466079"
    "002806d0401e6071002802d12246fff7e5ffe08800284fd0401ee080257a092d0cd200216218137b92f820209a4205d1"
    "491c1429f6db6d1c25723de00020207204f134063546242006f8010b462006f8010b502006f8010b4c2006f8010b2c20"
    "06f8010b0021621892f820001073030900f023f800f00f0300f01ff8491c1429f1db0d2006f8010b0a2006f8010b43f6"
    "0003c4f20103b5420ed249f64041c0f20001186810f0800f02d1491ef9d103e015f8010b5860eee770bd0a2b34bf3033"
    "373306f8013b70472de90c10826840f60003c4f20103984223d141f60073c2f20003186845f2520cc4f64e4c604518d1"
    "93f8750000280fd040f2200cc2f2000cdcf800c0186fbceb000c05d493f874001871002083f87500187900f00f0042ea"
    "800212ea0100bde80c10f6f791bf0eb441f62072c2f200020021435c5354491c1429fadb0ebc70b50546f5f7b2be"
    )
EXT_SITES = {
    0x02F6E: (bytes.fromhex("70b50546"), bytes.fromhex("0af04db8")),
    0x0410C: (bytes.fromhex("80680840"), bytes.fromhex("08f07cbf")),
}
# command set 3 (V8.13.dev): same places and hooks, no heater limit test. Recognized and replaced the same way.
SET3_CODE = bytes.fromhex(
    "2de9f84ffdf7fcf941f60064c2f2000400f01df84ff496756d1e14d040f25c00c4f202000068c0f58070c0b221788842"
    "09d041f60052c2f20002505c491c217000f040f8e8e701f0ddffbde8f88f40f25800c4f20200016811f0010f0cd043f6"
    "0002c4f20102516911f0400f04d0d16811f0040f00d0704743f60002c4f20102d16841f00401d160516941f040015161"
    "41f21403c4f20203196841f00101196000210160111d816041f60051c2f20001c1604ff480714160a121016000212170"
    "a1707047242804d1002161700121a1707047a178002912d00a280dd00d280bd061783f2905d204f110025054491c6170"
    "70470021a17070470021a17000e070472de9e04f5ff000095ff0010a67780c2fc0f0f88004f11006374417f8030c2a28"
    "40f0f080a7f1030800203146414503d211f8012b5040f9e7834617f8020c00f0fbfa054617f8010c00f0f6fa0f2d00f2"
    "d9800f2800f2d68040ea0510584540f0d180306845f24601c2f64341884240f0c980361d00f0c5fa002900f0c3802c2a"
    "40f0c080814616f8015b16f8010b2c2840f0b88000f0b5fa002900f0b3802c2a40f0b080834600f0acfa002900f0aa80"
    "2c2a40f0a780a08100f0a3fa002900f0a1802a2a40f09e80e0815ff0020abbf1010f00f297805ff0000a502d00f0a480"
    "512d00f0ab80432d00f0d6804b2d00f05b815a2d00f03c81422d00f08a81582d08d0532d26d0542d5fd04d2d6bd001f0"
    "f7fe77e040f25050c2f2000010f80b0000286fd040f24870c2f2000005210bfb0111405c40f2087100fb01f040f24051"
    "c2f2000141f82b0000f032fa002100f049fa57e05ff0070a40f26810c2f20000008800284ed15ff0080a40f23450c2f2"
    "00000078062845d141f60020c2f20000007800283ed15ff0050a40f25050c2f2000010f80b00002834d100f0eef9baf1"
    "000f2fd100f0f8f9baf1000f2ad100f0fff940f21000c2f200000021016000f006faa18900f00efa1ce000f0bcf9baf1"
    "000f17d100f0d1f9baf1000f12d1a18900f000fa0ee000f0aef9baf1000f09d100f0d2f9baf1000f04d100f0d9f900f0"
    "e6f9ffe7412000f059f9504600f070f900f07bf9baf1000f0cbf042108216058401c6050bde8e08f412000f047f95046"
    "00f05ef9032000f05bf9e9e7412000f03df9504600f054f9032000f051f941f2ac00c0f60000007800f04af940f26810"
    "c2f20000008800f043f940f23450c2f20000007800f03cf941f60007c2f20007387900f035f997f8440000f031f997f8"
    "450000f02df9bbe700f0e5f8baf1000fb0d15ff0030aa089c828abd340f24c418842a7d85ff00e0a00ee100ab8ee400a"
    "f2ee040a80ee203af0ee000a33ee603a41f60007c2f2000707f1200101eb8b01d1ed000a33ee603a47f60008c0f60008"
    "d8ed0c0ab4eee03af1ee10fa82dbd8ed0d0ab4eee03af1ee10fa3ff77baf07f1180101eb8b01d1ed003a5846b0ee630a"
    "fbf744feb0ee434a30ee033ad8ed0a0ab4eee03af1ee10fafff664afd8ed0b0ab4eee03af1ee10fa3ff75caf5846b0ee"
    "630af0ee430afbf763fe07f1200101eb8b01d1ed000a70ee840ac1ed000a12e000f079f8baf1000f7ff444af00f094f8"
    "baf1000f7ff43eaf41f64407c2f20007002007f80b00fbf7c9fe5ff0000a002818bf4ff00c0a2de741f64008c2f20008"
    "08f1040111f80b5008f10808bbf1000f18bf08f160080027af4218d24b2000f075f8584600f08cf8384600f089f808eb"
    "c70191ed000a00f07bf808ebc70191ed010a00f075f800f088f87f1ce4e7412000f05cf8504600f073f8284600f070f8"
    "fee600f049f8baf1000f7ff4f3ae412000f04cf8504600f063f800f06ef843f60003c4f2010349f64041c0f200011868"
    "10f0400f01d1491ef9d1bff34f8f4ef60c50cef2000040f20401c0f2fa510160bff34f8ffee75ff0080a40f23450c2f2"
    "00000078062816d141f60001c2f20001086840f20102ccf61b2290420bd10879002808d141f60020c2f2000000780028"
    "01d15ff0000a70475ff00d0ae08941f2e101884201d15ff0000a704700b504f15006242106f8011b462106f8011b5021"
    "06f8011b06f8010b484600f009f800bdf2ee040a20ee200abdee400a10ee100a00b52c2106f8011b002803da2d2106f8"
    "011b404200f0a7f800bd0d2006f8010b0a2006f8010b04f1500243f60003c4f20103b2420ed249f64041c0f200011868"
    "10f0800f02d1491ef9d103e012f8010b5860eee770475ff0060a40f25050c2f2000010f80b0000280ed05ff00a0a41f6"
    "2020c2f2000000eb4b100078052801d0022801d25ff0000a70475ff0030aa0892d2808d341f2ac01c0f6000109788842"
    "01d85ff0000a70475ff0040ae089012805d340f64031884201d85ff0000a704741f63c00c2f20000002100f80b1040f2"
    "ae40c2f20000012100f80b107047e0893c2100fb01f040f24051c2f2000141f82b00704710b540f25052c2f2000202f8"
    "0b10812040f24c51c2f20001f5f70cfd10bd00200021464514d816f8012b2c2a0cd02a2a0ad0b2f13003092b0ad80529"
    "08d2491c0a2200fb0230ece7002901d00121704700217047b0f13001092906d940f02000b0f16101052902d80a310846"
    "7047ff20704730b583b06c460a25b0fbf5f101fb1502303204f8012b08000028f5d114f8012d06f8012b6c45f9d103b0"
    "30bd"
    )
# command set 4 (the build with the new heater control): no fixed power for the heater limit map. Same handling.
SET4_CODE = bytes.fromhex(
    "2de9f84ffdf7fcf941f60064c2f2000400f01df84ff496756d1e14d040f25c00c4f202000068c0f58070c0b221788842"
    "09d041f60052c2f20002505c491c217000f040f8e8e701f0ddffbde8f88f40f25800c4f20200016811f0010f0cd043f6"
    "0002c4f20102516911f0400f04d0d16811f0040f00d0704743f60002c4f20102d16841f00401d160516941f040015161"
    "41f21403c4f20203196841f00101196000210160111d816041f60051c2f20001c1604ff480714160a121016000212170"
    "a1707047242804d1002161700121a1707047a178002912d00a280dd00d280bd061783f2905d204f110025054491c6170"
    "70470021a17070470021a17000e070472de9e04f5ff000095ff0010a67780c2fc0f0358104f11006374417f8030c2a28"
    "40f02d81a7f1030800203146414503d211f8012b5040f9e7834617f8020c00f04bfb054617f8010c00f046fb0f2d00f2"
    "16810f2800f2138140ea0510584540f00e81306845f24601c2f64341884240f00681361d00f015fb002900f000812c2a"
    "40f0fd80814616f8015b16f8010b2c2840f0f58000f005fb002900f0f0802c2a40f0ed80834600f0fcfa002900f0e780"
    "2c2a40f0e48080f31000a08100f0f1fa002900f0dc802a2a40f0d98080f31000e0815ff0020abbf1010f00f2d0805ff0"
    "000a502d00f0dd80512d00f0e480432d00f021814b2d00f0a7815a2d00f08881422d00f0d681582d36d0532d58d0542d"
    "00f098804d2d00f0a380452d02d001f0effeace000f05ffabaf1000f40f0a780a789002f12d05ff0030a822fc0f09f80"
    "882f00f29c805ff0100a40f25050c2f2000010f80b005a28c0f091805ff0000a00f002f847748ae042f21000c2f20000"
    "582101fb0b007047fff7f6ff0021017440f25050c2f2000010f80b00002876d040f24870c2f2000005210bfb0111405c"
    "40f2087100fb01f040f24051c2f2000141f82b0000f04cfa002100f063fa5ee05ff0070a40f26810c2f2000000880028"
    "55d15ff00f0afff7c7ff007c00284ed15ff0080a40f23450c2f200000078062845d141f60020c2f20000007800283ed1"
    "5ff0050a40f25050c2f2000010f80b00002834d100f001fabaf1000f2fd100f00bfabaf1000f2ad100f012fa40f21000"
    "c2f200000021016000f019faa18900f021fa1ce000f0cff9baf1000f17d100f0e4f9baf1000f12d1a18900f013fa0ee0"
    "00f0c1f9baf1000f09d100f0e5f9baf1000f04d100f0ecf900f0f9f9ffe7412000f06cf9504600f083f900f08ef9baf1"
    "000f0cbf042108216058401c6050bde8e08f412000f05af9504600f071f9042000f06ef9e9e7412000f050f9504600f0"
    "67f9042000f064f941f2ac00c0f60000007800f05df940f26810c2f20000008800f056f940f23450c2f20000007800f0"
    "4ff941f60007c2f20007387900f048f997f8440000f044f997f8450000f040f942f21007c2f20007387c00f039f997f8"
    "680000f035f9787c00f032f997f8690000f02ef9a9e700f0e6f8baf1000f9ed15ff0030aa089c82899d340f24c418842"
    "95d85ff00e0a00ee100ab8ee400af2ee040a80ee203af0ee000a33ee603a41f60007c2f2000707f1200101eb8b01d1ed"
    "000a33ee603a47f60008c0f60008d8ed0c0ab4eee03af1ee10fafff670afd8ed0d0ab4eee03af1ee10fa3ff768af07f1"
    "180101eb8b01d1ed003a5846b0ee630afbf7f4fdb0ee434a30ee033ad8ed0a0ab4eee03af1ee10fafff651afd8ed0b0a"
    "b4eee03af1ee10fa3ff749af5846b0ee630af0ee430afbf713fe07f1200101eb8b01d1ed000a70ee840ac1ed000a12e0"
    "00f079f8baf1000f7ff431af00f094f8baf1000f7ff42baf41f64407c2f20007002007f80b00fbf779fe5ff0000a0028"
    "18bf4ff00c0a1ae741f64008c2f2000808f1040111f80b5008f10808bbf1000f18bf08f160080027af4218d24b2000f0"
    "75f8584600f08cf8384600f089f808ebc70191ed000a00f07bf808ebc70191ed010a00f075f800f088f87f1ce4e74120"
    "00f05cf8504600f073f8284600f070f8ebe600f049f8baf1000f7ff4e0ae412000f04cf8504600f063f800f06ef843f6"
    "0003c4f2010349f64041c0f20001186810f0400f01d1491ef9d1bff34f8f4ef60c50cef2000040f20401c0f2fa510160"
    "bff34f8ffee75ff0080a40f23450c2f200000078062816d141f60001c2f20001086840f20102ccf61b2290420bd10879"
    "002808d141f60020c2f200000078002801d15ff0000a70475ff00d0ae08941f2e101884201d15ff0000a704700b504f1"
    "5006242106f8011b462106f8011b502106f8011b06f8010b484600f009f800bdf2ee040a20ee200abdee400a10ee100a"
    "00b52c2106f8011b002803da2d2106f8011b404200f0a7f800bd0d2006f8010b0a2006f8010b04f1500243f60003c4f2"
    "0103b2420ed249f64041c0f20001186810f0800f02d1491ef9d103e012f8010b5860eee770475ff0060a40f25050c2f2"
    "000010f80b0000280ed05ff00a0a41f62020c2f2000000eb4b100078052801d0022801d25ff0000a70475ff0030aa089"
    "2d2808d341f2ac01c0f600010978884201d85ff0000a70475ff0040ae089012805d340f64031884201d85ff0000a7047"
    "41f63c00c2f20000002100f80b1040f2ae40c2f20000012100f80b107047e0893c2100fb01f040f24051c2f2000141f8"
    "2b00704710b540f25052c2f2000202f80b10812040f24c51c2f20001f5f7bcfc10bd00200021464514d816f8012b2c2a"
    "0cd02a2a0ad0b2f13003092b0ad8052908d2491c0a2200fb0230ece7002901d00121704700217047b0f13001092906d9"
    "40f02000b0f16101052902d80a3108467047ff20704730b583b06c460a25b0fbf5f101fb1502303204f8012b08000028"
    "f5d114f8012d06f8012b6c45f9d103b030bd"
    )
# command set 1 (V8.11.dev and V8.12.dev, before the test controls; at another place): recognized,
# stripped by step 3, replaced by step 4
OLD_CODE_OFF = 0x09000
OLD_CODE_AREA = 0x800
OLD_SITES = {
    0x07372: (bytes.fromhex("01f045f8"), bytes.fromhex("01f045fe")),
}
OLD_CODE = bytes.fromhex(
    "2de9f84ffff7fcf941f60064c2f2000400f01bf84ff496756d1e14d040f25c00c4f202000068c0f58070c0b221788842"
    "09d041f60052c2f20002505c491c217000f03ef8e8e7bde8f88f40f25800c4f20200016811f0010f0cd043f60002c4f2"
    "0102516911f0400f04d0d16811f0040f00d0704743f60002c4f20102d16841f00401d160516941f04001516141f21403"
    "c4f20203196841f00101196000210160111d816041f60051c2f20001c1604ff480714160a121016000212170a1707047"
    "242804d1002161700121a1707047a178002912d00a280dd00d280bd061783f2905d204f110025054491c617070470021"
    "a17070470021a17000e070472de9e04f5ff000095ff0010a67780c2fc0f0e98004f11006374417f8030c2a2840f0e180"
    "a7f1030800203146414503d211f8012b5040f9e7834617f8020c00f08ef9054617f8010c00f089f90f2d00f2ca800f28"
    "00f2c78040ea0510584540f0c280306845f24601c2f64341884240f0ba80361d00f058f9002900f0b4802c2a40f0b180"
    "814616f8015b16f8010b2c2840f0a98000f048f9002900f0a4802c2a40f0a180834600f03ff9002900f09b802c2a40f0"
    "9880a08100f036f9002900f092802a2a40f08f80e0815ff0020abbf1010f00f288805ff0000a502d00f08380582d08d0"
    "532d26d0542d5fd04d2d6bd05ff0090a77e040f25050c2f2000010f80b0000286fd040f24870c2f2000005210bfb0111"
    "405c40f2087100fb01f040f24051c2f2000141f82b0000f0d4f8002100f0ebf857e05ff0070a40f26810c2f200000088"
    "00284ed15ff0080a40f23450c2f200000078062845d141f60020c2f20000007800283ed15ff0050a40f25050c2f20000"
    "10f80b00002834d100f090f8baf1000f2fd100f09af8baf1000f2ad100f0a1f840f21000c2f200000021016000f0a8f8"
    "a18900f0b0f81ce000f05ef8baf1000f17d100f073f8baf1000f12d1a18900f0a2f80ee000f050f8baf1000f09d100f0"
    "74f8baf1000f04d100f07bf800f088f8ffe704f15006242006f8010b462006f8010b502006f8010b412006f8010b2c20"
    "06f8010b484600f0b7f82c2006f8010b504600f0b1f80d2006f8010b0a2006f8010b04f1500743f60008c4f20108b742"
    "10d249f64041c0f20001d8f8000010f0800f02d1491ef8d104e017f8010bc8f80400ece7baf1000f0cbf042108216058"
    "401c6050bde8e08f5ff0060a40f25050c2f2000010f80b0000280ed05ff00a0a41f62020c2f2000000eb4b1000780528"
    "01d0022801d25ff0000a70475ff0030aa0892d2808d341f2ac01c0f600010978884201d85ff0000a70475ff0040ae089"
    "012805d340f64031884201d85ff0000a704741f63c00c2f20000002100f80b1040f2ae40c2f20000012100f80b107047"
    "e0893c2100fb01f040f24051c2f2000141f82b00704710b540f25052c2f2000202f80b10812040f24c51c2f20001f7f7"
    "7bfe10bd00200021464514d816f8012b2c2a0cd02a2a0ad0b2f13003092b0ad8052908d2491c0a2200fb0230ece70029"
    "01d00121704700217047b0f13001092906d940f02000b0f16101052902d80a3108467047ff20704730b583b06c460a25"
    "b0fbf5f101fb1502303204f8012b08000028f5d114f8012d06f8012b6c45f9d103b030bd"
    )
SITES = {
    0x07372: (bytes.fromhex("01f045f8"), bytes.fromhex("03f045fe")),
}


def _area(buf, off, size):
    return bytes(buf[off:off + size])


def _blank(buf, off, size):
    return _area(buf, off, size) == b"\xff" * size


def _sites(buf, sites, i):
    """All sites hold their original (i = 0) or patched (i = 1) bytes."""
    return all(bytes(buf[o:o + len(s[i])]) == s[i] for o, s in sites.items())


def _code(buf, off, size, code):
    return _area(buf, off, size) == code + b"\xff" * (size - len(code))


def _here(buf, code):
    return (_sites(buf, SITES, 1) and _sites(buf, EXT_SITES, 1) and _code(buf, CODE_OFF, CODE_AREA, code)
            and _code(buf, EXT_OFF, EXT_AREA, EXT_CODE))


def is_new(buf):
    return _here(buf, CODE)


def is_set3(buf):
    """Command set 3, as built in V8.13.dev."""
    return _here(buf, SET3_CODE)


def is_set4(buf):
    """Command set 4, as built with the new heater control."""
    return _here(buf, SET4_CODE)


def is_old(buf):
    """Command set 1, as flashed in V8.11.dev and V8.12.dev."""
    return (_sites(buf, OLD_SITES, 1) and _sites(buf, EXT_SITES, 0)
            and _code(buf, OLD_CODE_OFF, OLD_CODE_AREA, OLD_CODE))


def is_patched(buf):
    return is_new(buf) or is_set4(buf) or is_set3(buf) or is_old(buf)


def which(buf):
    if is_new(buf):
        return "J26 commands with test controls, remote panel, heater limit test, fixed power and heater test"
    if is_set4(buf):
        return "J26 commands with test controls, remote panel and heater limit test (version before the heater limit map)"
    if is_set3(buf):
        return "J26 commands with test controls and remote panel (V8.13.dev version)"
    if is_old(buf):
        return "J26 commands (first version)"
    return None


def is_ready(buf):
    """An on-screen calibration image of this kit with the status line and without J26 commands."""
    return (_sites(buf, SITES, 0) and _sites(buf, EXT_SITES, 0) and _blank(buf, CODE_OFF, CODE_AREA)
            and _blank(buf, EXT_OFF, EXT_AREA) and _blank(buf, OLD_CODE_OFF, OLD_CODE_AREA))


def apply(buf):
    if is_new(buf):
        return buf
    if is_set4(buf) or is_set3(buf) or is_old(buf):
        strip(buf)
    if not is_ready(buf):
        raise SystemExit("  [X] J26 commands: this isn't the kit's on-screen calibration image with the status line. Nothing was changed.")
    for sites in (SITES, EXT_SITES):
        for o, (old, new) in sites.items():
            buf[o:o + len(new)] = new
    buf[CODE_OFF:CODE_OFF + len(CODE)] = CODE
    buf[EXT_OFF:EXT_OFF + len(EXT_CODE)] = EXT_CODE
    return buf


def strip(buf):
    if is_new(buf) or is_set4(buf) or is_set3(buf):
        parts = ((SITES, CODE_OFF, CODE_AREA), (EXT_SITES, EXT_OFF, EXT_AREA))
    elif is_old(buf):
        parts = ((OLD_SITES, OLD_CODE_OFF, OLD_CODE_AREA),)
    else:
        parts = ()
    for sites, off, size in parts:
        for o, (old, new) in sites.items():
            buf[o:o + len(old)] = old
        buf[off:off + size] = b"\xff" * size
    return buf


def without(buf):
    """A copy of buf with J26 commands taken out (status line left in). Take this out first,
    then the status line, before the on-screen calibration checks."""
    return strip(bytearray(buf))


CODES = {0: 'OK', 1: 'bad line or checksum', 2: 'bad chamber', 3: 'temperature out of range', 4: 'minutes out of range', 5: 'chamber already running', 6: 'chamber not running', 7: 'dryer reports a fault', 8: 'panel menu in use', 9: 'unknown command', 10: 'annealing', 12: 'saving to flash failed', 13: 'needs the confirm number', 14: 'calibration change too big', 15: 'safety stop showing: stop the chamber first', 16: 'limit test needs a setting of 90 C or more', 17: 'chamber too warm for the heater test'}


def line(seq, op, ch=0, temp=0, minutes=0):
    body = f"FPC,{seq},{op},{ch},{temp},{minutes}"
    cs = 0
    for c in body.encode(): cs ^= c
    return f"${body}*{cs:02X}\n".encode()


def _cli(argv):
    path = argv[0]
    data = bytearray(open(path, "rb").read())
    was = is_patched(data)
    apply(data)
    open(path, "wb").write(bytes(data))
    print("  J26 commands: " + ("already in this image." if was else "added."))
    return 0


if __name__ == "__main__":
    import os
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import kitlog
    kitlog.start()            # copies this run's output to the board's session_log.txt
    sys.exit(_cli(sys.argv[1:]))
