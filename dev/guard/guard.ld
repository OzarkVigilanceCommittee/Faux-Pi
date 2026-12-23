MEMORY { FLASH (rx) : ORIGIN = 0x0800A000, LENGTH = 0x1000 }
SECTIONS {
  .text : { KEEP(*(.entry)) *(.text*) *(.rodata*) } > FLASH
  /DISCARD/ : { *(.data*) *(.bss*) *(.comment) *(.ARM.*) *(.note*) }
}
