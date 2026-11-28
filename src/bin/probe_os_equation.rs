//! Inspect a guest-created Y1 equation in RAM and export it through guest USB.

use std::{env, fs, ops::ControlFlow, path::Path};

use evo_core::{Machine, NvState, connect::Connect};
use evo_image::Layout;

const Y1_DATA: &[u8] = &[
    0x17, 0xe8, 0x2c, 0xe4, 0x03, 0xe4, 0x28, 0xe4, 0x02, 0xe4, 0x00, 0x00,
];
const RAM_START: u32 = 0x2000_0000;
const RAM_END: u32 = 0x2018_0000;

fn matches(machine: &Machine) -> Vec<u32> {
    (RAM_START..RAM_END - Y1_DATA.len() as u32)
        .filter(|&address| {
            machine.bus.peek(address, 1) == Some(u32::from(Y1_DATA[0]))
                && Y1_DATA.iter().enumerate().all(|(offset, &value)| {
                    machine.bus.peek(address + offset as u32, 1) == Some(u32::from(value))
                })
        })
        .collect()
}

fn around(machine: &Machine, address: u32) -> String {
    (address - 32..address + Y1_DATA.len() as u32 + 32)
        .map(|at| format!("{:02x}", machine.bus.peek(at, 1).unwrap_or(0)))
        .collect::<Vec<_>>()
        .join(" ")
}

fn main() -> Result<(), Box<dyn std::error::Error>> {
    let args: Vec<String> = env::args().collect();
    if args.len() != 5 {
        return Err("usage: probe_os_equation FLASH STATE CBOR_OUT STATE_OUT".into());
    }
    let flash = Path::new(&args[1]);
    let mut machine = Machine::from_nv(NvState::read_file(flash)?, &Layout::EVO_7_1)?;
    machine.load_state(&fs::read(&args[2])?)?;
    let before = matches(&machine);
    println!("Y1 token matches before USB: {before:#x?}");
    for address in before.iter().take(8) {
        println!("before 0x{address:08x}: {}", around(&machine, *address));
    }
    let mut progress = |_| ControlFlow::Continue(());
    let mut connect = Connect::new(&mut machine, &mut progress)?;
    let response = connect.get("hh01/xfr/var?name=%EE%A1%80&type=7")?;
    connect.finish()?;
    let after = matches(&machine);
    println!("Y1 token matches after USB: {after:#x?}");
    for address in after.iter().take(8) {
        println!("after  0x{address:08x}: {}", around(&machine, *address));
    }
    println!(
        "guest resets={} export bytes={}",
        machine.resets,
        response.len()
    );
    fs::write(&args[3], response)?;
    fs::write(&args[4], machine.save_state())?;
    Ok(())
}
