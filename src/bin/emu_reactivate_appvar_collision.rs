//! Reanimate one OS-created retired Archive AppVar in a disposable emulator.
//! This creates a collision control the ordinary transfer policies disallow.
//! Never connects to a physical calculator.

use std::{env, fs, path::Path};
use evo_core::{Machine, NvState};
use evo_image::Layout;

fn main() -> Result<(), Box<dyn std::error::Error>> {
    let args: Vec<String> = env::args().collect();
    let [_, flash_path, state_path, header_text, output_state] = args.as_slice() else {
        return Err("usage: emu_reactivate_appvar_collision FLASH STATE HEADER_HEX STATE_OUT".into());
    };
    let header = u32::from_str_radix(header_text.trim_start_matches("0x"), 16)?;
    if header < 0x0068_0200 || header > 0x00ff_ffd4 || header & 3 != 0 {
        return Err("Archive header address is invalid".into());
    }
    let nv = NvState::read_file(Path::new(flash_path))?;
    let mut machine = Machine::from_nv(nv, &Layout::EVO_7_1)?;
    machine.load_state(&fs::read(state_path)?)?;
    let peek = |offset: u32, width: u8| machine.bus.peek(header + offset, width);
    if peek(0, 4) != Some(0x2345_5432)
        || peek(4, 1) != Some(0)
        || peek(12, 4) != Some(10)
        || peek(16, 4) != Some(500)
    {
        return Err("retired OS AppVar header differs".into());
    }
    let tokens = [0xe804, 0x007a, 0xe803, 0x0063, 0xe812, 0x0061, 0x0076, 0x0065];
    for (index, token) in tokens.iter().enumerate() {
        if peek(28 + index as u32 * 2, 2) != Some(*token) {
            return Err("EzDcSave Archive name tokens differ".into());
        }
    }
    if !machine.bus.poke(header + 4, 1, 255)
        || machine.bus.peek(header + 4, 1) != Some(255)
    {
        return Err("debug status reactivation failed".into());
    }
    machine.nv_state().write_file(Path::new(flash_path))?;
    fs::write(output_state, machine.save_state())?;
    println!("reactivated one OS-created EzDcSave Archive record at {header:#010x}");
    Ok(())
}
