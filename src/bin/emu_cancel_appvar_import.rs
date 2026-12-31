//! Cancel a native AppVar USB transfer in a disposable emulator state.
//! This is transport rollback research, never a physical-device tool.

use std::{env, fs, ops::ControlFlow, path::Path};
use evo_core::{Machine, NvState, StopReason, connect::{Connect, Phase},
               connect_files::prepare_native};
use evo_image::Layout;

fn main() -> Result<(), Box<dyn std::error::Error>> {
    let args: Vec<String> = env::args().collect();
    let [_, flash_path, file_path, state_path, cutoff_text] = args.as_slice() else {
        return Err("usage: emu_cancel_appvar_import FLASH APPVAR STATE_OUT CUTOFF|before-b".into());
    };
    let before_b = cutoff_text == "before-b";
    let cutoff = if before_b { 0 } else { cutoff_text.parse::<usize>()? };
    if !before_b && (cutoff == 0 || cutoff > 4096) {
        return Err("cutoff outside diagnostic bound".into());
    }
    let nv = NvState::read_file(Path::new(flash_path))?;
    let mut machine = Machine::from_nv(nv, &Layout::EVO_7_1)?;
    let stop = machine.run(500_000_000);
    if !matches!(stop, StopReason::CycleLimit | StopReason::Idle) {
        return Err(format!("boot stopped: {stop:?}").into());
    }
    let file = prepare_native(&fs::read(file_path)?, None, None)?;
    if file.variable.kind != 8 || file.variable.archived || file.bytes.len() < cutoff {
        return Err("fixture must be a RAM AppVar at least as large as cutoff".into());
    }
    let mut seen = 0;
    let mut progress = |event: evo_core::connect::Progress| {
        if before_b && event.phase == Phase::Finishing &&
                event.detail.as_deref().is_some_and(|detail| detail.starts_with("TX B ")) {
            return ControlFlow::Break(());
        }
        if event.phase == Phase::Sending {
            seen = seen.max(event.transferred);
            if !before_b && seen >= cutoff {
                return ControlFlow::Break(());
            }
        }
        ControlFlow::Continue(())
    };
    let mut connect = Connect::new(&mut machine, &mut progress)?;
    let result = connect.put("hh01/xfr/var?memtarget=0&policy=1", &file.bytes);
    if !matches!(result, Err(evo_core::connect::ConnectError::Cancelled)) {
        return Err(format!("expected cancelled transfer, got {result:?}").into());
    }
    let finish = connect.finish();
    machine.nv_state().write_file(Path::new(flash_path))?;
    fs::write(state_path, machine.save_state())?;
    println!("cancelled_after={seen} total={} finish={finish:?}", file.bytes.len());
    Ok(())
}
