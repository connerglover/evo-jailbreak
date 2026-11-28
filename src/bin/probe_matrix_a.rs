//! Exchange a CSV matrix A..J with the OS guest through its native USB resource.

use std::{env, fs, ops::ControlFlow, path::Path};

use evo_core::{
    connect::Connect,
    connect_files::{decode_variable, encode_csv, CsvMode},
    Machine, NvState, StopReason,
};
use evo_image::{Bundle, Layout};

fn main() -> Result<(), Box<dyn std::error::Error>> {
    let args: Vec<String> = env::args().collect();
    if args.len() != 6 && args.len() != 7 {
        return Err(
            "usage: probe_matrix_a BUNDLE FLASH CSV STATE_OUT MATRIX_CBOR_OUT [A..J]".into(),
        );
    }
    let name = args.get(6).map(String::as_str).unwrap_or("A");
    if name.len() != 1 || !matches!(name.as_bytes()[0], b'A'..=b'J') {
        return Err("matrix name must be A..J".into());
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
            name: name.into(),
            rows: 0,
            columns: 0,
        },
        true,
    )?;
    let [request] = encoded.as_slice() else {
        return Err("matrix CSV did not encode one variable".into());
    };
    let mut progress = |_| ControlFlow::Continue(());
    let mut connect = Connect::new(&mut machine, &mut progress)?;
    connect.put("hh01/xfr/var?memtarget=1&policy=1", &request.bytes)?;
    let query = format!(
        "hh01/xfr/var?name=%EE%A0%{:02X}&type=6",
        0xa0 + name.as_bytes()[0] - b'A'
    );
    let response = connect.get(&query)?;
    let matrix = decode_variable(&response)?;
    if matrix.variable.name != name || matrix.variable.kind != 6 {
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
        "guest Matrix {}: {} bytes, archived={}, build={}",
        name,
        response.len(),
        matrix.variable.archived,
        bundle.metadata.build_version,
    );
    Ok(())
}
