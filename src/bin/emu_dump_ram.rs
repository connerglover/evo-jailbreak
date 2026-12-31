//! Inspect SRAM in a disposable emulator save state. No USB or hardware access.

use std::{env, fs, path::Path};
use evo_core::{Machine, NvState};
use evo_image::Layout;

fn main() -> Result<(), Box<dyn std::error::Error>> {
    let args: Vec<String> = env::args().collect();
    let [_, flash_path, state_path, output_path] = args.as_slice() else {
        return Err("usage: emu_dump_ram FLASH STATE OUTPUT".into());
    };
    let nv = NvState::read_file(Path::new(flash_path))?;
    let mut machine = Machine::from_nv(nv, &Layout::EVO_7_1)?;
    machine.load_state(&fs::read(state_path)?)?;
    let ram = machine.bus.region_bytes("sram").ok_or("SRAM is unmapped")?;
    fs::write(output_path, ram)?;
    Ok(())
}
