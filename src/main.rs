use std::{env, fs, ops::ControlFlow, path::Path};

use evo_core::{
    Machine, NvState, StopReason, WatchKinds, WatchRange,
    connect::Connect,
    connect_files::{encode_python, parse_directory, prepare_native},
};
use evo_image::{Bundle, Layout};

fn main() -> Result<(), Box<dyn std::error::Error>> {
    let args: Vec<String> = env::args().collect();
    let valid_mode = |value: &str| {
        matches!(value, "--archive" | "--app-file" | "--native-file"
            | "--ram-list-file" | "--app-directory" | "--app-export"
            | "--list-export-from-state" | "--delete-python"
            | "--delete-native" | "--package-file")
    };
    let state_in = match args.as_slice() {
        [_, _, _, _, _, _] => None,
        [_, _, _, _, _, _, mode] if valid_mode(mode) => None,
        [_, _, _, _, _, _, flag, path] if flag == "--state-in" => Some(path.as_str()),
        [_, _, _, _, _, _, mode, flag, path]
            if valid_mode(mode) && mode != "--list-export-from-state" && flag == "--state-in" =>
        {
            Some(path.as_str())
        }
        _ => return Err("usage: evo-jailbreak BUNDLE FLASH SOURCE CALC_NAME STATE_OUT [--archive|--app-file|--native-file|--ram-list-file|--app-directory|--app-export|--list-export-from-state|--delete-python|--delete-native|--package-file] [--state-in STATE]".into()),
    };
    let app_file = args.get(6).is_some_and(|flag| flag == "--app-file");
    let native_file = args.get(6).is_some_and(|flag| flag == "--native-file");
    let ram_list_file = args.get(6).is_some_and(|flag| flag == "--ram-list-file");
    let app_directory = args.get(6).is_some_and(|flag| flag == "--app-directory");
    let app_export = args.get(6).is_some_and(|flag| flag == "--app-export");
    let list_export = args.get(6).is_some_and(|flag| flag == "--list-export-from-state");
    let delete_python = args.get(6).is_some_and(|flag| flag == "--delete-python");
    let delete_native = args.get(6).is_some_and(|flag| flag == "--delete-native");
    let package_file = args.get(6).is_some_and(|flag| flag == "--package-file");
    let archived = args
        .get(6)
        .is_some_and(|flag| matches!(flag.as_str(), "--archive" | "--app-file" | "--native-file"));
    let bundle = Bundle::open(Path::new(&args[1]))?;
    let nv = NvState::read_file(Path::new(&args[2]))?;
    let mut machine = Machine::from_nv(nv, &Layout::EVO_7_1)?;
    if let Some(path) = state_in {
        machine.load_state(&fs::read(path)?)?;
    } else if list_export {
        machine.load_state(&fs::read(&args[5])?)?;
    }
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
    if delete_native {
        let file = prepare_native(&fs::read(&args[3])?, None, None)?;
        let tokens = &file.variable.token_name;
        if !file.variable.archived || tokens.is_empty() || tokens.len() > 32 || tokens.len() % 4 != 0 {
            return Err("--delete-native requires an archived variable with 1-8 name tokens".into());
        }
        let encoded_name: String = tokens
            .as_bytes()
            .chunks_exact(4)
            .map(|digits| {
                let token = u16::from_str_radix(std::str::from_utf8(digits).unwrap(), 16)?;
                let character = char::from_u32(u32::from(token)).ok_or("invalid variable name token")?;
                Ok::<String, Box<dyn std::error::Error>>(character
                    .to_string()
                    .into_bytes()
                    .into_iter()
                    .map(|part| format!("%{part:02X}"))
                    .collect())
            })
            .collect::<Result<Vec<_>, _>>()?
            .concat();
        let mut progress = |_| ControlFlow::Continue(());
        let mut connect = Connect::new(&mut machine, &mut progress)?;
        let result = connect.put(
            &format!("hh01/del/var?name={encoded_name}&type={}", file.variable.kind),
            &[0],
        );
        let finish_result = connect.finish();
        machine.nv_state().write_file(Path::new(&args[2]))?;
        fs::write(&args[5], machine.save_state())?;
        result?;
        finish_result?;
        println!("deleted native variable {} through guest USB", file.variable.name);
        return Ok(());
    }
    if delete_python {
        let name = args[4].to_ascii_uppercase();
        if name.is_empty() || name.len() > 8 || !name.bytes().all(|byte| byte.is_ascii_uppercase())
        {
            return Err("--delete-python requires a 1-8 letter Python variable name".into());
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
        let result = connect.put(&format!("hh01/del/var?name={encoded_name}&type=15"), &[0]);
        let finish_result = connect.finish();
        machine.nv_state().write_file(Path::new(&args[2]))?;
        fs::write(&args[5], machine.save_state())?;
        result?;
        finish_result?;
        println!("deleted Python variable {name} through guest USB");
        return Ok(());
    }
    if app_export || list_export {
        let name = args[4].to_ascii_uppercase();
        if name.is_empty() || name.len() > 8 || !name.bytes().all(|byte| byte.is_ascii_uppercase())
        {
            return Err("export requires a 1-8 letter variable name".into());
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
        let kind = if list_export { 1 } else { 11 };
        let result = connect.get(&format!("hh01/xfr/var?name={encoded_name}&type={kind}"));
        let finish_result = connect.finish();
        if !list_export {
            machine.nv_state().write_file(Path::new(&args[2]))?;
            fs::write(&args[5], machine.save_state())?;
        }
        let mut file = result?;
        finish_result?;
        if list_export {
            // WebTILP appends this XOR checksum to the native CBOR response.
            // Keep the emulator artifact in the same .8xl2 shape as hardware.
            let adjusted = file.len().saturating_sub(3);
            let mut words = adjusted >> 1;
            if adjusted & 1 != 0 && words != 0 {
                words -= 1;
            }
            let mut checksum = 0u16;
            for pair in file[..words * 2].chunks_exact(2) {
                checksum ^= u16::from_le_bytes([pair[0], pair[1]]);
            }
            file.extend_from_slice(&checksum.to_be_bytes());
        }
        fs::write(&args[3], &file)?;
        println!("exported {name} {}: {} bytes", if list_export { "list" } else { "app" }, file.len());
        return Ok(());
    }
    if package_file {
        if let Ok(address) = env::var("EVO_PACKAGE_BREAK") {
            for address in address.split(',') {
                let address = u32::from_str_radix(address.trim_start_matches("0x"), 16)? & !1;
                machine.breakpoints.insert(address);
            }
        }
        if let Ok(spec) = env::var("EVO_PACKAGE_WATCH_READ") {
            let (address, length) = spec.split_once(':').unwrap_or((&spec, "1"));
            let address = u32::from_str_radix(address.trim_start_matches("0x"), 16)?;
            let length = u32::from_str_radix(length.trim_start_matches("0x"), 16)?;
            machine.set_watchpoints(vec![WatchRange {
                start: address,
                len: length,
                kinds: WatchKinds {
                    read: true,
                    ..WatchKinds::default()
                },
            }])?;
        }
        let mut transferred = 0;
        let mut last_tx = String::new();
        let mut last_event = String::new();
        let mut progress = |event: evo_core::connect::Progress| {
            transferred = event.transferred;
            if let Some(detail) = event.detail {
                if detail.starts_with("TX ") {
                    last_tx = detail.clone();
                }
                last_event = detail;
            }
            ControlFlow::Continue(())
        };
        let mut connect = Connect::new(&mut machine, &mut progress)?;
        let uri = env::var("EVO_PACKAGE_URI").unwrap_or_else(|_| {
            format!(
                "hh01/upd/pkg?bundle=1&prodnum=23&version={}",
                bundle.metadata.build_version
            )
        });
        let result = connect.put(&uri, &fs::read(&args[3])?);
        if result.is_err()
            && (env::var_os("EVO_PACKAGE_BREAK").is_some()
                || env::var_os("EVO_PACKAGE_WATCH_READ").is_some())
        {
            let (pc, r0, r1, r2, r4, r12) = connect.__test_regs();
            eprintln!(
                "guest transfer stop pc={pc:#010x} r0={r0:#010x} r1={r1:#010x} r2={r2:#010x} r4={r4:#010x} r12={r12:#010x}"
            );
            if env::var_os("EVO_PACKAGE_WATCH_READ").is_some() {
                for step in connect.__test_recent_trace() {
                    eprintln!("{step}");
                }
            }
        }
        let finish_result = connect.finish();
        if result.is_err() {
            eprintln!("package rejected after {transferred} bytes; {last_tx}; {last_event}");
        }
        machine.nv_state().write_file(Path::new(&args[2]))?;
        fs::write(&args[5], machine.save_state())?;
        result?;
        finish_result?;
        println!("sent package through guest USB update resource");
        return Ok(());
    }
    let file = if app_file || native_file || ram_list_file {
        let file = prepare_native(&fs::read(&args[3])?, None, None)?;
        if app_file && (file.variable.kind != 11 || !file.variable.archived) {
            return Err("--app-file requires an archived native App (type 11)".into());
        }
        if native_file && !file.variable.archived {
            return Err("--native-file requires an archived native variable".into());
        }
        if ram_list_file && (file.variable.kind != 1 || file.variable.archived) {
            return Err("--ram-list-file requires a RAM native list (type 1)".into());
        }
        file
    } else {
        encode_python(&args[4], &fs::read(&args[3])?, archived)?
    };
    // Emulator research only: step past the first App transfer gate to locate
    // the next check. Restore the original signed flash bytes before writing
    // the disposable flash file; this is not a guest-reachable exploit.
    let debug_gate_original = if app_file && env::var_os("EVO_APP_DEBUG_GATE_PATCH").is_some() {
        let original = machine
            .bus
            .peek(0x003b_0794, 4)
            .ok_or("App gate is unmapped")?;
        if original != 0x4924_b570 || !machine.bus.poke(0x003b_0794, 4, 0x4770_2001) {
            return Err("unexpected App gate bytes or emulator patch refused".into());
        }
        eprintln!("emulator debug patch active at 0x003b0794; will restore before flash save");
        Some(original)
    } else {
        None
    };
    // Emulator research only: suppress the branch that explicitly rejects
    // internal type 18 after the general Archive check. Restore it before
    // persisting flash, just like the first debug gate above.
    let debug_second_gate_original =
        if app_file && env::var_os("EVO_APP_DEBUG_SECOND_GATE_PATCH").is_some() {
            let original = machine
                .bus
                .peek(0x004e_06e6, 2)
                .ok_or("second App gate is unmapped")?;
            if original != 0xd056 || !machine.bus.poke(0x004e_06e6, 2, 0xbf00) {
                return Err("unexpected second App gate bytes or emulator patch refused".into());
            }
            eprintln!("emulator debug patch active at 0x004e06e6; will restore before flash save");
            Some(original)
        } else {
            None
        };
    if app_file {
        if let Ok(address) = env::var("EVO_APP_BREAK") {
            for address in address.split(',') {
                let address = u32::from_str_radix(address.trim_start_matches("0x"), 16)? & !1;
                machine.breakpoints.insert(address);
            }
        }
        if let Ok(spec) = env::var("EVO_APP_WATCH_READ") {
            let (address, length) = spec.split_once(':').unwrap_or((&spec, "1"));
            let address = u32::from_str_radix(address.trim_start_matches("0x"), 16)?;
            let length = u32::from_str_radix(length.trim_start_matches("0x"), 16)?;
            machine.set_watchpoints(vec![WatchRange {
                start: address,
                len: length,
                kinds: WatchKinds {
                    read: true,
                    ..WatchKinds::default()
                },
            }])?;
        }
    }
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
    if app_file
        && put_result.is_err()
        && (env::var_os("EVO_APP_BREAK").is_some() || env::var_os("EVO_APP_WATCH_READ").is_some())
    {
        let (pc, r0, r1, r2, r4, r12) = connect.__test_regs();
        eprintln!(
            "guest app transfer stop pc={pc:#010x} r0={r0:#010x} r1={r1:#010x} r2={r2:#010x} r4={r4:#010x} r12={r12:#010x}"
        );
    }
    if app_file && put_result.is_err() {
        for step in connect.__test_recent_trace() {
            eprintln!("{step}");
        }
    }
    let finish_result = connect.finish();
    if let Some(original) = debug_gate_original {
        if !machine.bus.poke(0x003b_0794, 4, original)
            || machine.bus.peek(0x003b_0794, 4) != Some(original)
        {
            return Err("could not restore emulator App gate bytes".into());
        }
    }
    if let Some(original) = debug_second_gate_original {
        if !machine.bus.poke(0x004e_06e6, 2, original)
            || machine.bus.peek(0x004e_06e6, 2) != Some(original)
        {
            return Err("could not restore second emulator App gate bytes".into());
        }
    }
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
