//! Call the OS 7.1 Y-equation lookup in a saved guest state without USB.

use std::{env, error::Error, fs, path::Path};

use evo_core::{Machine, NvState, StopReason};
use evo_image::Layout;

const Y1_DATA: [u8; 12] = [
    0x17, 0xe8, 0x2c, 0xe4, 0x03, 0xe4, 0x28, 0xe4, 0x02, 0xe4, 0x00, 0x00,
];
const LOOKUP: u32 = 0x0045_78e0;

fn read_byte(machine: &Machine, address: u32) -> Option<u8> {
    machine.bus.peek(address, 1).map(|value| value as u8)
}

fn read_word(machine: &Machine, address: u32) -> Option<u32> {
    machine.bus.peek(address, 4)
}

fn main() -> Result<(), Box<dyn Error>> {
    let args: Vec<String> = env::args().collect();
    if args.len() != 3 {
        return Err("usage: probe_os_equation_lookup FLASH STATE".into());
    }
    let mut machine = Machine::from_nv(NvState::read_file(Path::new(&args[1]))?, &Layout::EVO_7_1)?;
    machine.load_state(&fs::read(&args[2])?)?;
    let matches: Vec<_> = (0x2000_0014u32..0x2018_0000 - Y1_DATA.len() as u32)
        .filter(|&address| {
            read_word(&machine, address - 20) == Some(0x0000_e840)
                && Y1_DATA.iter().enumerate().all(|(offset, &byte)| {
                    read_byte(&machine, address + offset as u32) == Some(byte)
                })
        })
        .collect();
    let [data_address] = matches.as_slice() else {
        return Err(format!("controlled Y1 data absent or ambiguous: {matches:#x?}").into());
    };
    let name_address = *data_address - 20;
    if read_word(&machine, name_address) != Some(0x0000_e840) {
        return Err("controlled Y1 name not adjacent to data".into());
    }

    let return_pc = machine.cpu.regs.pc;
    machine.cpu.regs.r[0] = name_address;
    machine.cpu.regs.r[1] = 9;
    machine.cpu.regs.r[2] = 0;
    machine.cpu.regs.lr = return_pc | 1;
    machine.cpu.regs.pc = LOOKUP;
    machine.breakpoints.insert(return_pc);
    let stop = machine.run(10_000_000);
    if !matches!(stop, StopReason::Breakpoint { .. }) || machine.cpu.regs.pc != return_pc {
        return Err(format!(
            "lookup did not return: {stop:?}, pc={:08x}",
            machine.cpu.regs.pc
        )
        .into());
    }

    let handle = machine.cpu.regs.r[0];
    let object = read_word(&machine, handle).ok_or("lookup returned unreadable handle")?;
    let token_count = read_word(&machine, object + 0x28).ok_or("missing token count")?;
    let bytes: Option<Vec<_>> = (0..Y1_DATA.len())
        .map(|offset| read_byte(&machine, object + 0x2c + offset as u32))
        .collect();
    if read_word(&machine, object + 0x18) != Some(0x0000_e840)
        || token_count != 6
        || bytes.as_deref() != Some(Y1_DATA.as_slice())
        || object + 0x2c != *data_address
        || machine.resets != 0
    {
        return Err(format!("lookup object disagrees with controlled Y1: handle={handle:08x} object={object:08x} tokens={token_count} bytes={bytes:02x?} resets={}", machine.resets).into());
    }
    println!(
        "lookup=0x{LOOKUP:08x} handle=0x{handle:08x} object=0x{object:08x} data=0x{data_address:08x} tokens={token_count} guest resets={}",
        machine.resets
    );
    Ok(())
}
