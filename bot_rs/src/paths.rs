use std::path::PathBuf;

/// Path of an output file inside the bot's bwapi-data folder. BWAPI
/// loads the bot's ai dll relative to the working directory, so by the
/// time the bot runs the cwd is the bot's folder - output goes next to
/// the bot's own bwapi-data, like Microwave's config paths.
pub fn data_path(name: &str) -> PathBuf {
    PathBuf::from("bwapi-data").join(name)
}

/// The file path of this dll as the loader sees it. Debug information:
/// LoadLibrary resolves a relative ai path against the application
/// directory first, so the running dll is not always the one next to
/// the bot's ini.
#[cfg(windows)]
pub fn module_path() -> Option<String> {
    use windows_sys::Win32::System::LibraryLoader::{
        GetModuleFileNameW, GetModuleHandleExW, GET_MODULE_HANDLE_EX_FLAG_FROM_ADDRESS,
        GET_MODULE_HANDLE_EX_FLAG_UNCHANGED_REFCOUNT,
    };
    let flags =
        GET_MODULE_HANDLE_EX_FLAG_FROM_ADDRESS | GET_MODULE_HANDLE_EX_FLAG_UNCHANGED_REFCOUNT;
    let mut module = core::ptr::null_mut();
    // Any function address inside this dll pins its module handle
    let address = (module_path as *const ()) as *const u16;
    if unsafe { GetModuleHandleExW(flags, address, &mut module) } == 0 {
        return None;
    }
    let mut buffer = [0u16; 1024];
    let length =
        unsafe { GetModuleFileNameW(module, buffer.as_mut_ptr(), buffer.len() as u32) } as usize;
    if length == 0 || length >= buffer.len() {
        return None;
    }
    Some(String::from_utf16_lossy(&buffer[..length]))
}

#[cfg(not(windows))]
pub fn module_path() -> Option<String> {
    None
}
