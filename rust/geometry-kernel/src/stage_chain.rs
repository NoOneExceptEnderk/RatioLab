// SPDX-FileCopyrightText: 2026 NoOneExceptEnderk
// SPDX-License-Identifier: GPL-3.0-only
//! Proper rigid transforms and coaxial links for validated rotary stages.
use crate::{affine, precision::Result, profiles::n, protocol::control_check};
use num_traits::ToPrimitive;
use serde::{Deserialize, Deserializer, Serialize};
use serde_json::{Value, json};

type Point = [f64; 3];
type Frame = [Point; 4]; // origin, then three basis columns
type Bounds = [Point; 2];
const LOCAL_AXES: [Point; 3] = [[1., 0., 0.], [0., 1., 0.], [0., 0., 1.]];
const ALIGNMENT: f64 = 1e-8;
const FREE_GAP_MM: f64 = 0.5;
const CLEARANCE_MM: f64 = 0.05;
const MAX_EXTRA_MM: f64 = 10_000.;

fn canonical_rpm(value: f64) -> f64 {
    // At standstill a reversed local axis cannot give a rotational direction.
    if value == 0. { 0. } else { value }
}

fn roll_degrees(angle: &Value) -> Result<f64> {
    let turns = crate::exact::Rational::from_integer(360.into());
    let signed = crate::exact::expression(angle)?.ok_or("Stage roll requires a rational angle.")?;
    // Keep the signed remainder small (in particular, avoid rounding a tiny
    // negative angle up to 360). The authored decimal never crosses binary64.
    (signed % turns)
        .to_f64()
        .ok_or("Stage roll could not be sampled.".into())
}
fn add(a: Point, b: Point) -> Point {
    std::array::from_fn(|i| a[i] + b[i])
}

fn sub(a: Point, b: Point) -> Point {
    add(a, scale(b, -1.))
}

fn scale(v: Point, k: f64) -> Point {
    v.map(|x| x * k)
}

fn dot(a: Point, b: Point) -> f64 {
    a.into_iter().zip(b).map(|(x, y)| x * y).sum()
}

fn cross([x, y, z]: Point, [a, b, c]: Point) -> Point {
    [y * c - z * b, z * a - x * c, x * b - y * a]
}

fn basis(x: Point, z: Point) -> [Point; 3] {
    [x, cross(z, x), z]
}

fn proper(frame: Frame) -> bool {
    let [o, x, y, z] = frame;
    o.into_iter().chain(x).chain(y).chain(z).all(f64::is_finite)
        && (dot(x, x) - 1.).abs() < ALIGNMENT
        && (dot(z, z) - 1.).abs() < ALIGNMENT
        && dot(x, z).abs() < ALIGNMENT
        && sub(y, cross(z, x)).into_iter().all(|d| d.abs() < ALIGNMENT)
}

#[derive(Clone, Copy, Deserialize, Serialize)]
#[serde(deny_unknown_fields)]
struct Port {
    origin: Point,
    transverse: Point,
    direction: Point,
    /// A physical spin about `direction` has local rpm × speed_sign.
    speed_sign: i8,
    inside_mm: f64,
    radius_mm: f64,
}

impl Port {
    fn check(&self) -> Result<()> {
        let [x, y, z] = basis(self.transverse, self.direction);
        if !proper([self.origin, x, y, z])
            || !matches!(self.speed_sign, -1 | 1)
            || !self.radius_mm.is_finite()
            || self.radius_mm <= 0.
            || !self.inside_mm.is_finite()
            || self.inside_mm <= 0.
        {
            return Err("Invalid circular rotary port or rigid frame.".into());
        }
        Ok(())
    }

    fn placed(self, transform: &Transform) -> Self {
        Self {
            origin: transform.point(self.origin),
            direction: transform.vector(self.direction),
            transverse: transform.vector(self.transverse),
            ..self
        }
    }
}

struct Transform {
    source: Port,
    target: Point,
    source_basis: [Point; 3],
    target_basis: [Point; 3],
}

impl Transform {
    fn new(source: Port, target: Port, position: Point, degrees: f64) -> Self {
        let [x, y, z] = basis(target.transverse, target.direction);
        let (s, c) = degrees.to_radians().sin_cos();
        Self {
            source,
            target: position,
            source_basis: basis(source.transverse, source.direction),
            target_basis: [
                add(scale(x, c), scale(y, s)),
                add(scale(x, -s), scale(y, c)),
                z,
            ],
        }
    }

    fn vector(&self, v: Point) -> Point {
        std::array::from_fn(|i| {
            (0..3)
                .map(|j| self.target_basis[j][i] * dot(self.source_basis[j], v))
                .sum()
        })
    }

    fn point(&self, p: Point) -> Point {
        add(self.target, self.vector(sub(p, self.source.origin)))
    }

    fn frame(&self, [o, x, y, z]: Frame) -> Frame {
        [
            self.point(o),
            self.vector(x),
            self.vector(y),
            self.vector(z),
        ]
    }
}

#[derive(Deserialize)]
#[serde(rename_all = "snake_case", deny_unknown_fields)]
enum Motion {
    Rigid {
        rate: f64,
        axis: Point,
        pivot: Point,
    },
    Orbit {
        spin: f64,
        orbit: f64,
        axis: Point,
        center: Point,
        pivot: Point,
    },
    Flex {
        material: f64,
        wave: f64,
        frame: Frame,
        shape: [f64; 5], // ellipse a, b, pitch radius, body length, diaphragm
    },
}

impl Motion {
    fn placed(&self, t: &Transform, rpm: f64) -> Result<Value> {
        let (spin, orbit, axis, pivot, center) = match *self {
            Self::Rigid { rate, axis, pivot } => (rate, None, axis, pivot, pivot),
            Self::Orbit {
                spin,
                orbit,
                axis,
                center,
                pivot,
            } => (spin, Some(orbit), axis, pivot, center),
            Self::Flex {
                material,
                wave,
                frame,
                shape,
            } => {
                let [a, b, rp, length, diaphragm] = shape;
                let world = t.frame(frame);
                let [material_rpm, wave_rpm] = [material * rpm, wave * rpm];
                if !proper(frame)
                    || !proper(world)
                    || ![material, wave, material_rpm, wave_rpm, length, diaphragm]
                        .into_iter()
                        .all(f64::is_finite)
                    || diaphragm <= 0.
                    || length <= diaphragm
                {
                    return Err("Invalid flex motion frame, body or rate.".into());
                }
                let coefficients =
                    crate::wave::call("wave_coefficients", &json!({"a":a,"b":b,"rp":rp}))?;
                return Ok(json!({
                    "rpm_per_stage_input": material, "rpm": canonical_rpm(material_rpm),
                    "axis_xyz": world[3], "pivot_xyz": world[0],
                    "flex": {
                        "wave_rpm_per_stage_input": wave, "wave_rpm": canonical_rpm(wave_rpm),
                        "frame": world, "shape": shape, "arc_coefficients": coefficients
                    }
                }));
            }
        };
        let axis = t.vector(axis);
        let pivot = t.point(pivot);
        let center = t.point(center);
        let axis_error = (dot(axis, axis) - 1.).abs();
        if !axis_error.is_finite()
            || axis_error >= ALIGNMENT
            || !pivot.into_iter().chain(center).all(f64::is_finite)
            || !(spin * rpm).is_finite()
            || orbit.is_some_and(|rate| !(rate * rpm).is_finite())
        {
            return Err("Invalid rigid motion axis, point or rate.".into());
        }
        let mut result = json!({
            "rpm_per_stage_input": spin, "rpm": canonical_rpm(spin*rpm),
            "axis_xyz": axis, "pivot_xyz": pivot
        });
        if let Some(orbit) = orbit {
            result["orbital_rpm_per_stage_input"] = json!(orbit);
            result["orbital_rpm"] = json!(canonical_rpm(orbit * rpm));
            result["center_xyz"] = json!(center);
        }
        Ok(result)
    }
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Part {
    frame: Frame,
    #[serde(default, deserialize_with = "read_motion")]
    motion: Option<Motion>,
    bounds: Option<Bounds>,
}

fn read_motion<'de, D: Deserializer<'de>>(
    deserializer: D,
) -> std::result::Result<Option<Motion>, D::Error> {
    Option::<Value>::deserialize(deserializer)?
        .map(|record| affine::read_motion_record(record).map_err(serde::de::Error::custom))
        .transpose()
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Stage {
    input: Port,
    output: Port,
    signed_ratio: f64,
    angle: Value,
    bounds: Bounds,
    parts: Vec<Part>,
}

impl Stage {
    fn check(&self) -> Result<()> {
        self.input.check()?;
        self.output.check()?;
        if !self.signed_ratio.is_finite()
            || self.signed_ratio.abs() < 1e-12
            || self.parts.len() > 256
            || !valid_bounds(self.bounds)
            || self
                .parts
                .iter()
                .any(|p| !proper(p.frame) || p.bounds.is_some_and(|b| !valid_bounds(b)))
        {
            return Err("Invalid stage ratio, bounds or part frame.".into());
        }
        Ok(())
    }
}

fn valid_bounds([lo, hi]: Bounds) -> bool {
    (0..3).all(|i| lo[i].is_finite() && hi[i].is_finite() && lo[i] < hi[i])
}

/// Upper bound of box projection relative to the port face, into the free gap.
fn overhang(port: Port, bounds: Bounds, towards: f64) -> f64 {
    let direction = scale(port.direction, towards);
    (0..3)
        .map(|i| {
            let extreme = bounds[usize::from(direction[i] >= 0.)][i];
            (extreme - port.origin[i]) * direction[i]
        })
        .sum::<f64>()
        .max(0.)
}

struct Layout {
    transform: Transform,
    input: Port,
    output: Port,
}

fn layout(stages: &[Stage], angles: &[f64], gaps: &[f64]) -> Vec<Layout> {
    let mut previous = None;
    stages
        .iter()
        .zip(angles)
        .enumerate()
        .map(|(i, (stage, angle))| {
            let target: Port = previous.unwrap_or(stage.input);
            let position = if i == 0 {
                target.origin
            } else {
                add(target.origin, scale(target.direction, gaps[i - 1]))
            };
            let transform = Transform::new(stage.input, target, position, *angle);
            let input = stage.input.placed(&transform);
            let output = stage.output.placed(&transform);
            previous = Some(output);
            Layout {
                transform,
                input,
                output,
            }
        })
        .collect()
}

#[derive(Clone, Copy)]
enum Owner {
    Stage(usize),
    Shaft { index: usize, seat: Option<usize> },
}

impl Owner {
    fn check_pair(self, other: Self) -> bool {
        match (self, other) {
            // These are already separated by their common port-normal plane.
            (Self::Stage(a), Self::Stage(b)) => a.abs_diff(b) > 1,
            (Self::Shaft { index: a, .. }, Self::Shaft { index: b, .. }) => a != b,
            (Self::Shaft { seat, .. }, Self::Stage(i))
            | (Self::Stage(i), Self::Shaft { seat, .. }) => seat != Some(i),
        }
    }

    fn label(self) -> String {
        match self {
            Self::Stage(i) => format!("stage {}", i + 1),
            Self::Shaft { index, .. } => format!("shaft {}–{}", index + 1, index + 2),
        }
    }
}

/// One frame and four axial stations for both placement and emitted geometry.
struct Shaft {
    frame: Frame,
    stations: [f64; 4],
}

impl Shaft {
    fn new(out: Port, input: Port, gap: f64) -> Self {
        let [x, y, z] = basis(out.transverse, out.direction);
        let origin = sub(out.origin, scale(z, out.inside_mm));
        let free_end = out.inside_mm + gap;
        Self {
            frame: [origin, x, y, z],
            stations: [0., out.inside_mm, free_end, free_end + input.inside_mm],
        }
    }
}

/// Oriented box for a stage part, circular cylinder for a shaft span.
/// Only a free shaft span grows: its start stays on the upstream face,
/// its end follows the downstream stage.
struct Envelope {
    owner: Owner,
    center: Point,
    axes: [Point; 3],
    half: Point, // box half-extents, or [radius, radius, axial half-length]
}

impl Envelope {
    fn shaft(
        index: usize,
        seat: Option<usize>,
        [origin, x, y, z]: Frame,
        [low, high]: [f64; 2],
        radius: f64,
    ) -> Self {
        let half_length = (high - low) * 0.5;
        Self {
            owner: Owner::Shaft { index, seat },
            center: add(origin, scale(z, low + half_length)),
            axes: [x, y, z],
            half: [radius, radius, half_length],
        }
    }

    fn projection(&self, axis: Point) -> (f64, f64) {
        let center = dot(axis, self.center);
        let half_width = match self.owner {
            Owner::Stage(_) => self
                .axes
                .iter()
                .zip(self.half)
                .map(|(edge, half)| dot(axis, *edge).abs() * half)
                .sum(),
            Owner::Shaft { .. } => {
                let [x, y, z] = self.axes;
                // Project the emitted disk, retaining the validated basis as authored.
                self.half[2] * dot(axis, z).abs() + self.half[0] * dot(axis, x).hypot(dot(axis, y))
            }
        };
        (center - half_width, center + half_width)
    }

    fn drift(&self, joint: usize, direction: Point, axis: Point) -> (f64, f64) {
        let speed = dot(direction, axis);
        match self.owner {
            Owner::Stage(i) | Owner::Shaft { seat: Some(i), .. } if joint < i => (speed, speed),
            Owner::Shaft { index, seat: None } if joint < index => (speed, speed),
            Owner::Shaft { index, seat: None } if joint == index => (speed.min(0.), speed.max(0.)),
            _ => (0., 0.),
        }
    }
}

fn envelopes(stages: &[Stage], layout: &[Layout], gaps: &[f64]) -> Vec<Envelope> {
    let mut output = Vec::new();
    for (i, (stage, placed)) in stages.iter().zip(layout).enumerate() {
        let axes = LOCAL_AXES.map(|axis| placed.transform.vector(axis));
        for bounds in stage.parts.iter().map(|p| p.bounds.unwrap_or(stage.bounds)) {
            let [lo, hi] = bounds;
            output.push(Envelope {
                owner: Owner::Stage(i),
                axes,
                center: placed.transform.point(scale(add(lo, hi), 0.5)),
                half: scale(sub(hi, lo), 0.5),
            });
        }
        if i > 0 {
            let out = layout[i - 1].output;
            let port = placed.input;
            let Shaft {
                frame,
                stations: [start, upstream_face, downstream_face, end],
            } = Shaft::new(out, port, gaps[i - 1]);
            output.extend([
                Envelope::shaft(
                    i - 1,
                    Some(i - 1),
                    frame,
                    [start, upstream_face],
                    out.radius_mm,
                ),
                Envelope::shaft(
                    i - 1,
                    None,
                    frame,
                    [upstream_face, downstream_face],
                    out.radius_mm.max(port.radius_mm),
                ),
                Envelope::shaft(
                    i - 1,
                    Some(i),
                    frame,
                    [downstream_face, end],
                    port.radius_mm,
                ),
            ]);
        }
    }
    output
}

/// Test basis axes and their nonparallel cross products for separation.
/// This covers box SAT; for a cylinder pair or a cylinder and box, the
/// candidates can prove separation but are not an exhaustive axis set.
/// Each signed separating gap is affine in an individual joint's added length.
/// For an overlap return the first attainable escape along the latest joint.
fn escape(
    a: &Envelope,
    b: &Envelope,
    placed: &[Layout],
    gaps: &[f64],
    nominal: &[f64],
) -> Option<Option<(usize, f64)>> {
    let mut advances = [f64::INFINITY; 3];
    let axes = a
        .axes
        .into_iter()
        .chain(b.axes)
        .chain(a.axes.into_iter().flat_map(|x| b.axes.map(|y| cross(x, y))));
    for axis in axes {
        let length = dot(axis, axis).sqrt();
        if length < ALIGNMENT {
            continue;
        }
        let axis = scale(axis, 1. / length);
        let (alo, ahi) = a.projection(axis);
        let (blo, bhi) = b.projection(axis);
        let gaps_on_axis = [blo - ahi, alo - bhi];
        if gaps_on_axis.iter().any(|d| *d >= -ALIGNMENT) {
            return None;
        }
        for (i, advance) in advances.iter_mut().take(gaps.len()).enumerate() {
            let direction = placed[i].output.direction;
            let (alo, ahi) = a.drift(i, direction, axis);
            let (blo, bhi) = b.drift(i, direction, axis);
            for (gap, derivative) in gaps_on_axis.into_iter().zip([blo - ahi, alo - bhi]) {
                if derivative > ALIGNMENT {
                    let delta = (CLEARANCE_MM - gap) / derivative;
                    if gaps[i] - nominal[i] + delta <= MAX_EXTRA_MM {
                        *advance = advance.min(delta);
                    }
                }
            }
        }
    }
    Some(
        advances
            .into_iter()
            .enumerate()
            .rev()
            .find(|(_, delta)| delta.is_finite()),
    )
}

fn fit_clearances(stages: &[Stage], angles: &[f64]) -> Result<(Vec<Layout>, Vec<f64>)> {
    let nominal: Vec<_> = stages
        .windows(2)
        .map(|p| {
            overhang(p[0].output, p[0].bounds, 1.)
                + overhang(p[1].input, p[1].bounds, -1.)
                + FREE_GAP_MM
        })
        .collect();
    let mut gaps = nominal.clone();
    let mut blocked = String::new();
    for _ in 0..128 {
        control_check()?;
        let placed = layout(stages, angles, &gaps);
        let shapes = envelopes(stages, &placed, &gaps);
        let mut correction = None;
        'pairs: for (i, a) in shapes.iter().enumerate() {
            for b in &shapes[..i] {
                if !a.owner.check_pair(b.owner) {
                    continue;
                }
                if let Some(escape) = escape(a, b, &placed, &gaps, &nominal) {
                    blocked = format!("{} and {}", b.owner.label(), a.owner.label());
                    correction = Some(escape.ok_or_else(|| format!(
                        "Cannot clear {blocked} along the available shaft axes; change a stage roll or order."
                    ))?);
                    break 'pairs;
                }
            }
        }
        match correction {
            None => return Ok((placed, gaps)),
            Some((i, delta)) => gaps[i] += delta,
        }
    }
    Err(format!(
        "Clearance adjustment limit reached for {blocked}; change a stage roll or order."
    ))
}

pub fn plan(args: &Value) -> Result<Value> {
    let stages = args["stages"]
        .as_array()
        .ok_or("Expected an ordered stage list.")?;
    if !(1..=4).contains(&stages.len()) {
        return Err("A transmission requires one to four stages.".into());
    }
    let mut rpm = canonical_rpm(n(args, "input_rpm", 0.)?);
    if args["input_rpm"].is_null() {
        return Err("Input speed is required.".into());
    }
    let mut ratio = 1.;
    let mut rows = Vec::new();
    let mut links = Vec::new();
    let mut ordered = Vec::new();
    let mut angles = Vec::new();
    for (index, row) in stages.iter().enumerate() {
        control_check()?;
        let stage = Stage::deserialize(row).map_err(|e| format!("Stage {}: {e}", index + 1))?;
        stage.check()?;
        angles.push(roll_degrees(&stage.angle)?);
        ordered.push(stage);
    }
    let (placed, gaps) = fit_clearances(&ordered, &angles)?;
    for (index, (stage, position)) in ordered.iter().zip(&placed).enumerate() {
        let Layout {
            transform: t,
            input,
            output,
        } = position;
        if index > 0 {
            let upstream = placed[index - 1].output;
            let Shaft {
                frame,
                stations: [base, upstream_face, downstream_face, length],
            } = Shaft::new(upstream, stage.input, gaps[index - 1]);
            let [start, _, _, u] = frame;
            if !length.is_finite() || !start.into_iter().all(f64::is_finite) {
                return Err("Interstage shaft exceeds the supported numerical range.".into());
            }
            let polarity = f64::from(upstream.speed_sign * stage.input.speed_sign);
            let shaft_rpm = canonical_rpm(rpm * f64::from(upstream.speed_sign));
            let mut sections = vec![[base, upstream.radius_mm]];
            if upstream.radius_mm != stage.input.radius_mm {
                sections.extend([
                    [upstream_face, upstream.radius_mm],
                    [downstream_face, stage.input.radius_mm],
                ]);
            }
            sections.push([length, stage.input.radius_mm]);
            links.push(json!({
                "from": index-1, "to": index, "origin": start,
                "direction": u, "frame": frame,
                "free_start": upstream.origin, "free_end": input.origin,
                "length_mm": length, "sections": sections, "rpm": shaft_rpm
            }));
            rpm = canonical_rpm(rpm * polarity);
            ratio *= polarity;
        }
        input.check()?;
        output.check()?;
        let handle_delta = sub(output.origin, input.origin);
        let handle = add(
            input.origin,
            sub(
                handle_delta,
                scale(input.direction, dot(handle_delta, input.direction)),
            ),
        );
        let coaxial = dot(sub(handle, input.origin), sub(handle, input.origin))
            < ALIGNMENT * ALIGNMENT
            && dot(input.direction, output.direction).abs() > 1. - ALIGNMENT;
        let roll_handle = coaxial.then(|| {
            // Project the unplaced extent onto the input transverse datum,
            // then use the same datum after placement and authored roll.
            let datum = Port {
                direction: stage.input.transverse,
                ..stage.input
            };
            let radius = overhang(datum, stage.bounds, 1.)
                .max(overhang(datum, stage.bounds, -1.))
                .max(stage.input.radius_mm)
                .max(stage.output.radius_mm);
            add(input.origin, scale(input.transverse, radius))
        });
        let parts: Vec<_> = stage
            .parts
            .iter()
            .map(|p| -> Result<_> {
                let frame = t.frame(p.frame);
                if !proper(frame) {
                    return Err("A placed body has an invalid rigid frame.".into());
                }
                let motion = p.motion.as_ref().map(|m| m.placed(t, rpm)).transpose()?;
                Ok(json!({"frame": frame, "motion": motion}))
            })
            .collect::<Result<_>>()?;
        let output_rpm = canonical_rpm(rpm / stage.signed_ratio);
        ratio *= stage.signed_ratio;
        if !output_rpm.is_finite() || !ratio.is_finite() || ratio == 0. {
            return Err("Stage operating results exceed the supported numerical range.".into());
        }
        let mut row = json!({
            "index": index, "input": input, "output": output, "handle": handle,
            "input_rpm": rpm, "output_rpm": output_rpm, "signed_ratio": stage.signed_ratio,
            "frame": t.frame([[0.; 3], [1.,0.,0.], [0.,1.,0.], [0.,0.,1.]]),
            "parts": parts
        });
        if let Some(roll_handle) = roll_handle {
            if !roll_handle.into_iter().all(f64::is_finite) {
                return Err("Stage roll handle exceeds the supported numerical range.".into());
            }
            row["roll_handle"] = json!(roll_handle);
        }
        rows.push(row);
        rpm = output_rpm;
    }
    Ok(json!({"stages": rows, "links": links, "signed_ratio": ratio}))
}

/// Absolute spin plus translation along an orbit in the plane normal to `axis`.
pub(crate) fn orbit(
    spin: f64,
    orbit: f64,
    axis: Point,
    center: Point,
    pivot: Point,
) -> Result<[f64; 16]> {
    let rotated = affine::transform(affine::rotation(orbit, axis, pivot)?, center);
    let mut result = affine::rotation(spin, axis, center)?;
    for (entry, delta) in result[12..15].iter_mut().zip(sub(rotated, center)) {
        *entry += delta;
    }
    Ok(result)
}
