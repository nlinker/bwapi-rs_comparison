use std::{cell::RefCell, fs::File, io::Write};

pub struct Logger {
    file: RefCell<Option<File>>,
}

impl Logger {
    pub fn open() -> Logger {
        Logger::open_named(&log_name())
    }

    pub fn open_named(name: &str) -> Logger {
        let file = File::create(crate::paths::data_path(name))
            .or_else(|_| File::create(name))
            .ok();
        Logger { file: RefCell::new(file) }
    }

    pub fn line(&self, frame: i32, message: &str) {
        if let Some(file) = self.file.borrow_mut().as_mut() {
            let _ = writeln!(file, "[{frame}] {message}");
            let _ = file.flush();
        }
    }
}

/// The log file name: the package name with `.log`.
fn log_name() -> String {
    format!("{}.log", env!("CARGO_PKG_NAME"))
}
