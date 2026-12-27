use std::{env, fs, ops::ControlFlow, path::Path};

use evo_core::{
    Machine, NvState, StopReason,
    connect::Connect,
    connect_files::{encode_python, parse_directory, prepare_native},
};
use evo_image::{Bundle, Layout};

fn main() -> Result<(), Box<dyn std::error::Error>> {
    let args: Vec<String> = env::args().collect();
    if !(args.len() == 6
        || (args.len() == 7
            && matches!(
                args[6].as_str(),
                "--archive" | "--app-file" | "--app-directory" | "--app-export"
            )))
    {
        return Err("usage: evo-jailbreak BUNDLE FLASH SOURCE CALC_NAME STATE_OUT [--archive|--app-file|--app-directory|--app-export]".into());
    }
    let app_file = args.get(6).is_some_and(|flag| flag == "--app-file");
    let app_directory = args.get(6).is_some_and(|flag| flag == "--app-directory");
    let app_export = args.get(6).is_some_and(|flag| flag == "--app-export");
    let archived = args.len() == 7;
    let bundle = Bundle::open(Path::new(&args[1]))?;
    let nv = NvState::read_file(Path::new(&args[2]))?;
    let mut machine = Machine::from_nv(nv, &Layout::EVO_7_1)?;
    let stop = machine.run(500_000_000);
    if !matches!(stop, StopReason::CycleLimit | StopReason::Idle) {
        return Err(format!("boot stopped: {stop:?}").into());
    }
    if app_directory {
        let mut progress = |_| ControlFlow::Continue(());
        let mut connect = Connect::new(&mut machine, &mut progress)?;
        let listing = connect.get("hh01/inf/res?name=directory&gotohome=1")?;
        connect.finish()?;
        let entries = parse_directory(&listing)?;
        for entry in &entries {
            println!(
                "{} type={} archived={}",
                entry.name, entry.kind, entry.archived
            );
        }
        fs::write(&args[3], listing)?;
        fs::write(&args[5], machine.save_state())?;
        return Ok(());
    }
    if app_export {
        let name = args[4].to_ascii_uppercase();
        if name.is_empty() || name.len() > 8 || !name.bytes().all(|byte| byte.is_ascii_uppercase())
        {
            return Err("--app-export requires a 1-8 letter app name".into());
        }
        let encoded_name: String = name
            .bytes()
            .flat_map(|byte| {
                let token = char::from_u32(0xe800 + u32::from(byte - b'A')).unwrap();
                token
                    .to_string()
                    .into_bytes()
                    .into_iter()
                    .map(|part| format!("%{part:02X}"))
            })
            .collect();
        let mut progress = |_| ControlFlow::Continue(());
        let mut connect = Connect::new(&mut machine, &mut progress)?;
        let result = connect.get(&format!("hh01/xfr/var?name={encoded_name}&type=11"));
        let finish_result = connect.finish();
        machine.nv_state().write_file(Path::new(&args[2]))?;
        fs::write(&args[5], machine.save_state())?;
        let file = result?;
        finish_result?;
        fs::write(&args[3], &file)?;
        println!("exported {name} app: {} bytes", file.len());
        return Ok(());
    }
    let file = if app_file {
        let file = prepare_native(&fs::read(&args[3])?, None, None)?;
        if file.variable.kind != 11 || !file.variable.archived {
            return Err("--app-file requires an archived native App (type 11)".into());
        }
        file
    } else {
        encode_python(&args[4], &fs::read(&args[3])?, archived)?
    };
    let mut progress = |event: evo_core::connect::Progress| {
        if app_file && let Some(detail) = event.detail {
            eprintln!("{detail}");
        }
        ControlFlow::Continue(())
    };
    let mut connect = Connect::new(&mut machine, &mut progress)?;
    let destination = if archived {
        "hh01/xfr/var?memtarget=1&policy=1"
    } else {
        "hh01/xfr/var?memtarget=0&policy=1"
    };
    let put_result = connect.put(destination, &file.bytes);
    if app_file && put_result.is_err() {
        for step in connect.__test_recent_trace() {
            eprintln!("{step}");
        }
    }
    let finish_result = connect.finish();
    machine.nv_state().write_file(Path::new(&args[2]))?;
    fs::write(&args[5], machine.save_state())?;
    put_result?;
    finish_result?;
    println!(
        "sent {} as {} to {} via guest USB with OS {}",
        args[3],
        file.variable.name,
        if archived { "Archive" } else { "RAM" },
        bundle.metadata.build_version
    );
    Ok(())
}
