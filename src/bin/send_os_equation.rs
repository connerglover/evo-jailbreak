//! Send a previously exported Evo OS equation resource through guest USB.

use std::{env, error::Error, fs, ops::ControlFlow, path::Path};

use evo_core::{Machine, NvState, StopReason, connect::Connect};
use evo_image::Layout;

fn main() -> Result<(), Box<dyn Error>> {
    let args: Vec<String> = env::args().collect();
    if !(4..=6).contains(&args.len()) {
        return Err(
            "usage: send_os_equation FLASH RESOURCE_CBOR STATE_OUT [TARGET] [STATE_IN]".into(),
        );
    }
    let flash = Path::new(&args[1]);
    let mut machine = Machine::from_nv(NvState::read_file(flash)?, &Layout::EVO_7_1)?;
    if let Some(state) = args.get(5) {
        machine.load_state(&fs::read(state)?)?;
    } else {
        let stop = machine.run(1_250_000_000);
        if !matches!(stop, StopReason::CycleLimit | StopReason::Idle) {
            return Err(format!("guest boot stopped: {stop:?}").into());
        }
    }
    let resource = fs::read(&args[2])?;
    let mut progress = |_| ControlFlow::Continue(());
    let mut connect = Connect::new(&mut machine, &mut progress)?;
    let target = args.get(4).map(String::as_str).unwrap_or("0");
    if target != "0" && target != "1" {
        return Err("TARGET must be 0 or 1".into());
    }
    connect.put(
        &format!("hh01/xfr/var?memtarget={target}&policy=1"),
        &resource,
    )?;
    connect.finish()?;
    machine.nv_state().write_file(flash)?;
    fs::write(&args[3], machine.save_state())?;
    println!(
        "sent {} bytes; guest resets={}",
        resource.len(),
        machine.resets
    );
    Ok(())
}
