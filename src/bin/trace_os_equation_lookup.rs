//! Stop when the guest USB export first reads a controlled Y1 token record.

use std::{env, fs, ops::ControlFlow, path::Path};

use evo_core::{
    AccessDir, Machine, NvState, StopReason, WatchKinds, WatchRange,
    connect::{Connect, ConnectError},
};
use evo_image::Layout;

const Y1_DATA: &[u8] = &[
    0x17, 0xe8, 0x2c, 0xe4, 0x03, 0xe4, 0x28, 0xe4, 0x02, 0xe4, 0x00, 0x00,
];

fn main() -> Result<(), Box<dyn std::error::Error>> {
    let args: Vec<String> = env::args().collect();
    if args.len() != 5 && (args.len() != 6 || args[5] != "--entry") {
        return Err(
            "usage: trace_os_equation_lookup FLASH STATE FLASH_OUT STATE_OUT [--entry]".into(),
        );
    }
    let mut machine = Machine::from_nv(NvState::read_file(Path::new(&args[1]))?, &Layout::EVO_7_1)?;
    machine.load_state(&fs::read(&args[2])?)?;
    let addresses: Vec<_> = (0x2000_0000u32..0x2018_0000 - Y1_DATA.len() as u32)
        .filter(|&address| {
            Y1_DATA.iter().enumerate().all(|(offset, &value)| {
                machine.bus.peek(address + offset as u32, 1) == Some(u32::from(value))
            })
        })
        .collect();
    let [address] = addresses.as_slice() else {
        return Err(format!("controlled Y1 record absent or ambiguous: {addresses:#x?}").into());
    };
    let watched_name = *address - 20;
    let entry = args.len() == 6;
    if entry {
        machine.breakpoints.insert(0x003b_c0a4);
    } else {
        machine.set_watchpoints(vec![WatchRange {
            start: watched_name,
            len: 4,
            kinds: WatchKinds {
                read: true,
                ..WatchKinds::default()
            },
        }])?;
    }
    let mut progress = |_| ControlFlow::Continue(());
    let mut connect = Connect::new(&mut machine, &mut progress)?;
    let hit: Result<(), Box<dyn std::error::Error>> =
        match connect.get("hh01/xfr/var?name=%EE%A1%80&type=7") {
            Err(ConnectError::GuestStopped(StopReason::Breakpoint { .. })) if entry => {
                println!("lookup entry reached");
                Ok(())
            }
            Err(ConnectError::GuestStopped(StopReason::Watchpoint {
                addr,
                dir: AccessDir::Read,
                pc,
                value,
            })) if addr == watched_name => {
                println!("Y1 name read pc=0x{pc:08x} addr=0x{addr:08x} value=0x{value:08x}");
                Ok(())
            }
            Ok(_) => Err("Y1 export completed without reading watched name".into()),
            Err(error) => Err(format!("Y1 export stopped elsewhere: {error:?}").into()),
        };
    let trace = connect.__test_recent_trace();
    drop(connect);
    hit?;
    for line in trace {
        println!("{line}");
    }
    println!(
        "sp=0x{:08x} lr=0x{:08x}",
        machine.cpu.regs.sp(),
        machine.cpu.regs.lr
    );
    if entry {
        for index in 0..4 {
            let value = machine.cpu.regs.r[index];
            let memory: Vec<_> = (0..16)
                .map(|offset| machine.bus.peek(value.wrapping_add(offset), 1))
                .collect();
            println!("r{index}=0x{value:08x} bytes={memory:02x?}");
        }
    }
    machine.nv_state().write_file(Path::new(&args[3]))?;
    fs::write(&args[4], machine.save_state())?;
    Ok(())
}
