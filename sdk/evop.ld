/* EVOP/1 executes at this fixed RAM address. The runner copies the whole
 * image on each launch, so initialized and zero-initialized writable data
 * can live after code in the same load image. No runtime relocations.
 */
ENTRY(evo_entry)
SECTIONS
{
  . = 0x20170040;
  .image : {
    KEEP(*(.text.evo_entry))
    *(.text*)
    *(.rodata*)
    . = ALIGN(4);
    *(.data*)
    *(.sdata*)
    __evop_bss_start = .;
    *(.bss*)
    *(.sbss*)
    *(COMMON)
    __evop_bss_end = .;
    . = ALIGN(2);
  }
  /DISCARD/ : { *(.comment*) *(.note*) *(.eh_frame*) *(.ARM.attributes*) }
}
ASSERT(ADDR(.image) == 0x20170040, "EVOP image moved")
