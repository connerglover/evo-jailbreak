//! Disposable emulator helper for a native RAM AppVar fixture.
//! Never connects to a physical calculator.

use std::{env, fs, ops::ControlFlow, path::Path};

use evo_core::{
    Machine, NvState, StopReason,
    connect::Connect,
    connect_files::prepare_native,
};
use evo_image::{Bundle, Layout};

fn main() -> Result<(), Box<dyn std::error::Error>> {
    let args: Vec<String> = env::args().collect();
    let [_, bundle_path, flash_path, file_path, state_path, ..] = args.as_slice() else {
        return Err("usage: emu_ram_appvar_transfer BUNDLE FLASH APPVAR STATE_OUT [STATE_IN]".into());
    };
    if args.len() != 5 && args.len() != 6 {
        return Err("expected four or five arguments".into());
    }
    let bundle = Bundle::open(Path::new(bundle_path))?;
    let nv = NvState::read_file(Path::new(flash_path))?;
    let mut machine = Machine::from_nv(nv, &Layout::EVO_7_1)?;
    if let Some(previous) = args.get(5) {
        machine.load_state(&fs::read(previous)?)?;
    }
    let stop = machine.run(500_000_000);
    if !matches!(stop, StopReason::CycleLimit | StopReason::Idle) {
        return Err(format!("boot stopped: {stop:?}").into());
    }
    let file = prepare_native(&fs::read(file_path)?, None, None)?;
    if file.variable.kind != 8 || file.variable.archived {
        return Err("fixture must be a RAM AppVar".into());
    }
    let mut progress = |_| ControlFlow::Continue(());
    let mut connect = Connect::new(&mut machine, &mut progress)?;
    let sent = connect.put("hh01/xfr/var?memtarget=0&policy=1", &file.bytes);
    let finished = connect.finish();
    machine.nv_state().write_file(Path::new(flash_path))?;
    fs::write(state_path, machine.save_state())?;
    sent?;
    finished?;
    println!("sent {} type=8 to guest RAM with OS {}", file.variable.name,
             bundle.metadata.build_version);
    Ok(())
}
