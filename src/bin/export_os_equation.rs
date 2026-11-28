//! Export a type-7 Y1 resource from a saved Evo guest through USB.

use std::{env, error::Error, fs, ops::ControlFlow, path::Path};

use evo_core::{Machine, NvState, connect::Connect};
use evo_image::Layout;

fn main() -> Result<(), Box<dyn Error>> {
    let args: Vec<String> = env::args().collect();
    if args.len() != 5 {
        return Err("usage: export_os_equation FLASH STATE CBOR_OUT STATE_OUT".into());
    }
    let mut machine = Machine::from_nv(NvState::read_file(Path::new(&args[1]))?, &Layout::EVO_7_1)?;
    machine.load_state(&fs::read(&args[2])?)?;
    let mut progress = |_| ControlFlow::Continue(());
    let mut connect = Connect::new(&mut machine, &mut progress)?;
    let resource = connect.get("hh01/xfr/var?name=%EE%A1%80&type=7")?;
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
