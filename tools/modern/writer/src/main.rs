//! Strict little-endian bridge from the source adapters to GU's retail file formats.
//! Never reads a game directory or writes an installed mod.
use anyhow::{Context, Result, bail, ensure};
use glam::{Mat4, Vec2, Vec3, Vec4};
use mhgu_resource::{
    lmt::{Track, Usage, Writer},
    model::{self, Bone, MeshGroup, Vertex},
    mrl::{self, Material},
    tex,
};
use std::{
    collections::{BTreeMap, BTreeSet},
    env, fs,
    io::{Cursor, Read},
    path::{Path, PathBuf},
};

struct Input(Cursor<Vec<u8>>);
impl Input {
    fn raw<const N: usize>(&mut self) -> Result<[u8; N]> {
        let mut buf = [0; N];
        self.0.read_exact(&mut buf)?;
        Ok(buf)
    }
    fn unsigned(&mut self) -> Result<u32> {
        Ok(u32::from_le_bytes(self.raw()?))
    }
    fn n(&mut self, max: usize) -> Result<usize> {
        let n = self.unsigned()? as usize;
        ensure!((1..=max).contains(&n), "invalid count {n}, maximum {max}");
        Ok(n)
    }
    fn floats<const N: usize>(&mut self) -> Result<[f32; N]> {
        let mut a = [0.; N];
        for f in &mut a {
            *f = f32::from_le_bytes(self.raw()?);
            ensure!(f.is_finite(), "non-finite value");
        }
        Ok(a)
    }
    fn string(&mut self) -> Result<String> {
        let n = self.n(63)?;
        let mut buf = vec![0; n];
        self.0.read_exact(&mut buf)?;
        ensure!(
            buf.iter()
                .all(|&c| c.is_ascii_alphanumeric() || b"_\\-".contains(&c)),
            "invalid GU resource name"
        );
        Ok(String::from_utf8(buf)?)
    }
}

fn rig(f: &mut Input) -> Result<Vec<Bone>> {
    let count = f.n(255)?;
    let mut bones: Vec<Bone> = Vec::with_capacity(count);
    for i in 0..count {
        let index = f.unsigned()? as usize;
        let local = Mat4::from_cols_array(&f.floats()?);
        ensure!(
            local.determinant().abs() > 1e-6 && (local.row(3) - Vec4::W).length() < 1e-4,
            "invalid rest pose at {i}"
        );
        let (parent, world) = if index == 255 {
            (None, local)
        } else {
            (
                Some(index.try_into()?),
                bones.get(index).context("unordered skeleton")?.world * local,
            )
        };
        bones.push(Bone {
            parent,
            world,
            local,
        });
    }
    Ok(bones)
}

fn mesh(f: &mut Input, bone_count: usize, material_count: usize) -> Result<Vec<MeshGroup>> {
    let mut objects = vec![];
    for _ in 0..f.n(255)? {
        let nv = f.n(65535)?;
        let mut vertices = Vec::with_capacity(nv);
        for _ in 0..nv {
            let position = Vec3::from_array(f.floats()?);
            let normal = Vec3::from_array(f.floats()?).normalize_or_zero();
            let uv = Vec2::from_array(f.floats()?);
            let tangent = Vec4::from_array(f.floats()?);
            let bitangent = normal.cross(tangent.truncate()) * tangent.w;
            let bones = f.raw::<4>()?;
            let weights = f.floats::<4>()?;
            ensure!(
                bones.iter().all(|&j| usize::from(j) < bone_count)
                    && weights.iter().all(|&w| w >= 0.0)
                    && (weights.iter().sum::<f32>() - 1.).abs() < 0.0001,
                "invalid skinning"
            );
            vertices.push(Vertex {
                position,
                normal,
                uv,
                tangent: tangent.truncate(),
                bitangent,
                bones,
                weights,
            });
        }
        let mut strips = BTreeMap::new();
        for _ in 0..f.n(material_count)? {
            let id = f.unsigned()?;
            ensure!(
                (id as usize) < material_count && !strips.contains_key(&id),
                "invalid material"
            );
            let n = f.n(1_000_000)?;
            let mut ib = Vec::with_capacity(4 * n);
            for i in 0..n {
                if i != 0 {
                    ib.push(u16::MAX);
                }
                for _ in 0..3 {
                    let index = u16::from_le_bytes(f.raw()?);
                    ensure!(usize::from(index) < nv, "index outside draw");
                    ib.push(index);
                }
            }
            strips.insert(id, ib);
        }
        objects.push(MeshGroup { vertices, strips });
    }
    Ok(objects)
}

fn motion(f: &mut Input, nb: usize) -> Result<Vec<u8>> {
    let slots = f.n(255)?;
    let mut seen = BTreeSet::new();
    let mut writer = Writer::new(slots)?;
    for _ in 0..f.n(slots)? {
        let slot = f.unsigned()? as usize;
        ensure!(seen.insert(slot) && slot < slots, "bad motion slot");
        let end = f.n(65534)?;
        let mut tracks = vec![];
        let mut used = BTreeSet::new();
        for _ in 0..f.n(3 * nb + 1)? {
            let bone = f.unsigned()?;
            let code = f.unsigned()?;
            ensure!(used.insert((bone, code)), "repeated track");
            ensure!(
                (code == 4 && bone == 255) || (code <= 2 && (bone as usize) < nb),
                "bad track"
            );
            let usage = match code {
                0 => Usage::Rotation,
                1 => Usage::Translation,
                2 => Usage::Scale,
                4 => Usage::RootTranslation,
                _ => bail!("invalid channel"),
            };
            let n = f.n(end + 1)?;
            ensure!(n == 1 || n == end + 1, "timing mismatch");
            let mut samples = Vec::with_capacity(n);
            for _ in 0..n {
                let v = Vec4::from_array(f.floats()?);
                if code == 0 {
                    ensure!(v.length() > 0.1, "null rotation");
                    samples.push(v.normalize());
                } else {
                    samples.push(v);
                }
            }
            tracks.push(Track {
                bone: bone as u8,
                usage,
                samples,
            });
        }
        writer.clip(slot, end as u32, &tracks)?;
    }
    Ok(writer.finish())
}

fn convert(src: &Path, out: &Path, geometry_only: bool) -> Result<()> {
    let mut f = Input(Cursor::new(fs::read(src.join("rig.bin"))?));
    ensure!(
        f.raw::<8>()? == *b"RMGE\x01\0\0\0",
        "unsupported intermediate file"
    );
    let bones = rig(&mut f)?;
    let mut paths = vec![];
    let mut products = vec![];
    let map_count = if geometry_only {
        ensure!(f.unsigned()? == 0, "unexpected embedded texture count");
        0
    } else {
        f.n(128)?
    };
    for i in 0..map_count {
        paths.push(f.string()?);
        let w = f.n(4096)?;
        let h = f.n(4096)?;
        ensure!(
            w.is_power_of_two() && h.is_power_of_two(),
            "GU textures need power-of-two dimensions"
        );
        let mut rgba = vec![0; w * h * 4];
        f.0.read_exact(&mut rgba)?;
        let data = tex::rgba8_mip_limit(w as u32, h as u32, &rgba, 8)?;
        products.push((format!("{i}.tex"), data));
    }
    let spec = f.unsigned()? as usize;
    let mut mats = vec![];
    for _ in 0..f.n(256)? {
        mats.push(Material {
            name: f.string()?,
            albedo: f.unsigned()? as usize,
            cutout: f.unsigned()? != 0,
        });
    }
    if geometry_only {
        // Material-aware importers keep the original compressed mip chain
        // and provide a matching MRL alongside this model after conversion.
        ensure!(paths.is_empty() && spec == u32::MAX as usize, "unexpected embedded textures");
    } else {
        let template = fs::read(src.join("template.mrl"))?;
        let material = mrl::encode(&template, &paths, &mats, spec)?;
        products.push(("enemy.mrl".into(), material));
    }
    let objects = mesh(&mut f, bones.len(), mats.len())?;
    let names = mats.iter().map(|m| m.name.clone()).collect::<Vec<_>>();
    let model = model::encode(&bones, &objects, &names)?;
    products.push(("enemy.mod".into(), model));
    let mut banks = BTreeSet::new();
    // Detachable, rigid child models have no independent motion bank.
    let count = f.unsigned()?;
    ensure!(count <= 7, "too many GU motion banks");
    for _ in 0..count {
        let bank = f.unsigned()?;
        ensure!(
            matches!(bank, 0..=5 | 9) && banks.insert(bank),
            "invalid bank"
        );
        products.push((format!("{bank}.lmt"), motion(&mut f, bones.len())?));
    }
    ensure!(
        f.0.position() == f.0.get_ref().len() as u64,
        "trailing bytes"
    );
    fs::create_dir_all(out)?;
    for (name, data) in products {
        fs::write(out.join(name), data)?;
    }
    println!(
        "GU output: {} joints, {} draw groups ({} vertices), {} materials, {} motion lists",
        bones.len(),
        objects.len(),
        objects.iter().map(|obj| obj.vertices.len()).sum::<usize>(),
        mats.len(),
        banks.len()
    );
    Ok(())
}

fn main() -> Result<()> {
    let mut args = env::args_os().skip(1).map(PathBuf::from);
    let src = args.next().context("pass IR folder then output folder")?;
    let out = args.next().context("missing output folder")?;
    let geometry_only = match args.next() {
        None => false,
        Some(flag) if flag == Path::new("--geometry-only") => true,
        Some(_) => anyhow::bail!("unknown conversion mode"),
    };
    ensure!(args.next().is_none() && src != out, "unexpected arguments");
    convert(&src, &out, geometry_only)
}
