//! Vault Save Studio core — BL4 encrypt/decrypt (reimplemented from public format docs).
use anyhow::{bail, Context, Result};
use clap::{Parser, Subcommand};
use flate2::read::ZlibDecoder;
use flate2::write::ZlibEncoder;
use flate2::Compression;
use std::fs;
use std::io::{Read, Write};
use std::path::PathBuf;

use aes::cipher::{BlockDecrypt, BlockEncrypt, KeyInit};
use aes::{Aes256, Block};

const BASE_KEY: [u8; 32] = [
    0x35, 0xEC, 0x33, 0x77, 0xF3, 0x5D, 0xB0, 0xEA, 0xBE, 0x6B, 0x83, 0x11, 0x54, 0x03, 0xEB, 0xFB,
    0x27, 0x25, 0x64, 0x2E, 0xD5, 0x49, 0x06, 0x29, 0x05, 0x78, 0xBD, 0x60, 0xBA, 0x4A, 0xA7, 0x87,
];

#[derive(Parser)]
#[command(name = "vss-core", version)]
struct Cli {
    #[command(subcommand)]
    cmd: Cmd,
}

#[derive(Subcommand)]
enum Cmd {
    Bl4 {
        #[command(subcommand)]
        op: Bl4Op,
    },
}

#[derive(Subcommand)]
enum Bl4Op {
    Decrypt {
        #[arg(long = "in")]
        input: PathBuf,
        #[arg(long)]
        out: PathBuf,
        #[arg(long)]
        id: String,
    },
    Encrypt {
        #[arg(long = "in")]
        input: PathBuf,
        #[arg(long)]
        out: PathBuf,
        #[arg(long)]
        id: String,
    },
}

fn derive_key(user_id: &str) -> Result<[u8; 32]> {
    let digits: String = user_id.chars().filter(|c| c.is_ascii_digit()).collect();
    let sid: u64 = if !digits.is_empty() {
        digits.parse().context("steam id")?
    } else {
        let hex: String = user_id
            .chars()
            .filter(|c| c.is_ascii_hexdigit())
            .take(16)
            .collect();
        u64::from_str_radix(&hex, 16).context("epic id")?
    };
    let sid_le = sid.to_le_bytes();
    let mut k = BASE_KEY;
    for i in 0..8 {
        k[i] ^= sid_le[i];
    }
    Ok(k)
}

fn aes_ecb_decrypt(key: &[u8; 32], data: &[u8]) -> Result<Vec<u8>> {
    if data.len() % 16 != 0 {
        bail!("ciphertext not multiple of 16");
    }
    let cipher = Aes256::new(key.into());
    let mut buf = data.to_vec();
    for chunk in buf.chunks_exact_mut(16) {
        let mut block = Block::clone_from_slice(chunk);
        cipher.decrypt_block(&mut block);
        chunk.copy_from_slice(&block);
    }
    let pad = *buf.last().unwrap_or(&0) as usize;
    if (1..=16).contains(&pad) && buf.len() >= pad && buf[buf.len() - pad..].iter().all(|&b| b as usize == pad)
    {
        buf.truncate(buf.len() - pad);
    }
    Ok(buf)
}

fn aes_ecb_encrypt(key: &[u8; 32], data: &[u8]) -> Result<Vec<u8>> {
    let cipher = Aes256::new(key.into());
    let mut buf = data.to_vec();
    let pad = 16 - (buf.len() % 16);
    buf.extend(std::iter::repeat(pad as u8).take(pad));
    for chunk in buf.chunks_exact_mut(16) {
        let mut block = Block::clone_from_slice(chunk);
        cipher.encrypt_block(&mut block);
        chunk.copy_from_slice(&block);
    }
    Ok(buf)
}

fn adler32(data: &[u8]) -> u32 {
    let mut a: u32 = 1;
    let mut b: u32 = 0;
    for &byte in data {
        a = (a + byte as u32) % 65521;
        b = (b + a) % 65521;
    }
    (b << 16) | a
}

fn decrypt_file(input: &PathBuf, output: &PathBuf, id: &str) -> Result<()> {
    let key = derive_key(id)?;
    let ciph = fs::read(input)?;
    let body = aes_ecb_decrypt(&key, &ciph)?;
    let mut z = ZlibDecoder::new(&body[..]);
    let mut yaml = Vec::new();
    z.read_to_end(&mut yaml).context("zlib decompress")?;
    fs::write(output, yaml)?;
    Ok(())
}

fn encrypt_file(input: &PathBuf, output: &PathBuf, id: &str) -> Result<()> {
    let key = derive_key(id)?;
    let yaml = fs::read(input)?;
    let mut enc = ZlibEncoder::new(Vec::new(), Compression::best());
    enc.write_all(&yaml)?;
    let mut packed = enc.finish()?;
    packed.extend_from_slice(&adler32(&yaml).to_le_bytes());
    packed.extend_from_slice(&(yaml.len() as u32).to_le_bytes());
    let ciph = aes_ecb_encrypt(&key, &packed)?;
    fs::write(output, ciph)?;
    Ok(())
}

fn main() -> Result<()> {
    let cli = Cli::parse();
    match cli.cmd {
        Cmd::Bl4 { op } => match op {
            Bl4Op::Decrypt { input, out, id } => decrypt_file(&input, &out, &id)?,
            Bl4Op::Encrypt { input, out, id } => encrypt_file(&input, &out, &id)?,
        },
    }
    Ok(())
}
