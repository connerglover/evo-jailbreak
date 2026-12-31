//! Trace the OS's RAM AppVar registration during a disposable USB transfer.
//! The watch address must be measured from a successful matching fixture.
//! Never connects to a physical calculator.

use std::{env, fs, ops::ControlFlow, path::Path};
use evo_core::{
    Machine, NvState, StopReason, WatchKinds, WatchRange,
    connect::Connect,
    connect_files::prepare_native,
};
use evo_image::Layout;

fn snapshot(machine: &Machine, phase: &str, outcome: &str) {
    let r = &machine.cpu.regs;
    println!("phase={phase} outcome={outcome} pc={:#010x} lr={:#010x} r0={:#010x} r1={:#010x} r2={:#010x} r3={:#010x} r4={:#010x} r5={:#010x} r6={:#010x} r7={:#010x} r8={:#010x} r9={:#010x} r10={:#010x} r11={:#010x} r12={:#010x}",
             r.pc, r.lr, r.r[0], r.r[1], r.r[2], r.r[3], r.r[4], r.r[5], r.r[6], r.r[7], r.r[8], r.r[9], r.r[10], r.r[11], r.r[12]);
    let sp = r.sp();
    print!("sp={sp:#010x} stack");
    for offset in (0..128).step_by(4) {
        let word = machine.bus.peek(sp + offset, 4).unwrap_or(0xffff_ffff);
        print!(" {word:#010x}");
    }
    println!();
    for step in machine.recent_trace() {
        println!("{step}");
    }
}

fn main() -> Result<(), Box<dyn std::error::Error>> {
    let args: Vec<String> = env::args().collect();
    let [_, flash_path, file_path, watch_text] = args.as_slice() else {
        return Err("usage: emu_trace_appvar_import FLASH APPVAR WATCH_HEX".into());
    };
    let watch = u32::from_str_radix(watch_text.trim_start_matches("0x"), 16)?;
    if watch < 0x2010_0000 || watch > 0x2017_fffc || watch & 3 != 0 {
        return Err("watch address is outside aligned heap RAM".into());
    }
    let nv = NvState::read_file(Path::new(flash_path))?;
    let mut machine = Machine::from_nv(nv, &Layout::EVO_7_1)?;
    let boot_cycles = env::var("EVO_TRACE_BOOT_CYCLES")
        .ok().map(|value| value.parse::<u64>()).transpose()?
        .unwrap_or(500_000_000);
    let stop = machine.run(boot_cycles);
    if !matches!(stop, StopReason::CycleLimit | StopReason::Idle) {
        return Err(format!("boot stopped: {stop:?}").into());
    }
    let file = prepare_native(&fs::read(file_path)?, None, None)?;
    if file.variable.kind != 8 || file.variable.archived {
        return Err("fixture must be a RAM AppVar".into());
    }
    if env::var_os("EVO_TRACE_WARMUP").is_some() {
        let mut warmup_progress = |_| ControlFlow::Continue(());
        Connect::new(&mut machine, &mut warmup_progress)?.finish()?;
        let stop = machine.run(100_000_000);
        if !matches!(stop, StopReason::CycleLimit | StopReason::Idle) {
            return Err(format!("warmup stopped: {stop:?}").into());
        }
    }
    machine.set_watchpoints(vec![WatchRange {
        start: watch,
        len: 4,
        kinds: WatchKinds { write: true, ..WatchKinds::default() },
    }])?;
    if let Ok(break_text) = env::var("EVO_TRACE_BREAK") {
        let address = u32::from_str_radix(break_text.trim_start_matches("0x"), 16)? & !1;
        machine.breakpoints.insert(address);
    }
    let mut progress = |_| ControlFlow::Continue(());
    let connection = Connect::new(&mut machine, &mut progress);
    if connection.is_err() {
        let error = connection.err().expect("checked error");
        snapshot(&machine, "connect", &error.to_string());
        return Ok(());
    }
    let mut connect = connection.expect("checked success");
    let outcome = connect.put("hh01/xfr/var?memtarget=0&policy=1", &file.bytes);
    // Preserve the watchpoint stop before Connect::drop advances guest time.
    std::mem::forget(connect);
    snapshot(&machine, "put", &format!("{outcome:?}"));
    Ok(())
}
