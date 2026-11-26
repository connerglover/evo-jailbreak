//! Stop after the first guest write to one word in a saved emulator run.

use std::{env, error::Error, fs, path::Path};

use evo_core::{Key, Machine, NvState, StopReason, WatchKinds, WatchRange};
use evo_image::Layout;

fn main() -> Result<(), Box<dyn Error>> {
    let args: Vec<String> = env::args().collect();
    if args.len() != 5 {
        return Err("usage: watch_guest_write FLASH STATE WORD_ADDRESS STATE_OUT".into());
    }
    let flash = Path::new(&args[1]);
    let mut machine = Machine::from_nv(NvState::read_file(flash)?, &Layout::EVO_7_1)?;
    machine.load_state(&fs::read(&args[2])?)?;
    let address = u32::from_str_radix(args[3].trim_start_matches("0x"), 16)?;
    machine.set_watchpoints(vec![WatchRange {
        start: address,
        len: 4,
        kinds: WatchKinds { read: false, write: true, exec: false },
    }])?;
    let enter = Key::from_name("enter").ok_or("enter key unavailable")?;
    machine.set_key(enter, true);
    let mut stop = machine.run(evo_core::CPU_HZ / 20); // 50 ms hold
    machine.set_key(enter, false);
    if matches!(stop, StopReason::CycleLimit) {
        stop = machine.run(evo_core::CPU_HZ); // one second after release
    }
    machine.nv_state().write_file(flash)?;
    fs::write(&args[4], machine.save_state())?;
    println!("{stop:?}");
    if !matches!(stop, StopReason::Watchpoint { .. }) {
        return Err("no guest write reached the watched word".into());
    }
    Ok(())
}
