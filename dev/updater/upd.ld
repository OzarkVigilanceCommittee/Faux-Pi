MEMORY { FLASH (rx) : ORIGIN = 0x0801D800, LENGTH = 0x1800  RAM (rw) : ORIGIN = 0x20004000, LENGTH = 0x2000 }
SECTIONS {
  .text : { KEEP(*(.head)) KEEP(*(.entry)) *(.text*) *(.rodata*) } > FLASH
  .bss (NOLOAD) : { _bss = .; *(.bss*) *(COMMON) _ebss = .; } > RAM
  /DISCARD/ : { *(.data*) *(.comment) *(.ARM.*) *(.note*) }
}
