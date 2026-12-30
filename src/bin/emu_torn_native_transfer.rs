//! Emulator-only USB cancellation after an acknowledged Kermit data packet.
//!
//! This binary cannot access a physical serial port. Its flash input and output
//! are explicit disposable file paths supplied by the caller.

use std::{env, fs, ops::ControlFlow, path::Path};

use evo_core::{
    Machine, NvState, StopReason,
    connect::{Connect, ConnectError, Phase},
    connect_files::prepare_native,
};
use evo_image::{Bundle, Layout};

fn main() -> Result<(), Box<dyn std::error::Error>> {
    let args: Vec<String> = env::args().collect();
    if args.len() != 6 {
        return Err("usage: emu_torn_native_transfer BUNDLE FLASH WRAPPER STATE_OUT MIN_BYTES".into());
    }
    let threshold: usize = args[5].parse()?;
    if threshold == 0 {
        return Err("MIN_BYTES must be positive".into());
    }
    let bundle = Bundle::open(Path::new(&args[1]))?;
    let nv = NvState::read_file(Path::new(&args[2]))?;
    let mut machine = Machine::from_nv(nv, &Layout::EVO_7_1)?;
    let stop = machine.run(500_000_000);
    if !matches!(stop, StopReason::CycleLimit | StopReason::Idle) {
        return Err(format!("boot stopped: {stop:?}").into());
    }
    let file = prepare_native(&fs::read(&args[3])?, None, None)?;
    if !file.variable.archived || file.variable.kind != 15 {
        return Err("wrapper must be an archived Python variable".into());
    }
    if threshold >= file.bytes.len() {
        return Err("MIN_BYTES must be below wrapper data length".into());
    }
    let mut stopped_at = 0;
    let mut progress = |p: evo_core::connect::Progress| {
        if p.phase == Phase::Sending && p.transferred >= threshold {
            stopped_at = p.transferred;
            ControlFlow::Break(())
        } else {
            ControlFlow::Continue(())
        }
    };
    let mut connect = Connect::new(&mut machine, &mut progress)?;
    let result = connect.put("hh01/xfr/var?memtarget=1&policy=1", &file.bytes);
    drop(connect); // Simulate physical USB detachment rather than Kermit Z/B.
    if !matches!(result, Err(ConnectError::Cancelled)) || stopped_at == 0 {
        return Err(format!("transfer did not stop after data: {result:?}").into());
    }
    // Let the guest observe USB detach before persisting the disposable image.
    let stop = machine.run(10_000_000);
    if !matches!(stop, StopReason::CycleLimit | StopReason::Idle) {
        return Err(format!("guest stopped after detach: {stop:?}").into());
    }
    machine.nv_state().write_file(Path::new(&args[2]))?;
    fs::write(&args[4], machine.save_state())?;
    println!("cancelled {} after {} of {} data bytes", file.variable.name,
             stopped_at, file.bytes.len());
    let _ = bundle; // Bundle::open validates the same signed OS input as the sender.
    Ok(())
}
