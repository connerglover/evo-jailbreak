ENTRY(shell_event)
SECTIONS
{
  . = 0x200ab000;
  .text : {
    KEEP(*(.text.shell_event))
    *(.text*)
    *(.rodata*)
  }
  /DISCARD/ : { *(.comment*) *(.ARM.exidx*) *(.ARM.attributes*) *(.eh_frame*) }
}
