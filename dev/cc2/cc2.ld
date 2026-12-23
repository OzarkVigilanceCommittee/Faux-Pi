MEMORY { FLASH (rx) : ORIGIN = 0x08009800, LENGTH = 0x800 }
SECTIONS {
  .text : { KEEP(*(.entry)) *(.text*) *(.rodata*) } > FLASH
  /DISCARD/ : { *(.data*) *(.bss*) *(.comment) *(.ARM.*) *(.note*) }
}
