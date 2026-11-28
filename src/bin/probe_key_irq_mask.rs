//! Replay a saved FlowEVO splash state with the OS matrix IRQ masked during one key hold.

use std::{env, error::Error, fs, path::Path};

use evo_core::{Key, Machine, NvState, StopReason};
use evo_image::Layout;

fn main() -> Result<(), Box<dyn Error>> {
    let args: Vec<String> = env::args().collect();
    if args.len() != 6 {
        return Err("usage: probe_key_irq_mask FLASH STATE KEY mask|control STATE_OUT".into());
    }
    let flash = Path::new(&args[1]);
    let mut machine = Machine::from_nv(NvState::read_file(flash)?, &Layout::EVO_7_1)?;
    machine.load_state(&fs::read(&args[2])?)?;
    let key = Key::from_name(&args[3]).ok_or("unknown calculator key")?;
    let mask = match args[4].as_str() {
        "mask" => true,
        "control" => false,
        _ => return Err("expected mask or control".into()),
    };
    let enabled_before = machine.cpu.scs.nvic.is_enabled(13);
    let active_before = machine.cpu.scs.nvic.is_active(13);
    if !enabled_before || active_before {
        return Err("source state does not have an enabled, inactive matrix IRQ 13".into());
    }
    if mask {
        machine.cpu.scs.nvic.set_enabled(13, false);
    }
    machine.set_key(key, true);
    let hold = machine.run(evo_core::CPU_HZ / 20);
    let pending_after_hold = machine.cpu.scs.nvic.is_pending(13);
    machine.set_key(key, false);
    if mask {
        machine.cpu.scs.nvic.set_enabled(13, true);
    }
    let stop = if matches!(hold, StopReason::CycleLimit) {
        machine.run(300_000_000)
    } else {
        hold
    };
    machine.nv_state().write_file(flash)?;
    fs::write(&args[5], machine.save_state())?;
    println!("mode={} irq13_before={enabled_before} irq13_active_before={active_before} irq13_pending_after_hold={pending_after_hold} irq13_after={} hold={hold:?} stop={stop:?} aircr_resets={}",
             args[4], machine.cpu.scs.nvic.is_enabled(13), machine.resets);
    println!(
        "pc=0x{:08x} cycles={}",
        machine.cpu.regs.pc, machine.sched.now
    );
    if !matches!(stop, StopReason::CycleLimit) {
        return Err("replay stopped before cycle budget".into());
    }
    Ok(())
}
