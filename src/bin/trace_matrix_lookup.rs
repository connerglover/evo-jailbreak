//! Stop at the first guest read of a controlled Matrix A Archive payload.

use std::{env, fs, ops::ControlFlow, path::Path};

use evo_core::{
    AccessDir, Machine, NvState, StopReason, WatchKinds, WatchRange,
    connect::{Connect, ConnectError},
};
use evo_image::Layout;

const MATRIX_DATA: &[u8] = &[
    0xe5, 0x00, 0xe5, 0x00, 0x04, 0x00, 0x01, 0x00, 0x1f, 0x00, 0x03, 0x00, 0x01, 0x00, 0x1f, 0x00,
    0xd9, 0x00, 0xe5, 0x00, 0x02, 0x00, 0x01, 0x00, 0x1f, 0x00, 0x01, 0x00, 0x01, 0x00, 0x1f, 0x00,
    0xd9, 0x00, 0xd9, 0x00, 0x00, 0x00, 0x00, 0x00,
];

fn main() -> Result<(), Box<dyn std::error::Error>> {
    let args: Vec<String> = env::args().collect();
    if args.len() != 4 {
        return Err("usage: trace_matrix_lookup MATRIX_A_FLASH FLASH_OUT STATE_OUT".into());
    }
    let flash = fs::read(&args[1])?;
    let matches: Vec<_> = flash
        .windows(MATRIX_DATA.len())
        .enumerate()
        .filter_map(|(position, bytes)| (bytes == MATRIX_DATA).then_some(position))
        .collect();
    let [position] = matches.as_slice() else {
        return Err("controlled 1-4 Matrix A payload is absent or duplicated".into());
    };
    let address = u32::try_from(position.checked_sub(16).ok_or("payload is before flash")?)?;
    println!("controlled Archive payload: guest address=0x{address:08x}");
    let nv = NvState::read_file(Path::new(&args[1]))?;
    let mut machine = Machine::from_nv(nv, &Layout::EVO_7_1)?;
    let stop = machine.run(500_000_000);
    if !matches!(stop, StopReason::CycleLimit | StopReason::Idle) {
        return Err(format!("guest boot stopped: {stop:?}").into());
    }
    machine.set_watchpoints(vec![WatchRange {
        start: address,
        len: u32::try_from(MATRIX_DATA.len())?,
        kinds: WatchKinds {
            read: true,
            ..WatchKinds::default()
        },
    }])?;
    let mut progress = |_| ControlFlow::Continue(());
    let mut connect = Connect::new(&mut machine, &mut progress)?;
    let hit: Result<(), Box<dyn std::error::Error>> = match connect
        .get("hh01/xfr/var?name=%EE%A0%A0&type=6")
    {
        Err(ConnectError::GuestStopped(StopReason::Watchpoint {
            addr,
            dir: AccessDir::Read,
            pc,
            value,
        })) => {
            if addr != address || value & 0xff != u32::from(MATRIX_DATA[0]) {
                return Err(format!("unexpected first Archive read at 0x{addr:08x}").into());
            }
            println!("matrix Archive read: pc=0x{pc:08x} addr=0x{addr:08x} value=0x{value:08x}");
            Ok(())
        }
        Ok(_) => Err("matrix GET completed without reading the watched Archive payload".into()),
        Err(error) => Err(format!("matrix GET stopped elsewhere: {error:?}").into()),
    };
    let trace = connect.__test_recent_trace();
    drop(connect);
    hit?;
    for line in trace {
        println!("{line}");
    }
    println!(
        "cpu sp=0x{:08x} lr=0x{:08x}",
        machine.cpu.regs.sp(),
        machine.cpu.regs.lr
    );
    machine.nv_state().write_file(Path::new(&args[2]))?;
    fs::write(&args[3], machine.save_state())?;
    Ok(())
}
