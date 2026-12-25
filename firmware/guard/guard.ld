MEMORY {
  FLASH (rx) : ORIGIN = 0x0800A000, LENGTH = 0x1000
  PART1 (rx) : ORIGIN = 0x08009000, LENGTH = 0x800
  PART2 (rx) : ORIGIN = 0x0800E000, LENGTH = 0x800
}
SECTIONS {
  .part1 : { *(.part1) } > PART1
  .part2 : { *(.part2) } > PART2
  .text : { KEEP(*(.entry)) *(.text*) *(.rodata*) } > FLASH
  /DISCARD/ : { *(.data*) *(.bss*) *(.comment) *(.ARM.*) *(.note*) }
}
