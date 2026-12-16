"""Read the verified MHF-Z PC database in memory using the repository decoder."""
from hashlib import sha256
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
ECD = "593c418fa1408b76f655f0bb8d7df8aa307cd89613a7734eb057a175825a4da5"
DECODED = "9331becf8fad14237f9dbd714c876863d79817ae6497aa9ff9291b26917b8814"


def load_dat(path):
    data = path.read_bytes()
    if data.startswith(b"ecd\x1a"):
        if sha256(data).hexdigest() != ECD:
            raise ValueError("unexpected encoded mhfdat.bin")
        # Compile only the repository's ECD/JKR readers. No Cargo downloads
        # or writes to the game files and no decoded data on disk.
        source = r"""
pub mod crypto;
pub mod decoded;
pub mod jkr;
pub use decoded::Decoded;
pub struct Error;
impl Error {
    fn new(offset: usize, text: impl Into<String>) -> String {
        format!("{offset:#x}: {}", text.into())
    }
}
type Result<T> = std::result::Result<T, String>;
fn main() -> Result<()> {
    use std::io::{Read, Write};
    let mut input = Vec::new();
    std::io::stdin().read_to_end(&mut input).unwrap();
    let ecd = crypto::Ecd::parse(&input)?.decode()?.into_inner();
    let dat = jkr::Jkr::parse(&ecd)?.decode()?.into_inner();
    std::io::stdout().write_all(&dat).unwrap();
    Ok(())
}
"""
        with TemporaryDirectory(prefix="mhfz-dat-") as tmp:
            exe = Path(tmp) / ("read.exe" if os.name == "nt" else "read")
            command = ["rustc", "--edition=2024", "-O", "-o", exe, "-"]
            linker = os.environ.get("CARGO_TARGET_X86_64_PC_WINDOWS_GNU_LINKER")
            if linker:
                command.extend(["-C", "linker=" + linker])
            subprocess.run(command, cwd=ROOT / "tools/mhfz2mhgu/crates/mhf-resource/src",
                           input=source.encode(), check=True)
            data = subprocess.run([exe], input=data, stdout=subprocess.PIPE, check=True).stdout
    if sha256(data).hexdigest() != DECODED:
        raise ValueError("unexpected decoded mhfdat.bin")
    return data
