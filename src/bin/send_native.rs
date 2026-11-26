use std::{env, fs, ops::ControlFlow, path::Path};

use evo_core::{Machine, NvState, StopReason, connect::Connect, connect_files::prepare_native};
use evo_image::{Bundle, Layout};

fn main() -> Result<(), Box<dyn std::error::Error>> {
    let args: Vec<String> = env::args().collect();
    if args.len() != 5 {
        return Err("usage: send_native BUNDLE FLASH NATIVE_FILE STATE_OUT".into());
    }
    let bundle = Bundle::open(Path::new(&args[1]))?;
    let nv = NvState::read_file(Path::new(&args[2]))?;
    let mut machine = Machine::from_nv(nv, &Layout::EVO_7_1)?;
    let stop = machine.run(500_000_000);
    if !matches!(stop, StopReason::CycleLimit | StopReason::Idle) {
        return Err(format!("boot stopped: {stop:?}").into());
    }
    let file = prepare_native(&fs::read(&args[3])?, None, None)?;
    let mut progress = |_| ControlFlow::Continue(());
    let mut connect = Connect::new(&mut machine, &mut progress)?;
    connect.put("hh01/xfr/var?memtarget=1&policy=1", &file.bytes)?;
    connect.finish()?;
    machine.nv_state().write_file(Path::new(&args[2]))?;
    fs::write(&args[4], machine.save_state())?;
    println!("sent {} as {} via guest USB with OS {}", args[3], file.variable.name, bundle.metadata.build_version);
    Ok(())
}
