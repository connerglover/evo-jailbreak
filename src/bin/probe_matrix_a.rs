//! Exchange a 2x2 Matrix A with the OS guest through its native USB resource.

use std::{env, fs, ops::ControlFlow, path::Path};

use evo_core::{
    Machine, NvState, StopReason,
    connect::Connect,
    connect_files::{CsvMode, decode_variable, encode_csv},
};
use evo_image::{Bundle, Layout};

fn main() -> Result<(), Box<dyn std::error::Error>> {
    let args: Vec<String> = env::args().collect();
    if args.len() != 6 {
        return Err("usage: probe_matrix_a BUNDLE FLASH CSV STATE_OUT MATRIX_CBOR_OUT".into());
    }
    let bundle = Bundle::open(Path::new(&args[1]))?;
    if bundle.metadata.build_version != "7.1.0.4421" {
        return Err("Matrix A probe requires OS build 4421".into());
    }
    let nv = NvState::read_file(Path::new(&args[2]))?;
    let mut machine = Machine::from_nv(nv, &Layout::EVO_7_1)?;
    let stop = machine.run(500_000_000);
    if !matches!(stop, StopReason::CycleLimit | StopReason::Idle) {
        return Err(format!("guest boot stopped: {stop:?}").into());
    }
    let csv = fs::read_to_string(&args[3])?;
    let encoded = encode_csv(
        &csv,
        CsvMode::Matrix {
            name: "A".into(),
            rows: 2,
            columns: 2,
        },
        true,
    )?;
    let [request] = encoded.as_slice() else {
        return Err("matrix CSV did not encode one variable".into());
    };
    let mut progress = |_| ControlFlow::Continue(());
    let mut connect = Connect::new(&mut machine, &mut progress)?;
    connect.put("hh01/xfr/var?memtarget=1&policy=1", &request.bytes)?;
    let response = connect.get("hh01/xfr/var?name=%EE%A0%A0&type=6")?;
    let matrix = decode_variable(&response)?;
    if matrix.variable.name != "A" || matrix.variable.kind != 6 {
        return Err(format!("guest returned unexpected variable: {:?}", matrix.variable).into());
    }
    connect.finish()?;
    if machine.resets != 0 {
        return Err(format!(
            "guest reset {} times during Matrix A transfer",
            machine.resets
        )
        .into());
    }
    machine.nv_state().write_file(Path::new(&args[2]))?;
    fs::write(&args[4], machine.save_state())?;
    fs::write(&args[5], &response)?;
    println!(
        "guest Matrix A: {} bytes, archived={}, build={}",
        response.len(),
        matrix.variable.archived,
        bundle.metadata.build_version,
    );
    Ok(())
}
