//! Export a type-7 Y-equation resource from a saved Evo guest through USB.

use std::{env, error::Error, fs, ops::ControlFlow, path::Path};

use evo_core::{Machine, NvState, connect::Connect};
use evo_image::Layout;

fn main() -> Result<(), Box<dyn Error>> {
    let args: Vec<String> = env::args().collect();
    if args.len() != 5 && args.len() != 6 {
        return Err("usage: export_os_equation FLASH STATE CBOR_OUT STATE_OUT [Y1..Y9]".into());
    }
    let mut machine = Machine::from_nv(NvState::read_file(Path::new(&args[1]))?, &Layout::EVO_7_1)?;
    machine.load_state(&fs::read(&args[2])?)?;
    let mut progress = |_| ControlFlow::Continue(());
    let mut connect = Connect::new(&mut machine, &mut progress)?;
    let slot = if let Some(value) = args.get(5) {
        let slot = value
            .strip_prefix('Y')
            .ok_or("equation name must be Y1..Y9")?;
        let slot: u8 = slot.parse()?;
        if !(1..=9).contains(&slot) {
            return Err("equation name must be Y1..Y9".into());
        }
        slot
    } else {
        1
    };
    let uri = format!("hh01/xfr/var?name=%EE%A1%{:02X}&type=7", 0x7f + slot);
    let resource = connect.get(&uri)?;
    connect.finish()?;
    fs::write(&args[3], &resource)?;
    machine.nv_state().write_file(Path::new(&args[1]))?;
    fs::write(&args[4], machine.save_state())?;
    println!(
        "exported {} bytes; guest resets={}",
        resource.len(),
        machine.resets
    );
    Ok(())
}
