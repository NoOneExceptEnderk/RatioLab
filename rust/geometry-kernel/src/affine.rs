// SPDX-FileCopyrightText: 2026 NoOneExceptEnderk
// SPDX-License-Identifier: GPL-3.0-only
//! Column-major nominal poses: radians, world millimetres, Rodrigues rotation.
use crate::precision::Result;
use crate::profiles::n;
use serde::{Deserialize, de::DeserializeOwned};
use serde_json::{Value, json};
type P = [f64; 3];
type M = [f64; 16];
const IDENTITY: M = [
    1., 0., 0., 0., 0., 1., 0., 0., 0., 0., 1., 0., 0., 0., 0., 1.,
];
fn bounded_coordinate(value: f64, limits: Option<[f64; 2]>) -> Result<f64> {
    if !value.is_finite() {
        return Err("Finite pose coordinate required".into());
    }
    if let Some([low, high]) = limits {
        if !low.is_finite() || !high.is_finite() || low > high {
            return Err("Invalid finite pose limits".into());
        }
        if value < low - 1e-9 || value > high + 1e-9 {
            return Err("Rack pose exceeds the finite working stroke.".into());
        }
        Ok(value.clamp(low, high))
    } else {
        Ok(value)
    }
}
fn read<X: serde::de::DeserializeOwned>(a: &Value, key: &str) -> Result<X> {
    serde_json::from_value(a[key].clone()).map_err(|_| format!("Invalid affine {key}"))
}

/// Keep the public `kind` field while letting Serde read each variant's
/// numeric fields directly. Internally tagged deserialization buffers them
/// with `deserialize_any`, which can expose a JSON number as a map when its
/// decimal spelling differs from Rust's canonical formatting.
pub(crate) fn read_motion_record<T: DeserializeOwned>(record: Value) -> Result<T> {
    let Value::Object(mut fields) = record else {
        return Err("Expected a motion record object.".into());
    };
    let Some(Value::String(kind)) = fields.remove("kind") else {
        return Err("Expected a motion record kind.".into());
    };
    let tagged = Value::Object([(kind, Value::Object(fields))].into_iter().collect());
    serde_json::from_value(tagged).map_err(|e| e.to_string())
}
fn multiply(a: M, b: M) -> M {
    std::array::from_fn(|i| {
        let c = i / 4;
        let r = i % 4;
        (0..4).map(|k| a[4 * k + r] * b[4 * c + k]).sum()
    })
}
pub(crate) fn rotation(angle: f64, axis: P, pivot: P) -> Result<M> {
    let length = axis.iter().map(|x| x * x).sum::<f64>().sqrt();
    if !length.is_finite() || length == 0. {
        return Err("Rotation requires a finite nonzero axis".into());
    }
    let [x, y, z] = axis.map(|v| v / length);
    let c = angle.cos();
    let s = angle.sin();
    let k = 1. - c;
    let rows = [
        [c + x * x * k, x * y * k - z * s, x * z * k + y * s],
        [y * x * k + z * s, c + y * y * k, y * z * k - x * s],
        [z * x * k - y * s, z * y * k + x * s, c + z * z * k],
    ];
    let shift: P =
        std::array::from_fn(|i| pivot[i] - (0..3).map(|j| rows[i][j] * pivot[j]).sum::<f64>());
    Ok(std::array::from_fn(|i| {
        let r = i % 4;
        let col = i / 4;
        if r < 3 && col < 3 {
            rows[r][col]
        } else if col == 3 && r < 3 {
            shift[r]
        } else if r == 3 && col == 3 {
            1.
        } else {
            0.
        }
    }))
}
pub(crate) fn transform(m: M, p: P) -> P {
    std::array::from_fn(|i| (0..3).map(|j| m[4 * j + i] * p[j]).sum::<f64>() + m[12 + i])
}

/// Orbit an absolute centre about `pivot`: translate by the rotated
/// (center − pivot) offset and spin about the absolute centre itself.
/// A zero pivot reproduces the historic orbit about the world origin.
fn orbital_matrix(spin: f64, orbit: f64, center: [f64; 2], pivot: [f64; 2]) -> Result<M> {
    let [x, y] = center;
    if [x, y, pivot[0], pivot[1]].iter().any(|v| !v.is_finite()) {
        return Err("Nonfinite orbital coordinates".into());
    }
    let dx = x - pivot[0];
    let dy = y - pivot[1];
    let mut shift = IDENTITY;
    shift[12] = dx * orbit.cos() - dy * orbit.sin() - dx;
    shift[13] = dx * orbit.sin() + dy * orbit.cos() - dy;
    let matrix = multiply(shift, rotation(spin, [0., 0., 1.], [x, y, 0.])?);
    if matrix.iter().any(|value| !value.is_finite()) {
        return Err("Nonfinite pose coordinates".into());
    }
    Ok(matrix)
}

#[derive(Deserialize)]
#[serde(rename_all = "snake_case")]
enum Pose {
    Rotation {
        rate: f64,
        offset: f64,
        axis: P,
        pivot: P,
        #[serde(default)]
        limits: Option<[f64; 2]>,
    },
    Linear {
        rate: f64,
        offset: f64,
        scale: f64,
        axis: P,
        limits: [f64; 2],
    },
    Orbital {
        spin_rate: f64,
        spin_offset: f64,
        orbit_rate: f64,
        orbit_offset: f64,
        center: [f64; 2],
        /// Orbit centre in absolute world coordinates; default [0, 0] keeps
        /// the historic orbit about the world origin.
        #[serde(default)]
        pivot_xy: [f64; 2],
    },
    Orbital3d {
        spin_rate: f64,
        spin_offset: f64,
        orbit_rate: f64,
        orbit_offset: f64,
        axis: P,
        center: P,
        pivot: P,
    },
    Differential {
        carrier_rate: f64,
        carrier_offset: f64,
        spin_rate: f64,
        spin_offset: f64,
    },
}
impl Pose {
    fn matrix(&self, phase: f64) -> Result<M> {
        let result = match *self {
            Pose::Rotation {
                rate,
                offset,
                axis,
                pivot,
                limits,
            } => {
                let theta = bounded_coordinate(rate * phase + offset, limits)?;
                rotation(theta, axis, pivot)?
            }
            Pose::Linear {
                rate,
                offset,
                scale,
                axis,
                limits,
            } => {
                if !scale.is_finite() || !axis.iter().all(|n| n.is_finite()) {
                    return Err("Invalid linear pose".into());
                }
                let distance = bounded_coordinate(rate * phase + offset, Some(limits))? * scale;
                let mut m = IDENTITY;
                for i in 0..3 {
                    m[12 + i] = axis[i] * distance;
                }
                m
            }
            Pose::Orbital {
                spin_rate,
                spin_offset,
                orbit_rate,
                orbit_offset,
                center,
                pivot_xy,
            } => orbital_matrix(
                spin_rate * phase + spin_offset,
                orbit_rate * phase + orbit_offset,
                center,
                pivot_xy,
            )?,
            Pose::Orbital3d {
                spin_rate,
                spin_offset,
                orbit_rate,
                orbit_offset,
                axis,
                center,
                pivot,
            } => crate::stage_chain::orbit(
                spin_rate * phase + spin_offset,
                orbit_rate * phase + orbit_offset,
                axis,
                center,
                pivot,
            )?,
            Pose::Differential {
                carrier_rate,
                carrier_offset,
                spin_rate,
                spin_offset,
            } => multiply(
                rotation(carrier_rate * phase + carrier_offset, [1., 0., 0.], [0.; 3])?,
                rotation(spin_rate * phase + spin_offset, [0., 0., 1.], [0.; 3])?,
            ),
        };
        if result.iter().any(|x| !x.is_finite()) {
            return Err("Nonfinite pose coordinates".into());
        }
        Ok(result)
    }
}

pub fn poses(a: &Value) -> Result<Vec<M>> {
    let phase = n(a, "phase", 0.)?;
    let rows = a["poses"].as_array().ok_or("Pose array required")?;
    if rows.len() > 10_000 {
        return Err("Pose batch exceeds its resource limit".into());
    }
    rows.iter()
        .map(|row| {
            crate::protocol::control_check()?;
            read_motion_record::<Pose>(row.clone())?.matrix(phase)
        })
        .collect()
}

pub fn call(op: &str, a: &Value) -> Result<Value> {
    Ok(match op {
        "affine_poses" => json!(poses(a)?),
        "affine_multiply" => json!(multiply(read(a, "a")?, read(a, "b")?)),
        "affine_rotation" => json!(rotation(
            n(a, "angle", 0.)?,
            read(a, "axis")?,
            read(a, "pivot")?
        )?),
        "affine_transform" => {
            let m: M = read(a, "matrix")?;
            let points: Vec<P> = read(a, "points")?;
            if points.len() > 1_000_000
                || m.iter().any(|x| !x.is_finite())
                || points.iter().flatten().any(|x| !x.is_finite())
            {
                return Err("Invalid affine coordinates or resource limit".into());
            }
            let mut result = Vec::with_capacity(points.len());
            for (i, p) in points.into_iter().enumerate() {
                if i % 128 == 0 {
                    crate::protocol::control_check()?;
                }
                result.push(transform(m, p));
            }
            json!(result)
        }
        "affine_orbital" => {
            let center: [f64; 2] = read(a, "center")?;
            let pivot: [f64; 2] = match a.get("pivot_xy") {
                None => [0.; 2],
                Some(_) => serde_json::from_value(a["pivot_xy"].clone())
                    .map_err(|_| "Invalid affine pivot_xy".to_string())?,
            };
            json!(orbital_matrix(
                n(a, "spin", 0.)?,
                n(a, "orbit", 0.)?,
                center,
                pivot
            )?)
        }
        _ => return Err(format!("Unknown affine operation {op}")),
    })
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::json;

    fn close(a: &M, b: &M) -> bool {
        a.iter().zip(b).all(|(x, y)| (x - y).abs() < 1e-12)
    }

    fn batched(pose: Value, phase: f64) -> M {
        poses(&json!({"phase": phase, "poses": [pose]}))
            .unwrap()
            .into_iter()
            .next()
            .unwrap()
    }

    #[test]
    fn orbital_rejects_nonfinite_composed_matrix() {
        let result = call(
            "affine_orbital",
            &json!({"spin":0., "orbit":1., "center":[1e308,0.], "pivot_xy":[-1e308,0.]}),
        );
        assert!(result.unwrap_err().contains("Nonfinite pose coordinates"));
    }

    /// A nonzero pivot orbits the centre about the pivot while the spin stays
    /// about the absolute centre: centre [7,3], pivot [5,3], spin and orbit
    /// at pi/2 move the centre to [5,5].
    #[test]
    fn orbital_pivot_shifts_the_orbit_about_the_pivot() {
        let pose = json!({"kind":"orbital","spin_rate":std::f64::consts::FRAC_PI_2,
            "spin_offset":0.,"orbit_rate":std::f64::consts::FRAC_PI_2,"orbit_offset":0.,
            "center":[7.,3.],"pivot_xy":[5.,3.]});
        let m = batched(pose, 1.);
        let q = transform(m, [7., 3., 0.]);
        assert!(
            (q[0] - 5.).abs() < 1e-12 && (q[1] - 5.).abs() < 1e-12 && q[2].abs() < 1e-12,
            "{q:?}"
        );
        // Spin about the absolute centre: a point one millimetre +X of the
        // centre ends one millimetre +Y of the moved centre.
        let r = transform(m, [8., 3., 0.]);
        assert!(
            (r[0] - 5.).abs() < 1e-12 && (r[1] - 6.).abs() < 1e-12,
            "{r:?}"
        );
        // The standalone operation shares this calculation.
        let direct: M = serde_json::from_value(
            call(
                "affine_orbital",
                &json!(
            {"spin":std::f64::consts::FRAC_PI_2,"orbit":std::f64::consts::FRAC_PI_2,
             "center":[7.,3.],"pivot_xy":[5.,3.]}),
            )
            .unwrap(),
        )
        .unwrap();
        assert!(close(&m, &direct));
    }

    /// Old requests carry no pivot_xy: the orbit stays about the world origin.
    #[test]
    fn orbital_default_pivot_keeps_the_world_origin_orbit() {
        let pose = json!({"kind":"orbital","spin_rate":std::f64::consts::FRAC_PI_2,
            "spin_offset":0.,"orbit_rate":std::f64::consts::FRAC_PI_2,"orbit_offset":0.,
            "center":[7.,3.]});
        let m = batched(pose, 1.);
        let q = transform(m, [7., 3., 0.]);
        assert!(
            (q[0] + 3.).abs() < 1e-12 && (q[1] - 7.).abs() < 1e-12,
            "{q:?}"
        );
        let legacy: M = serde_json::from_value(
            call(
                "affine_orbital",
                &json!(
            {"spin":std::f64::consts::FRAC_PI_2,"orbit":std::f64::consts::FRAC_PI_2,
             "center":[7.,3.]}),
            )
            .unwrap(),
        )
        .unwrap();
        assert!(close(&m, &legacy));
    }
}
