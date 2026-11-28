//! Stop after the first guest write to one word in a saved emulator run.

use std::{env, error::Error, fs, path::Path};

use evo_core::{Key, Machine, NvState, StopReason, WatchKinds, WatchRange};
use evo_image::Layout;

fn main() -> Result<(), Box<dyn Error>> {
    let args: Vec<String> = env::args().collect();
    if args.len() != 5 && args.len() != 6 {
        return Err(
            "usage: watch_guest_write FLASH STATE WORD_ADDRESS STATE_OUT [KEY|none]".into(),
        );
    }
    let flash = Path::new(&args[1]);
    let mut machine = Machine::from_nv(NvState::read_file(flash)?, &Layout::EVO_7_1)?;
    machine.load_state(&fs::read(&args[2])?)?;
    let address = u32::from_str_radix(args[3].trim_start_matches("0x"), 16)?;
    machine.set_watchpoints(vec![WatchRange {
        start: address,
        len: 4,
        kinds: WatchKinds {
            read: false,
            write: true,
            exec: false,
        },
    }])?;
    let key_name = args.get(5).map(String::as_str).unwrap_or("enter");
    let stop = if key_name == "none" {
        machine.run(evo_core::CPU_HZ)
    } else {
        let key = Key::from_name(key_name).ok_or("unknown calculator key")?;
        machine.set_key(key, true);
        let mut stop = machine.run(evo_core::CPU_HZ / 20); // 50 ms hold
        machine.set_key(key, false);
        if matches!(stop, StopReason::CycleLimit) {
            stop = machine.run(evo_core::CPU_HZ); // one second after release
        }
        stop
    };
    machine.nv_state().write_file(flash)?;
    fs::write(&args[4], machine.save_state())?;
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
    if !matches!(stop, StopReason::Watchpoint { .. }) {
        return Err("no guest write reached the watched word".into());
    }
    Ok(())
}
