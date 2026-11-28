//! Stop before one guest instruction after a calculator key press.

use std::{env, error::Error, fs, path::Path};

use evo_core::{Key, Machine, NvState, StopReason, WatchKinds, WatchRange};
use evo_image::Layout;

fn main() -> Result<(), Box<dyn Error>> {
    let args: Vec<String> = env::args().collect();
    if args.len() != 6 && args.len() != 7 {
        return Err(
            "usage: trace_guest_break FLASH STATE BREAK_ADDRESS KEY STATE_OUT [MAX_CYCLES]".into(),
        );
    }
    let flash = Path::new(&args[1]);
    let mut machine = Machine::from_nv(NvState::read_file(flash)?, &Layout::EVO_7_1)?;
    machine.load_state(&fs::read(&args[2])?)?;
    let watch = args[3]
        .strip_prefix("watch:")
        .map(|value| u32::from_str_radix(value.trim_start_matches("0x"), 16))
        .transpose()?;
    let address = u32::from_str_radix(
        args[3]
            .strip_prefix("watch:")
            .unwrap_or(&args[3])
            .trim_start_matches("0x"),
        16,
    )?;
    let max_cycles = if let Some(value) = args.get(6) {
        value.parse::<u64>()?
    } else {
        evo_core::CPU_HZ
    };
    if watch.is_some() {
        machine.set_watchpoints(vec![WatchRange {
            start: address,
            len: 4,
            kinds: WatchKinds {
                write: true,
                ..WatchKinds::default()
            },
        }])?;
    } else {
        machine.breakpoints.insert(address);
    }
    let stop = if args[4] == "none" {
        machine.run(max_cycles)
    } else {
        let key = Key::from_name(&args[4]).ok_or("unknown calculator key")?;
        machine.set_key(key, true);
        let mut stop = machine.run(evo_core::CPU_HZ / 20);
        machine.set_key(key, false);
        if matches!(stop, StopReason::CycleLimit) {
            stop = machine.run(max_cycles);
        }
        stop
    };
    machine.nv_state().write_file(flash)?;
    fs::write(&args[5], machine.save_state())?;
    println!("{stop:?}");
    println!("guest resets={}", machine.resets);
    println!(
        "pc=0x{:08x} sp=0x{:08x} lr=0x{:08x}",
        machine.cpu.regs.pc,
        machine.cpu.regs.sp(),
        machine.cpu.regs.lr
    );
    println!(
        "r0=0x{:08x} r1=0x{:08x} r2=0x{:08x} r3=0x{:08x}",
        machine.cpu.regs.r[0], machine.cpu.regs.r[1], machine.cpu.regs.r[2], machine.cpu.regs.r[3]
    );
    for line in machine.recent_trace() {
        println!("{line}");
    }
    if !(matches!(stop, StopReason::Breakpoint { .. }) && watch.is_none()
        || matches!(stop, StopReason::Watchpoint { .. }) && watch.is_some())
    {
        return Err("guest did not reach requested stop".into());
    }
    Ok(())
}
