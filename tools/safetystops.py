# Faux Pi - Copyright (c) 2026 OzarkVigilanceCommittee - MIT license (see LICENSE.txt)
r"""Safety stops (DEV, emulation-tested). Applied to every step 4
image as the last patch before the heat level; step 3 strips it first.

Runs every 100 ms from the factory's main loop, for each chamber, in both step 4 builds:
  1. No heat while the fan output is off. Every heater write goes through one routine that keeps the
     heater off while that chamber's fan output is off. The heat comes back with the fan. If the fan
     output stays off for 30 s while the chamber runs, the chamber is stopped ("no FAn").
  2. Heat off when the heater runs near full power while the air gets cooler: average output 85 % or
     more over 2 minutes, and the air sensor down 1.5 C or more over them, 0.5 C or more in the last
     minute, without rising 0.5 C at any point ("no Air": dead or blocked fan, or a lid left open).
     Under 50 C the air must warm up: there, 2 minutes without a rise of 0.5 C is enough. (On the
     developer's dryer, a fan-off start from a cold chamber kept the air reading level.)
  3. Heat off when the heater sensor doesn't follow the heater: for 30 s it shows less than 15 % of
     the rise above the air that the power should have given, counted with the real heater's own
     curve of heat against power ("SEnSor": loose or stuck sensor).
     The E2 check only covers readings under 45 C (35 C in this kit), after 2 minutes.
  4. Heater limit test (J26 /elemlimit, 130 to 136 C): at 137 C the chamber is stopped ("Hot"), so
     the factory's 140 C cutoff (E1) isn't reached, and the power goes off sooner if the heater climbs
     so fast that it would pass 137 C within 4 s. The test limit only counts at settings of 90 C
     and up, is never saved, and is gone when the chamber stops or the dryer restarts.
  4b. Heater limit map (J26 /power, 15 to 100 %): a running chamber gets exactly that power, to measure how
     much the heater can take at each chamber temperature. Rules 1 to 4 all stay in force. It ends by itself
     at 135 C, 2 C under the setting (where the normal control regulates), when the setting goes under 90 C and
     60 s after the last command, so a laptop that goes quiet never leaves it on. Never saved.
  5. Quick-restart fan edge case: the 5 s fan-off countdown of the last stop is cleared while a chamber runs
     (the on-screen build already did this; the plain per-chamber build didn't).
  6. A setting or target above the build's heat level comes down to it (a setting saved at Extra Crispy
     before a flash at a lower level, or a damaged one; the factory code runs it as saved).
  7. Heater watch: some dryers' heaters switch themselves off for about a minute near 100 C, without an E code.
     When that happens during a normal run (heater 5 C down in 24 s, or 2.5 C at 55 % power or more, although
     the power was on and neither less power nor the air explains it), this chamber's own heater limit goes 5 C under that point. Two
     limits per chamber, for heating hard and for holding, 100 to 130 C, only ever lowered, saved at once.
  8. Heater test (screen: UP+DOWN 2 s, DOWN, SET twice; or J26 /heatertest): one empty chamber under 50 C is
     heated to the build's heat level with the normal control and those limits found anew. Done after 20 minutes
     at temperature without a cutout, at most 2.5 hours, any key ends it. Then the chamber goes off and its own
     setting is back. Rules 1 to 7 stay in force. If the heater reading doesn't move for 10 minutes in the
     test, the heat is held off for half a minute; if it still doesn't move: "SEnSor".
  9. One-chamber fault stop: the factory records E1 to E5 for each chamber and switches off that chamber's heater,
     then its fault screen switches both chambers off. Now only the chamber with the fault stops ("L E1" or "r E1"
     blinks whichever chamber is selected) and the other goes on. Both still stop when both have a fault, on a code
     this kit doesn't know, and when a heater is still at 135 C two minutes after its power went off (event 18).
     The faulty chamber's fan runs on for 2 minutes, longer while its heater is over 100 C. E1 to E3 stay until the
     dryer is unplugged, as in the factory firmware; E4 and E5 go once the sensor reads again, and then a key press.
A stop works like the factory's own long-press stop, for that chamber only, and the fan runs on for
2 minutes. The reason blinks on that chamber's screen. AUTO and J26 can't start the chamber again
until a key press (which only clears the message) or a J26 stop. The air readings used here are the
air sensor's own, so calibration can't hide or cause a stop. How the factory
finds its E codes, the 140 C cutoff and the timers are untouched. Only the heater limits are written to flash: 16-byte
records with a checksum in the second half of the calibration points page (0x0801F400), points kept.

On J26: $FPG,<ms>,<chamber>,<event>,<air x10>,<heater x10>,<power asked %>,<value>
  events: 1 no Air, 2 SEnSor, 3 Hot, 4 no FAn (chamber stopped; value = test limit that was set),
          5 heat held off for 3 s, fan output is off, 6 heat allowed again, 7 message cleared,
          8 heater limit test set to <value> C (0 = back to normal), 9 fixed power <value> % (heater limit map),
          10 fixed power over: 1 heater at 135 C, 2 setting reached, 3 the laptop went quiet, 4 chamber stopped or
          set under 90 C, 5 ended by command
          11 a heater switched itself off at <value/10> C, 12 own limits now <value>: heating hard x 1000 + holding,
          13 heater test started (heat level), 14 test over: 1 passed, 2 holds less than the level, 3 stopped, 4 2.5 hours, 5 safety stop or
          E code, 6 the other chamber was started, 15 the most it held in C, 16 the limits couldn't be saved,
          17 the dryer's own E<value> stopped this chamber only, 18 its heater stayed hot without power: both off

Hooks (factory -> patched):
  0x08000D88 / 0x08000E1C  set heater output left / right  ldr, mov       -> b.w guard_pwm
  0x08004732               main loop, every 100 ms          bl 0x0800427C  -> bl  guard_tick
  0x08004752               main loop, right after it        bl <any>       -> bl  guard_keys, which then
                           jumps to <any> (factory or on-screen calibration): keys during the heater test
  0x08001C3E               fault screen: fault bits         ldr, ldrh      -> bl  guard_fault (0 = no fault for both)
  0x08002218               screen frame send                b.w <any>      -> b.w guard_screen, which
                           then jumps to <any> (factory, on-screen calibration or Always On timer)
Code at 0x0800A000 (area to 0x0800B000), RAM 0x20002000-0x2000211F and, for 7 and 8, 0x20002200-0x2000246F.

Generated by dev/gen_guard_module.py from firmware/guard/ (C source) and dev/guard_build.py - edit those, not this file.
Usage: python safetystops.py <image.bin>      (adds it, edits the file in place)
"""
import struct
import sys

NAME = "Safety stops"
CODE_OFF = 0x0A000
CODE_AREA = 0x1000          # reserved, blank (FF) beyond the code
NEXT = 16                  # in CODE: the jump to whatever drew the screen before (filled in by apply)
SCREEN_SITE = 0x02218
SCREEN_ENTRY = CODE_OFF + 12
# hooks that take over from whatever was there: site, our entry, the jump back to it (in CODE), call or jump
CHAINS = ((SCREEN_SITE, SCREEN_ENTRY, NEXT, False), (0x04752, CODE_OFF + 24, 28, True))
FAULT_SITE = 0x01C3E          # the fault screen: not changed by V8.14.dev
CODE = bytes.fromhex(
    "00f010b800f016b800f01cb800f021b8ffffffff04f0f8ba00f021b8ffffffff00f025b82de908500146002000f03afa"
    "bde808902de908500146012000f032fabde8089008b500f065fabde808400a48004708b500f08afebde80840d8e708b5"
    "00f06afebde808400028d7d0704708b5fff73cfb08bd00007d420008f0b5002903464ff02c0281eae17485b00270a4eb"
    "e174b8bf2d2201a9babf5a70981c013000230a460a27b4fbf7f607fb1645303501f8015b2546092d03f101033446f2d8"
    "1a44034412f8011d00f8011b9842f9d105b0f0bd0a4a0b4b002818bf134618785a789b78000443ea022300f470201843"
    "40f271235843c00ba0f59c5008387047ce00002046000020f8b54ff020231546242283f8d420462283f8d520502283f8"
    "d620472283f8d7204ff0005304460e461e48196afff7a2ff2146fff79fff3146fff79cff07462046fff7c4ff0a2690fb"
    "f6f13846fff792ff630003f10053a400b3f8ce1104f1005409b2fff787ffd4f8bc15c908fff782ff2946fff77fff0346"
    "0d2203f8022b4670094a0a489a420cd249f64041d0f80048240604d512f8011bc0f80418f2e70139f4d1f8bdd8200020"
    "d42000200030014038b5124b124903449b0000f1005500221a6085f850250f4a002818bf0a46044611780d4a1a444ff4"
    "e1634b43c2f840350a490b4b812098470a4a0123a340c2f8103c782385f8623538bd00bf0e4b0010520700204d070020"
    "c8d3fedf4c0500201911000800000140582310b4434300f12024012903f1202308bf84f81a110a46002183f823104300"
    "03f12023998184f818115df8044b0a215ae75823434303f12023c9b24ff0005283f82010126ada62002283f8212083f8"
    "232000f12023400000f1202083f81a2183f818218281704738b55823434303f12023044693f821200d46fff735ff2046"
    "2946fff7d6ff2046bde8384084e700f5000000f5fa5000014ff020230168d3f80024914210d14168d3f8042491420bd1"
    "8168d3f80824914206d1c068d3f80c34c31a5842584170470020704770b52f4991f815320446ddb200201b02022c81f8"
    "14020b443edc93f8fb6005f5807201eb4202f6b2167193f8fc3001eb4502dbb282f805324a19e3b282f8083291f85732"
    "dbb282f80a32012381f8123281f8130205f1005393f8503513b12846fff734ff2823e340db0706d4144b032283f81422"
    "e2b283f8162222460e212846fff7ccfe022c1adc0d4b284693f85722bde870400f21c1e693f8fb2091f85502824228bf"
    "024683f8fb2093f8fc2091f856128a4228bf0a4683f8fc20cae770bd002200200c4bd3f80c3cc340024613f0010010d0"
    "4ff020231968084b994209d158235a4302f1202292f82000b0fa80f040097047012070470000014046533350b0f5487f"
    "30b519d20e4c0121234634f8022f904210d84d1e03eb450433f81550248a03eb4103401b1b8a1b1b5843521bb0fbf2f0"
    "204430bd0131e8e74ff44870f9e700bf58af000830b5184a92f85010034601f0ff0021bb92f8511001bb4ff0202191f8"
    "204004f0ff00d4b991f87810b1b90f49b1f8680080b290b992f83420062a0dd10b4a127852b9580100f1005000f5d150"
    "037833b10078431f5842584130bd0020fce70120fae700bf0005002000010020001a00204ff0202370b51b68174eb342"
    "05460c460ad15823434303f1202393f82330dab2013b632b98bfd400ab0003f100532846c3f8bc45fff76aff98b14ff0"
    "20231b68b3420ad12b0203f1005303f50853b3f8f8309bb2002b18bf0024044b43f8254070bd0446f9e700bf46533350"
    "382c01404ff000532de9f04f1e6ac8494ff0202385b01a688a4202d15a68b24213d9c44a002143f8041b9342fbd1c24b"
    "c24a002143f8041b9342fbd14ff02023bb4a5e601a60fef753fd4ff0202300245a685e60d3f8241403f50073711ab1f5"
    "fa6f029128bfc3f82462b31ab3f5fa6f28bf4ff4fa630193582505fb04f303f1202304f1005b93f820304fea440a0bb3"
    "0af100580023dff8d492a8f8143099f853709bf8503507f00f07002b00f0cb812046fff7f9fd99f854301f4305fb04f3"
    "03f1202393f82030042b00f2c781002f40f0fe819a499b4891f8ac30052203ebc303b3fbf2f3984a92f84820012a18bf"
    "91f8ac20954903f120030cbf1a46d2b2002c18bf01460af100580878904288bfd2b28b4888bf0a7098f85e1590f8ac20"
    "914288bf90f8ac20854984bfd2b288f85e2598f85f259a4284bfdbb288f85f359bf8502591f8ac309a4208d991f8ac30"
    "7f49dbb28bf8503581207e4b98479bf8503503f0ff07002b00f0d58100238bf86235794bd3f80c3ce340db0700f1cb81"
    "5823634303f1202301999a6a0a449a62d97f01f0ff0251b9986a40f6b731884205d90121d97720460521fff725fd4ff0"
    "20229368f31ab3f57a7f10d305fb04f11144b8f8ce31b1f864001b1a1bb2a1f86630b8f8ce31a1f8643004b1966005fb"
    "04f303f1202393f8212022b993f8233003f0ff09d3b105fb04f303f12023b3f8662012b2002a40f39a81b8f8ce91b3f8"
    "66300ffa89f91bb209eb830940f259539945d4bf4ff000094ff0010905fb04f303f1202393f8233023b904f1202393f8"
    "18318bb10af120218a8993b2039305fb04f303f1202393f82300002840f0728105212046fff754fd4fea840a002f40f0"
    "be8104f1202383f81a714ff00009230203f1005303f508534fb94ff07e5283f8fa70a3f8f870a3f8fe70c3f8f020b3f8"
    "f82092b22ab1b3f8f820013a92b2a3f8f820b3f8f8309fed297a9fed296a9bb2002b284b5af8031014bf00224a469142"
    "18bf4af803204846fff700fe05fb04f106ee900a01f12021d1ed047af8ee666a27ee877a16ee867a2046dded016a9fed"
    "1a6af8eee66a66ee866a47ee267ac1ed047afff757fcb8f8ce8182460ffa88f8002f00f0898118f5004f00f01b8221e0"
    "465333502021002000220020342500200010000850070020000700204b0700204c0500201911000800000140db4f463c"
    "f9b7cb3a382c01406f12833a0005002001007041b3ee097af4eec77af1ee10fa40f3f08108eb8803c0eb430307ee103a"
    "5fed096ab8eec77a67eea67ab4eee77af1ee10fa40f1de814b6a019a13444b6205fb04f303f1202342f20f719a694a44"
    "9a619a8b013292b29a835a69b21a8a4240f237819a7f0c2a9ebf9a7f0132d2b2c4f1000098bf9a77002100f02c000b46"
    "01310a185200034402f120225b0003f12023b2f830c0a3f830c0b2f84a200c2992b2a3f84a20ead15822624302f12022"
    "0ffa8af3a2f848309369918b89b2b3fbf1f39bb2a2f862300023936193835661ffe0012419e69bf86235002b3ff436ae"
    "744a0123a340c2f8103c2fe6b8f8ce311bb2b3f57a7fa4bf78238bf86235b8f8ce3140f245521bb293421edd58234ff0"
    "202163430b44684adb6af31a934214d991f81c3103f0ff027bb9012381f81c31a1f5f851a340b1f8680003439bb2a1f8"
    "683020461221fff79ffb5c4bb3f8683040f255129bb2a2401a427ff403aefee5574b93f8cc30003b18bf0123a3427ff4"
    "f9ad544991f83430062b7ff4f3ad5823634303f12023da6ab21ab2f57a7f7ff6e9ad002281f85320204683f820200721"
    "fff772fbdee505fb04f303f12023da7f32b10022da771fb106212046fff764fb05fb04f303f1202300229a6237e64ff0"
    "000973e69bf85005592801d8042188e693f823000e2808d993f82300642804d8039a901eb0f5167f01d3032179e6b8f8"
    "ce0140f2455c00b2604505dcb8f8ce0100b210f5004f01d101216ae6a00000f100504ff00a0ed0f874c1dcf860209bf8"
    "50a56ff0130c0efb0acc624501db022157e6039a013a92b28a8193f8232004f12021d200c0f8bc2593f8230091f81821"
    "90423ff449ae93f82320d2b281f8182193f8232009212046fff706fb3ce6b8f8ce3140f213521bb29342debf04f12023"
    "002283f81a212046fff74afc00283ff434aeb9f1000f7ff430ae0af10053d3f8bc952ce600000140bfd4010000010020"
    "00040020000500204f628f778f618f834e6105fb04f303f1202393f82120bab19bf85025592a0cd94ff0202293f82130"
    "6e4912688a42dbb203d17e33dbb2062b06d905fb04f303f12023002283f8212005fb04f303f1202393f8211093f82220"
    "91420ad093f82120d2b283f8222093f8212008212046fff7a7fa002f52d005fb04f303f1202393f820209ab993f82120"
    "42b993f823302bb904f1202393f81a31002b4ed040f2595398454add03212046fff74afb029bb3f5fa6f33d358236343"
    "03f1202393f8203063bb494b93f81422022a08d193f81532a34204d14a463146204603f071fa9bf85035dbb1414bd3f8"
    "0c1c5823634303f12023e14093f8210011f001014ff00a0218bf49469afbf2f2002868d193f82330b3fa83f35b092046"
    "fef7f8fb002c3ff474ae05b0bde8f04ffef73cba05fb04f303f1202300225a621ee65822624302f1202247f22f53916a"
    "994201d90421aae7516a994201d90221a5e7138eb2f84810927f0c2a1bb209b2a0d9c4f1000c002701200cf02c0c0ceb"
    "0002520002f12022b2f84ae017fa8ef7b2f830e00ffa8efe9e45b8bf138e128eb8bf1bb212b2d21a312a83dc01300d28"
    "e5d1b7f5ff5ffff47daf41f2873399420fdd5823634303f120231a8e12b2521a952a7ff76faf9b8f1bb25b1a312b7ff7"
    "69af012163e7002399e700bf46533350002200200000014008b54ff020231a68084b9a420bd14ff00053186a03f022fb"
    "054b93f81402431e5842584108bd0020fce700bf465333500022002073b54ff02022704b93f8cc3011686f4a9142dbb2"
    "40f0d6806d4a92f83420062ad4b240f0cf801d1e18bf0125582202fb05f101f1202191f8206006f0ff01002e40f08780"
    "b3fa83f35b095a4302f1202292f8201004291ed992f82020042ad1b27ad8c9b14ff0005301eb41011a6a594bc2f30a02"
    "03eb41016c460023b2f5c06f38bfcd5c03f1010328bf0025062b04f8015bf3d17be02b464f4a92f81412002900f09080"
    "92f815128b4240f08b8092f81432042b4bd092f81432032b31d192f816120129cbb205d092f81632022b14bf04230223"
    "4149062202fb03116c4611f8015b04f8015b013af9d1022b4fd13a4c0a2294f85732b3fbf2f3b3fbf2f102fb1133dbb2"
    "36495b5c8df8043094f85732b3fbf2f402fb1433dbb25b5c8df8053035e092f81432012b4ff000531b6a06d1c3f30023"
    "002b0cbf00230523cae7c3f30a03b3f5c06f34bf00230123f2e70323c0e7042986d92b464ff000520025126a0095c2f3"
    "0a02b2f5c06fadf804500ed2ab424ff09e038df80230a1f10501194b08bf1a24cb5c8df800408df803300023c15c03f1"
    "20220133142b82f8c010f7d16c460e23c25c14f8011b02f0010221f001010a4303f120210133142b81f8c020f0d10948"
    "02b070bd00040020465333500005002078af00080022002096af0008c4690008c5690008c020002000005000a000c800"
    "f000280168012003000028007000e00080013002c0022003000000000000263600ee2006bc9e26bc36066e361e000000"
    "2636008eee261e9ebc1e0000ceeebcbc00006e361a7600009a36361a00002636009e2676000000000000ffff"
    )
# heater watch and heater test: two more blocks
PARTS = {
    0x09000: (0x800, bytes.fromhex(
        "f8b5374b374e384f4ff6ff72a3f810223f252c0104f1006404f5fa342368b3425ad10c212046b847e368984254d12379"
        "632b51d9637922799a424dd86379822b4ad8237a022b47d8a379632b44d9e279a3799a4240d3e379822b3dd8637a022b"
        "3ad84ff020232268c3f800246268c3f80424a268c3f80824e268c3f80c242db20122a3f8105483f81224154b93f81222"
        "22b9822283f8042283f8052293f80422d2b283f8fb2093f80522d2b283f8fc2093f8122222b9822283f8062283f80722"
        "074b93f80622d2b283f8fb2193f80722d2b283f8fc21f8bd013d9ad2d5e700bf0022002048544c31a53900082de9f843"
        "564b93f81222002a78d093f81322022a74d8b3f81022120469d5504c504bc4f800320c214f48504b98474021c4f80c02"
        "0c4601390b0103f1006303f5fa331a685e689d68d86802ea06032b400340013356d072b6454b9847454b41f207309847"
        "402c55d14ff0ff350022930003f1006101f5f83103f1005303f508530968c3f86412d3f864320132342a05ea0305ecd1"
        "3848394b9847044600284dd1013537d0364f0646b00000f1005303f50853d3f86422013228d000f10060d3f8641200f5"
        "f830b84705460136342e1fd0002de9d02b4b984762b6214e23b2a6f8103275bb204601f06cf850b386f8135206e0b3f8"
        "100200b201f063f800288ed0bde8f883002995d10c46a4e70025dce7002ddfd1260106f16846134fdff86080dff86490"
        "06f5e8363968f019c0474f450546cfd004370028f6d0cbe705460024c8e796f813320133dbb2022b86f81332d6d90022"
        "bde8f8431021104600f05ebf0022002048544c3100240020a53900086d3e0008913d000800f00108d53d0008a93e0008"
        "ad3d00080c240020724bdfed736af3b403eb002270eee60a92f8fb4092f8fc2007ee102a93f8142207ee904af1ee046a"
        "022af8ee677ab8ee477a70eea00a30ee660a4fea002540f0a98093f81542231a5c425c41f5eec00af1ee10fa40f3a080"
        "f7ee006af4ee660af1ee10fac8bff0ee660a37eec76af0ee476a46ee206ab4eee60af1ee10fa06dd002900f09f80b0ee"
        "000a36eec00adfed516ab4ee660af1ee10fa48bfb0ee660af6ee006af4eee60af1ee10fa77dbb4ee670af7ee006af1ee"
        "10faf4eee60a48bff0ee407af1ee10fa10d577eec75ab0ee476a05eea06ab4eec06af1ee10fac2bf07eee00a76eee06a"
        "80ee267af4eec77af1ee10fad4bfb0ee470ab0ee670afceee77a324ecded017afceec07a9df80430cded017a71199df8"
        "042091f8fb70642b38bf64239a4238bf1a469f4203d191f8fc10914246d0711981f8fb3081f8fc20e4b396f855529d42"
        "28bf1d461f4900f5807601eb4606357194b391f85642944228bf144601eb400585f805420d18002485f8084285f80a42"
        "012581f8125281f813424ff47a7101fb03220c2102b0f0bc00f07ebe002459e7dfed0f0a65e7b4eec70af1ee10fa58bf"
        "b0ee470ab4ee670af1ee10fa48bff0ee407aa0e71d46c5e71446cfe702b0f0bc704700bf00220020cdcccc3e0000c842"
        "000000002de9f74f80464fea082404f1005404f50854019394f8fa30302b0846ddb214d100252b4604eb430101354e88"
        "24f81360b1f86260a1f860606119234491f8c0102f2dc9b283f8c010ebd14fea480303f10053009304eb450bb3f8ce31"
        "24f8153012b26319abf86020c0f3870283f8c0206b1cdbb284f8fa3004f054ff94ed3c7ad4ed3c7a30ee470a9fed7f7a"
        "40ee077a4ff000536f00c4ed3c7ad3f820a0b4f8fe301bb213b334f81520b4f8fe3012b21bb29a42bcbfe35ba4f8fe30"
        "b4f8fe30e25b1bb212b21333934206dbd4f8f4306e4aaaeb0303934202d90023a4f8fe30002384f8fa3003b0bde8f08f"
        "092dfadd1e2d2b46b8bf1e231e3bab4240f396806b1ea5f10d002e4634f8131034f8162009b212b29142c8bf1e46013b"
        "01d38342f2d104eb460c34f81620e15bbcf86030bbf860001bb200b21b1a142b4fea460912b209b2cfdc571a79000022"
        "02f1300334f81330bbf860001bb200b21b1a8b42c1dc531c9d4270d131460120a6f11e0e00296cdac821093ab34274da"
        "934272da34f809b0bcf860306d291bb20ffa8bfbb4bf32251925abeb030b04f0a5fe7f1b00fb0bfbbbeb072f9ddc394b"
        "c3f830a2009bc4f8f4a0b3f8ce31a4f8fe3035460027a6f10b03002d01dbab4255dd34f80930dfed307a1bb207ee103a"
        "002384f8fa3094f8fd30ff2b1fbf94f8fd300133dbb284f8fd3034f809200b2112b24046b8eec77a00f056fd761bb800"
        "90fbf6f027ee277a04f086fe0199f0ee400a4046b0ee470a03b0bde8f04ffbe5e21892f8c0201d2a7ff657af34f81320"
        "12b212f5004f3ff450af013357e71a467ee78e4590dc6518013995f8c0b08345c4bf95f8c000c0b284e7e518013b95f8"
        "c0e08e45bcbf95f8c010c9b27ee76219013d92f8c02017449fe700bfcdcc4c3edf93040000220020cdcccc3d2de9f843"
        "2c4eb6f86850adb21db900252846bde8f8834ff020231a68274b9a42f6d14ff00008444640f25517b6f8682007fa04f3"
        "92b21340e34026d04ff00009da0731d55823634303f1202393f82030042b18d809f10501204600f084fd09f101021121"
        "204600f0d9fc04f1005393f85035ebb9630003f10053b3f8ce311bb2b3f5167f14da08f101085cb1b8f1010fbed1ab0a"
        "bcd14ff0202393f81c31002bb5d0b5e70124c1e79b0809f10109c7e7204600f00bfde6e70001002046533350"
    )),
    0x0E000: (0x800, bytes.fromhex(
        "3a4bc2b270b583f815224ff0005204468000126ac3f82c2200f10050c3f82822c3f81c22c3f81822d0f87421126eb2f5"
        "fa7f04db042283f81422112070bd022283f8142203eb0421002283f8162283f8622283f85422c3f8202291f8fb50244e"
        "edb283f8555291f8fc50edb283f85652822581f8fc5081f8fb5081f8fd20610001f100510025b1f8ce11a3f85a12a3f8"
        "5812184bd3f80018174b994208bf174b174908bf1a55630103f1005303f5d15304f100521d70012382f8ae344ff00053"
        "1d6142f22833c0f8403596f8ac30dbb282f8503581200b4b9847204696f8ac200d21fcf711f82846a8e700bf00220020"
        "001000080010002001001bca3c1800204c05002019110008830003f100532de9f041d3f874311d6e824b93f8ac300446"
        "17466ff01d000a2202fb0300630003f100534ef65f2eb3f8ce617b4bd3f828228a1a72450ffa86fc1cd9c3f8281293f8"
        "5422102a6dd1002213465b0003f1005303f508530132b3f836e2a3f834e20f2af2d16d4b93f854e20ef2171e03eb4e03"
        "2ab29a80684bdff8ace1d3f818228a1a724540f2c58093f85422102a40f0c080b3f8342212b2aa1a072a00f3b980b3f8"
        "3422a84212b2a2eb050241dd072a3fdd0022c3f82022584bd3f82022002a4fd0d3f82022dff860e18a1a724548d903eb"
        "042292f8fd8008f0ff02b8f1000f2fd14d49134691f85442944230dc91f8542293fbf2f30a22193393fbf2f3454a92f8"
        "ac109942b8bf92f8ac30434adbb282f85732a842ccbf02200120bde8f041fcf75db893f854220132d2b283f8542298e7"
        "394bd3f82022002abdd1c3f82012bae7d3f83032cb1a73450ad90022c8e702f58c7401eb44040132a48803fa84f3c1e7"
        "2d4bb3f8582212b29445b8bfa3f85862b3f85a2212b29445c8bfa3f85a62b3f85a02b3f8583200b21bb2c31a022b01dc"
        "772f14d8204ba3f85a62a3f85862c3f82c1293f8622252b1002283f8622203eb0423a3f8f820a3f8fe60c3f8f410164b"
        "1648d3f82c228a1a82420bd993f862229ab9012283f8622203eb04234ff49672a3f8f8200c4b93f8622222b103eb0423"
        "002283f8fa20bde8f081d3f82c32084acb1a9342eed902212046fbf7b5ffe9e7a8424ce70010000800220020bf270900"
        "87d7090040771b007f4f120070b56c29a0eb01044fea84140d4694fbf0f40ddc8000fcf74bf80646a800fcf747f8331a"
        "1b0293fbf6f08442b8bf0446082cb8bf0824a4f1080070bd08b5fcf737f807ee900a9fed030af8ee677a27ee800a08bd"
        "0ad7a33a2de9f041914bdff8648293f8cc5098f8537003f5f053003d93f8142218bf0125022afcb2064607f00f074ad1"
        "4ff0005093f8151200248482c4825820cab2414301f1202191f8201021b98149b1f8681089b221b10520bde8f041fbf7"
        "7dbf02f1005191f8500540b9d3f818327948f31a834294bf03200420ede7c2f10052013292f8502502f0ff000ab10620"
        "e3e7d3f81832714af31a934201d90420dbe767b96e4b91f8502593f8ac309a4207d198f83430062b03d1bde8f08188f8"
        "53000320c9e793f81422032a23d193f8152202f1005292f8502552b993f8152258214a4302f1202292f8201001f0ff02"
        "11b15c4b00220be0002fded093f81512a942dad198f834100629d6d188f8532083f81422d1e793f81422042a08d1d3f8"
        "1832c31ab3f57a6fe3d2002fc5d0e0e74d4ad2f800184d4a9142bed193f81422012a48d193f815329d42d2d12846fbf7"
        "a9ff0028cdd098f855301bb198f85630002bc6d13f4ad2f81c3241f28731f31a8b42bed8002fa0d03d49002381f85330"
        "4ff000510b6114f00101c2f81c6202d082f8143291e714f0060f0fd0354b82f8141284f0020402221a71c4f340040122"
        "1a7483f83e40597119817ee792f817320133dbb2012b82f817327ff676af2846bde8f0414ce5274b1a79022a7ff46daf"
        "1a7c002a7ff469af93f83e306bb314f0020f3ff462af14f009047ff45eaf2846fbf750ff00283ff458af194b83f85340"
        "4ff000531c6103f5c0531c7183f83e406b0103f1005303f5d1531a78052a08bf1c700c4b012283f81422002283f81552"
        "83f81722c3f81c6237e714f0040fd0e700040020000100202f2d8900c767890000100008002200200010002001001bca"
        "000500200018002070b5052900f1005604464fea002506f508565bd8012969d0032903d941f2e1039a425fd101395d4b"
        "04290fd8dfe801f0620310261c0093f81422022a4ed193f81532a3424ad10320fbf74cfe00207ce004f1005292f85025"
        "002a3fd02b444ff4c872a3f8f820f1e74d4a1023b2f86810a3400b439bb2a2f86830e7e793f81422022a2dd003eb4401"
        "822281f8052204f5807103eb41010a71591981f8fc2081f8fb20002286f8082286f80a22b3f8101208045cbf012183f8"
        "1212384b0c2183f813222046374afbf71bfdbfe703203ce007203ae00f2038e0082036e0062034e0052032e00d2030e0"
        "00224de041f2e1039a42f7d12a4bb3f868309bb2002be7d14ff0202393f82020002ae3d193f87830002bdfd1244b93f8"
        "5020002ae0d193f85130002bdcd12046fbf780fe0028d3d01e4bd3f800281e4b9a4203d11d4b1b79002bc9d12046fff7"
        "57fc144b591991f8fb20d2b283f85c2291f8fc20d2b283f85d2296f80822d2b283f85e2296f80a22d2b283f85f2293f8"
        "1422022ab4d193f81522111b4a424a41d2b21d4483f8602295f8fd20d2b283f8612270bd002200200001002052fc0100"
        "000500200010002001001bca00180020"
    )),
}
# the version before the heater limit map, the heater watch and the heater test (V8.14.dev): recognized, stripped by step 3, replaced by step 4
OLD_CODE = bytes.fromhex(
    "00f008b800f00eb800f014b800f019b8ffffffff2de908500146002000f022f9bde808902de908500146012000f01af9"
    "bde8089008b500f029f9bde808400448004708b500f0fcfbbde80840e0e700007d420008f0b5002903464ff02c0281ea"
    "e17485b00270a4ebe174b8bf2d2201a9babf5a70981c013000230a460a27b4fbf7f607fb1645303501f8015b2546092d"
    "03f101033446f2d81a44034412f8011d00f8011b9842f9d105b0f0bd0a4a0b4b002818bf134618785a789b78000443ea"
    "022300f47020184340f271235843c00ba0f59c5008387047ce00002046000020f8b54ff020231546242283f8d4204622"
    "83f8d520502283f8d620472283f8d7204ff0005304460e461e48196afff7a2ff2146fff79fff3146fff79cff07462046"
    "fff7c4ff0a2690fbf6f13846fff792ff630003f10053a400b3f8ce1104f1005409b2fff787ffd4f8bc15c908fff782ff"
    "2946fff77fff03460d2203f8022b4670094a0a489a420cd249f64041d0f80048240604d512f8011bc0f80418f2e70139"
    "f4d1f8bdd8200020d42000200030014038b5124b124903449b0000f1005500221a6085f850250f4a002818bf0a460446"
    "11780d4a1a444ff4e1634b43c2f840350a490b4b812098470a4a0123a340c2f8103c782385f8623538bd00bf0e4b0010"
    "520700204d070020c8d3fedf4c050020191100080000014038b55824444304f12024cbb284f820304ff0005305461b6a"
    "e36294f82120fff763ff002384f821302846bde83840b3e70c4bd3f80c3cc340024613f0010010d04ff020231968084b"
    "994209d158235a4302f1202292f82000b0fa80f04009704701207047000001404653335038b5830003f100530c46c3f8"
    "bc150546fff7d8ff034b002808bf002443f8254038bd00bf382c01404ff000532de9f04f1e6abd494ff0202385b01a68"
    "8a4202d15a68b2420ad9b94a002143f8041b9342fbd14ff02023b44a5e601a604ff02023b34d5a685e60b31ab3f5fa6f"
    "28bf4ff4fa63dff8f4a201930024582707fb04f303f1202304f1005993f82030abb3a5f5dd73dff8a4b200221a809bf8"
    "533003f00f0899f85035002b00f0ad812046fff73dff9bf8543048ea0303f3b19d4b93f8cc30003b18bf0123a34216d1"
    "9a4991f83430062b11d15823634303f12023da6ab21ab2f57a7f08d9002281f85320204683f820200721fff7c1fe9af8"
    "ac308f488f49052203ebc303b3fbf2f38d4a92f84820012a18bf9af8ac2003f120030cbf1a46d2b2002c18bf01460878"
    "904284bfd2b20a7095f890139af8ac20914282bf9af8ac20d2b285f8902395f891239a4284bfdbb285f8913399f85025"
    "9af8ac309a4208d99af8ac307749dbb289f850358120764b984799f8503503f0ff08002b00f04b81002389f86235714b"
    "d3f80c3ce340db0700f141815823634303f1202301999a6a0a449a62d97f01f0ff0251b9986a40f6b731884205d90121"
    "d97720460521fff75bfe4ff020229368f31ab3f57a7f0ed307fb04f111442b88b1f864001b1a1bb2a1f866302b88a1f8"
    "643004b1966007fb04f202f1202292f8211001f0ff0391b1b2f866301bb2002b40f31b812b88b2f866201bb212b203eb"
    "820340f259529342d4bf002301234fea840bb8f1000f40f00a810023464a5bf80210994218bf4bf80230b3f5487f80f0"
    "1081dff81cc1012261463cf8020f834200f2058102f1ff3e01eb4e0c31f81ee0bcf810c001eb4201a0eb0e000a8aa3eb"
    "0e01a2eb0c024a43b2fbf0f2624407fb04f107ee102a01f12021d1ed047adfed2f6a9fed2f6a0393b8ee477a67eea66a"
    "57ee066a20469ded017a9fed2a6ab8eec77a27ee067a46ee877ac1ed047afff7bdfdb5f800b002900ffa8bfbb8f1000f"
    "00f0ca801bf5004f039b00f01e81b3ee097af4eec77af1ee10fa40f316810beb8b02c0eb420207ee102adfed176ab8ee"
    "c77a67eea67ab4eee77af1ee10fa40f104814a6a019802444a6223e0465333501c210020ce0100200004002000050020"
    "500700204b070020000700204c0500201911000800000140382c0140db4f463cf9b7cb3a6f12833a0100704100100008"
    "e0a8000807fb04f202f1202291690b449361938b01339bb29383536942f20f71f31a8b4279d9937f0c2b9ebf937f0133"
    "dbb2c4f1000c98bf937700210cf02c0c0b46013101eb0c025200634402f120225b0003f12023b2f830e0a3f830e0b2f8"
    "4a200c2992b2a3f84a20e9d15822624302f12022bdf90800a2f848009369918b89b2b3fbf1f39bb2a2f8623000239361"
    "9383566141e001243ae699f8623523b1714a0123a340c2f8103c43464fe607fb04f303f12023da7f42b10022da77b8f1"
    "000f03d006212046fff722fd07fb04f303f1202300229a62bfe60023efe620460293fff7b9fd00283ff4efae029b002b"
    "7ff4ebae0bf10053d3f8bc35e6e60132f3e64ff448720ae7c1f8248081f81e80c1f81880a1f81c804e6107fb04f303f1"
    "202393f82120bab199f85025592a0cd94ff0202293f821304c4912688a42dbb203d17e33dbb2062b06d95823634303f1"
    "2023002283f8212007fb04f303f1202393f8211093f8222091420ad093f82120d2b283f8222093f8212008212046fff7"
    "c7fcb8f1000f11d007fb04f303f1202393f8202052b993f82130abb140f259539b4511dd03212046fff73efd0235002c"
    "3ff471af05b0bde8f08f5822624302f12022002151621de75822624302f1202247f22f53916a994201d90421e3e7516a"
    "994201d90221dee7138eb2f84810927f0c2a1bb209b2d9d9c4f1000e4ff0000c01200ef02c0e0eeb0002520002f12022"
    "b2f84a801cfa88fcb2f830800ffa88f89845b8bf138e128eb8bf1bb212b2d21a312abbdc01300d28e5d1bcf5ff5fb5d3"
    "41f2873399420ddd5823634303f120231a8e12b2521a952aa8dd9b8f1bb25b1a312ba3dd01219ee70000014046533350"
    "30b54ff02022214b93f8cc301168204a9142dbb238d1003b18bf01235822534303f1202393f82030dab2013b032b2bd8"
    "184b93f83430062b26d14ff000531c6a0023c4f30a04c55c03f120210133142b81f8c050f7d102eb42030f4a02eb4302"
    "0e23c15cb4f5c06f34bf1578002501f00101294303f120250133142b85f8c01002f10102edd1054830bd00bf00040020"
    "465333500005002000a90008c020002000005000a000c800f000280168012003000028007000e00080013002c0022003"
    "000000000000263600ee2006bc9e26bc36066e361e0000002636008eee26ffff"
    )
SITES = {
    0x00D88: (bytes.fromhex("03490246"), bytes.fromhex("09f03ab9")),
    0x00E1C: (bytes.fromhex("03490246"), bytes.fromhex("09f0f2b8")),
    0x01C3E: (bytes.fromhex("30680088"), bytes.fromhex("08f0eff9")),
    0x04732: (bytes.fromhex("fff7a3fd"), bytes.fromhex("05f069fc")),
}


def _jump(at, to, call=False):
    """Thumb-2 b.w (or bl) at file offset at, to file offset to."""
    d = to - (at + 4)
    s, i1, i2 = (d >> 24) & 1, (d >> 23) & 1, (d >> 22) & 1
    return struct.pack("<HH", 0xF000 | s << 10 | (d >> 12) & 0x3FF,
                       (0xD000 if call else 0x9000) | (1 ^ i1 ^ s) << 13 | (1 ^ i2 ^ s) << 11 | (d >> 1) & 0x7FF)


def _target(buf, at, call=False):
    """Where the b.w or bl at file offset at goes (file offset), or None if it isn't one."""
    a, b = struct.unpack("<HH", bytes(buf[at:at + 4]))
    if a & 0xF800 != 0xF000 or b & 0xD000 != (0xD000 if call else 0x9000):
        return None
    s, j1, j2 = a >> 10 & 1, b >> 13 & 1, b >> 11 & 1
    d = s << 24 | (1 ^ j1 ^ s) << 23 | (1 ^ j2 ^ s) << 22 | (a & 0x3FF) << 12 | (b & 0x7FF) << 1
    return at + 4 + d - (s << 25)


def _parts(buf, new):
    return all(bytes(buf[o:o + n]) == (b if new else b"\xff" * len(b)) + b"\xff" * (n - len(b)) for o, (n, b) in PARTS.items())


def _is(buf, code, chains, sites):
    area = bytearray(buf[CODE_OFF:CODE_OFF + CODE_AREA])
    want = bytearray(code + b"\xff" * (CODE_AREA - len(code)))
    for site, entry, back, call in chains:
        if _target(buf, site, call) != entry or _target(buf, CODE_OFF + back) is None:
            return False
        area[back:back + 4] = want[back:back + 4] = b"\xff" * 4
    return area == want and all(bytes(buf[o:o + 4]) == (new if o in sites else old) for o, (old, new) in SITES.items())


def is_new(buf):
    return _is(buf, CODE, CHAINS, SITES) and _parts(buf, True)


def _is_old(buf):
    return _is(buf, OLD_CODE, CHAINS[:1], [o for o in SITES if o != FAULT_SITE]) and _parts(buf, False)


def is_patched(buf):
    return is_new(buf) or _is_old(buf)


def is_ready(buf):
    return (bytes(buf[CODE_OFF:CODE_OFF + CODE_AREA]) == b"\xff" * CODE_AREA
            and all(bytes(buf[o:o + 4]) == old for o, (old, new) in SITES.items())
            and _parts(buf, False) and all(_target(buf, site, call) is not None for site, entry, back, call in CHAINS))


def apply(buf):
    if is_new(buf):
        return buf
    strip(buf)                # an older version of them, if it's there
    if not is_ready(buf):
        raise SystemExit("  [X] Safety stops: unexpected bytes in this image. Nothing was changed.")
    for o, (old, new) in SITES.items():
        buf[o:o + 4] = new
    buf[CODE_OFF:CODE_OFF + len(CODE)] = CODE
    for o, (n, b) in PARTS.items():
        buf[o:o + len(b)] = b
    for site, entry, back, call in CHAINS:
        buf[CODE_OFF + back:CODE_OFF + back + 4] = _jump(CODE_OFF + back, _target(buf, site, call))
        buf[site:site + 4] = _jump(site, entry, call)
    return buf


def strip(buf):
    chains = CHAINS if is_new(buf) else CHAINS[:1] if _is_old(buf) else None
    if chains:
        for site, entry, back, call in chains:
            buf[site:site + 4] = _jump(site, _target(buf, CODE_OFF + back), call)
        for o, (old, new) in SITES.items():
            buf[o:o + 4] = old
        buf[CODE_OFF:CODE_OFF + CODE_AREA] = b"\xff" * CODE_AREA
        for o, (n, b) in PARTS.items():
            buf[o:o + n] = b"\xff" * n
    return buf


def without(buf):
    """A copy of buf with the safety stops taken out. Take them out before the other patches."""
    return strip(bytearray(buf))


def _cli(argv):
    path = argv[0]
    data = bytearray(open(path, "rb").read())
    was = is_new(data)
    apply(data)
    open(path, "wb").write(bytes(data))
    print("  " + NAME + ": " + ("already in this image." if was else "added."))
    return 0


if __name__ == "__main__":
    import os
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import kitlog
    kitlog.start()            # copies this run's output to the board's session_log.txt
    sys.exit(_cli(sys.argv[1:]))
