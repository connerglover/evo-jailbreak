use std::{env, fs, ops::ControlFlow, path::Path};

use evo_core::{Machine, NvState, StopReason, connect::Connect, connect_files::encode_python};
use evo_image::{Bundle, Layout};

fn main() -> Result<(), Box<dyn std::error::Error>> {
    let args: Vec<String> = env::args().collect();
    if !(args.len() == 6 || (args.len() == 7 && args[6] == "--archive")) {
        return Err("usage: evo-jailbreak BUNDLE FLASH PYTHON_SOURCE CALC_NAME STATE_OUT [--archive]".into());
    }
    let archived = args.len() == 7;
    let bundle = Bundle::open(Path::new(&args[1]))?;
    let nv = NvState::read_file(Path::new(&args[2]))?;
    let mut machine = Machine::from_nv(nv, &Layout::EVO_7_1)?;
    let stop = machine.run(500_000_000);
    if !matches!(stop, StopReason::CycleLimit | StopReason::Idle) {
        return Err(format!("boot stopped: {stop:?}").into());
    }
    let file = encode_python(&args[4], &fs::read(&args[3])?, archived)?;
    let mut progress = |_| ControlFlow::Continue(());
    let mut connect = Connect::new(&mut machine, &mut progress)?;
    let destination = if archived { "hh01/xfr/var?memtarget=1&policy=1" }
        else { "hh01/xfr/var?memtarget=0&policy=1" };
    connect.put(destination, &file.bytes)?;
    connect.finish()?;
    machine.nv_state().write_file(Path::new(&args[2]))?;
    fs::write(&args[5], machine.save_state())?;
    println!(
        "sent {} as {} to {} via guest USB with OS {}",
        args[3], file.variable.name, if archived { "Archive" } else { "RAM" },
        bundle.metadata.build_version
    );
    Ok(())
}
