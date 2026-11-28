//! Inspect the OS 7.1 Y-equation lookup and adjacent vector handles.

use std::{env, error::Error, fs, path::Path};

use evo_core::{Machine, NvState, StopReason};
use evo_image::Layout;

const RAM_START: u32 = 0x2000_0000;
const RAM_END: u32 = 0x2018_0000;
const LOOKUP: u32 = 0x0045_78e0;

fn word(machine: &Machine, address: u32) -> Option<u32> {
    machine.bus.peek(address, 4)
}

fn main() -> Result<(), Box<dyn Error>> {
    let args: Vec<String> = env::args().collect();
    if args.len() != 4 {
        return Err("usage: probe_os_equation_handle FLASH STATE Y_SLOT_1_TO_9".into());
    }
    let slot: u32 = args[3].parse()?;
    if !(1..=9).contains(&slot) {
        return Err("slot must be 1..9".into());
    }
    let mut machine = Machine::from_nv(NvState::read_file(Path::new(&args[1]))?, &Layout::EVO_7_1)?;
    machine.load_state(&fs::read(&args[2])?)?;
    let name_token = 0xe83f + slot;
    let objects: Vec<u32> = (RAM_START..RAM_END - 0x30)
        .step_by(4)
        .filter(|&at| {
            word(&machine, at) == Some(0x911) && word(&machine, at + 0x18) == Some(name_token)
        })
        .collect();
    let Some(&candidate) = objects.first() else {
        return Err("no Y object with observed type/name header".into());
    };
    let return_pc = machine.cpu.regs.pc;
    machine.cpu.regs.r[0] = candidate + 0x18;
    machine.cpu.regs.r[1] = 9;
    machine.cpu.regs.r[2] = 0;
    machine.cpu.regs.lr = return_pc | 1;
    machine.cpu.regs.pc = LOOKUP;
    machine.breakpoints.insert(return_pc);
    let stop = machine.run(10_000_000);
    if !matches!(stop, StopReason::Breakpoint { .. }) || machine.cpu.regs.pc != return_pc {
        return Err(format!("lookup did not return: {stop:?}").into());
    }
    let handle = machine.cpu.regs.r[0];
    let object = word(&machine, handle).ok_or("lookup returned unreadable handle")?;
    if !objects.contains(&object) || machine.resets != 0 {
        return Err(format!(
            "lookup returned other object 0x{object:08x}; candidates={objects:08x?}"
        )
        .into());
    }
    println!(
        "Y{slot} name=0x{name_token:04x} handle=0x{handle:08x} object=0x{object:08x} resets={}",
        machine.resets
    );
    for delta in [-16i32, -12, -8, -4, 0, 4, 8, 12, 16] {
        let at = handle.wrapping_add_signed(delta);
        if let Some(target) = word(&machine, at) {
            println!("handle{delta:+}=0x{at:08x} -> 0x{target:08x}");
        }
    }
    for offset in (0..0x38).step_by(4) {
        if let Some(value) = word(&machine, object + offset) {
            println!("object+0x{offset:02x} = 0x{value:08x}");
        }
    }
    Ok(())
}
