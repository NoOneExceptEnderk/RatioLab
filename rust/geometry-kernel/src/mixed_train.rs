// SPDX-FileCopyrightText: 2026 NoOneExceptEnderk
// SPDX-License-Identifier: GPL-3.0-only
//! Mixed multistage cascade composition for the shared desktop/web kernel.
//!
//! `mixed_train_plan` consumes the validated stage envelope and bore seats
//! taken from real source geometry and returns placements, the speed map and
//! continuous shaft recipes. Millimetres, degrees and RPM; +Z is the
//! right-handed gear axis. Kinematics are exact rationals because tooth
//! counts are integers; only trigonometric layout and the final sampled
//! values are binary64. No fallback solver exists in any other language.
use crate::exact::Rational;
use crate::precision::Result;
use num_traits::{Signed, ToPrimitive, Zero};
use serde_json::{Map, Value, json};

const MAX_STAGES: usize = 4;
const MAX_COUNT: i64 = 1_000_000;
const PLANETARY_PRESSURE_DEG: f64 = 25.;
const PARALLEL_PRESSURE_DEG: f64 = 20.;
/// Millimetres the first input and final output extend past their envelopes.
const END_EXTENSION_MM: i64 = 5;

/// Exact rational from an integer tooth count or millimetre constant.
fn rational(n: i64) -> Rational {
    Rational::from_integer(n.into())
}

/// Required exact numeric source; missing, malformed or irrational spellings
/// are rejected. Decimal strings and rational expressions keep provenance.
fn exact(a: &Value, key: &str) -> Result<Rational> {
    crate::exact::number(a, key, None)?
        .ok_or_else(|| format!("{key}: an exact numeric source is required"))
}

fn value_exact(v: &Value, key: &str) -> Result<Rational> {
    crate::exact::expression(v)?
        .ok_or_else(|| format!("{key}: an exact numeric source is required"))
}

/// One correctly rounded binary64 sampling of an exact source.
fn sampled(q: &Rational, key: &str) -> Result<f64> {
    let v = q
        .to_f64()
        .filter(|v| v.is_finite())
        .ok_or_else(|| format!("{key}: sampled value exceeds binary64 range"))?;
    if !q.is_zero() && v == 0. {
        return Err(format!("{key}: sampled value is below binary64 resolution"));
    }
    Ok(v)
}

fn positive(q: &Rational, key: &str) -> Result<()> {
    if q.is_positive() {
        Ok(())
    } else {
        Err(format!("{key}: a positive value is required"))
    }
}

/// Positive integer tooth/member count within the kernel domain.
fn count(a: &Value, key: &str) -> Result<i64> {
    let q = exact(a, key)?;
    if !q.is_integer() {
        return Err(format!("{key}: an integer count is required"));
    }
    let n = q
        .to_i64()
        .ok_or_else(|| format!("{key}: integer count exceeds the kernel domain"))?;
    if !(1..=MAX_COUNT).contains(&n) {
        return Err(format!("{key}: must be an integer from 1 to {MAX_COUNT}"));
    }
    Ok(n)
}

fn constraint(id: &str, fields: &[String], message: &str, remedy: &str) -> String {
    crate::diagnostic::constraint(
        id,
        &fields.iter().map(String::as_str).collect::<Vec<_>>(),
        message,
        remedy,
    )
}

/// Plan one cascade of one to four mixed stages. The stage envelope and bore
/// seats are supplied by the adapter from real source geometry; this operation
/// owns the composition, the speed map and the continuous shaft spans.
pub fn plan(a: &Value) -> Result<Value> {
    crate::protocol::control_check()?;
    let input_rpm = exact(a, "input_rpm")?;
    let bore = exact(a, "bore")?;
    positive(&bore, "bore")?;
    let bore_radius = &bore / &rational(2);
    let stages = a
        .get("stages")
        .and_then(Value::as_array)
        .ok_or("stages must be an array of one to four stages")?;
    if stages.is_empty() || stages.len() > MAX_STAGES {
        return Err(format!(
            "A mixed train requires between 1 and {MAX_STAGES} stages"
        ));
    }
    struct Level {
        z: Rational,
        origin: [f64; 2],
        output: [f64; 2],
        z_min: Rational,
        z_max: Rational,
        input_end: Rational,
        output_start: Rational,
        output_rpm: Rational,
        hollow: bool,
    }
    let mut levels: Vec<Level> = Vec::with_capacity(stages.len());
    let mut rows: Vec<Value> = Vec::with_capacity(stages.len());
    let mut speed = input_rpm.clone();
    let mut total = rational(1);
    let mut z = rational(0);
    let mut origin = [0.; 2];
    for (index, s) in stages.iter().enumerate() {
        crate::protocol::control_check()?;
        let at = |key: &str| format!("stages[{index}].{key}");
        let kind = match s.get("kind").and_then(Value::as_str) {
            Some("planetary") => "planetary",
            Some("parallel") => "parallel",
            _ => {
                return Err(constraint(
                    "mixed_train.kind",
                    &[at("kind")],
                    "Unsupported stage kind; only planetary and parallel stages are composed.",
                    "Choose a planetary or parallel stage kind.",
                ));
            }
        };
        let planetary = kind == "planetary";
        let module = exact(s, "module")?;
        positive(&module, &at("module"))?;
        let spacing = if index == 0 {
            None
        } else {
            let q = exact(s, "spacing")?;
            if q.is_negative() {
                return Err(constraint(
                    "mixed_train.spacing",
                    &[at("spacing")],
                    "Stage spacing is a nonnegative minimum pitch between datum planes.",
                    "Increase the stage spacing to a nonnegative value.",
                ));
            }
            Some(q)
        };
        let hollow = if index == 0 {
            if s.get("link").is_some_and(|v| !v.is_null()) {
                return Err("The first stage has no incoming link; omit its link key.".into());
            }
            false
        } else {
            match s.get("link").and_then(Value::as_str) {
                Some("plain") => false,
                Some("hollow") => true,
                _ => {
                    return Err(constraint(
                        "mixed_train.link",
                        &[at("link")],
                        "Unsupported shaft link; only plain and hollow links are composed.",
                        "Choose a plain or hollow link.",
                    ));
                }
            }
        };
        let (z_min, z_max) = (exact(s, "z_min")?, exact(s, "z_max")?);
        let (input_start, input_end) = (exact(s, "input_start")?, exact(s, "input_end")?);
        let (output_start, output_end) = (exact(s, "output_start")?, exact(s, "output_end")?);
        for (key, lo, hi) in [
            ("tooth interval z_min..z_max", &z_min, &z_max),
            ("input seat interval", &input_start, &input_end),
            ("output seat interval", &output_start, &output_end),
        ] {
            if lo >= hi {
                return Err(constraint(
                    "mixed_train.interval",
                    &[
                        at("z_min"),
                        at("z_max"),
                        at("input_start"),
                        at("input_end"),
                        at("output_start"),
                        at("output_end"),
                    ],
                    &format!("stages[{index}]: the {key} must be nonempty."),
                    "Give each local interval a strictly greater end value.",
                ));
            }
        }
        if input_start < z_min || z_max < input_end || output_start < z_min || z_max < output_end {
            return Err(constraint(
                "mixed_train.seat_containment",
                &[
                    at("z_min"),
                    at("z_max"),
                    at("input_start"),
                    at("input_end"),
                    at("output_start"),
                    at("output_end"),
                ],
                &format!(
                    "stages[{index}]: both seat intervals must lie inside the tooth interval z_min..z_max."
                ),
                "Move the input and output seat intervals inside the tooth interval.",
            ));
        }
        // A planetary stage carries the input and output on the same axis, so
        // the input seat must end before the output seat begins; reversed or
        // overlapping seats make the shafts collide.
        if planetary && output_start < input_end {
            return Err(constraint(
                "mixed_train.shaft_overlap",
                &[
                    at("input_start"),
                    at("input_end"),
                    at("output_start"),
                    at("output_end"),
                ],
                &format!(
                    "stages[{index}]: a planetary stage needs input_end <= output_start; reversed seats overlap the shafts."
                ),
                "Give the input seat a strictly earlier span than the output seat.",
            ));
        }
        if let Some(spacing) = &spacing {
            let previous = levels.last().unwrap();
            let spaced = &previous.z + spacing;
            let cleared = &previous.z + &previous.z_max - &z_min + rational(1) / rational(2);
            z = spaced.max(cleared);
        }
        // The signed ratio is always input/output, independent of speed:
        // (zs+zr)/zs for the fixed-ring planetary stage and −wheel/pinion
        // for the external pair, so every stage divides its incoming RPM.
        let (output_xy, stage_rpm, signed, rates, rotation) = if planetary {
            let sun = count(s, "sun")?;
            let planet = count(s, "planet")?;
            let planets = count(s, "planets")?;
            let ring = sun + 2 * planet;
            if (sun + ring) % planets != 0 {
                return Err(constraint(
                    "mixed_train.planet_spacing",
                    &[at("sun"), at("planet"), at("planets")],
                    "Equally spaced planets require (sun + ring) teeth divisible by the planet count.",
                    "Change the planet count or the sun/planet teeth so the assembly condition holds.",
                ));
            }
            let zs = rational(sun);
            let zr = rational(ring);
            let zp = rational(planet);
            // KHK Gear Systems §17.1: fixed ring, sun input, carrier output.
            let carrier = &speed * &zs / (&zs + &zr);
            let planet_spin = &carrier - &zs / &zp * (&speed - &carrier);
            // Input/output for the fixed-ring planetary stage.
            let signed = (&zs + &zr) / &zs;
            let rates = vec![
                ("sun", speed.clone()),
                ("carrier", carrier.clone()),
                ("planet", planet_spin),
                ("ring", rational(0)),
            ];
            // A planetary stage keeps the output on the input axis; its
            // placement angle is zero and unrelated to the speed ratio.
            (origin, carrier, signed, rates, 0.)
        } else {
            let pinion = count(s, "pinion")?;
            let wheel = count(s, "wheel")?;
            // Centre distance from the validated pair, checked against the
            // nominal spur pair centre distance m·(z1+z2)/2. The supplied
            // value is the working centre distance and places the output.
            let nominal = &module * (&rational(pinion) + &rational(wheel)) / &rational(2);
            let given = match s.get("center_distance_mm").filter(|v| !v.is_null()) {
                Some(v) => {
                    let given = value_exact(v, &at("center_distance_mm"))?;
                    positive(&given, &at("center_distance_mm"))?;
                    if (&given - &nominal).abs() > rational(1) / rational(100) {
                        return Err(constraint(
                            "mixed_train.center_distance",
                            &[
                                at("center_distance_mm"),
                                at("pinion"),
                                at("wheel"),
                                at("module"),
                            ],
                            "The supplied centre distance does not match the nominal spur pair.",
                            "Supply the working centre distance of the generated pair or omit it to use the nominal value.",
                        ));
                    }
                    Some(given)
                }
                None => None,
            };
            let centre_q = given.unwrap_or(nominal);
            let angle = match s.get("angle").filter(|v| !v.is_null()) {
                Some(v) => sampled(&value_exact(v, &at("angle"))?, &at("angle"))?.to_radians(),
                None => 0.,
            };
            let centre = sampled(&centre_q, &at("center_distance_mm"))?;
            let displacement = [centre * angle.cos(), centre * angle.sin()];
            let output = [origin[0] + displacement[0], origin[1] + displacement[1]];
            let error_x = (output[0] - origin[0]) - displacement[0];
            let error_y = (output[1] - origin[1]) - displacement[1];
            // Bound the loss relative to this stage's centre distance, not to
            // the accumulated origin. A large origin can erase one component
            // while the output axis still compares unequal to the input.
            if output.iter().any(|v| !v.is_finite())
                || output == origin
                || error_x.hypot(error_y) / centre > f64::EPSILON.sqrt()
            {
                return Err(constraint(
                    "mixed_train.coordinates",
                    &[at("output_xy"), at("center_distance_mm"), at("module")],
                    &format!(
                        "stages[{index}]: binary64 cannot represent the parallel axis displacement."
                    ),
                    "Adjust the accumulated offsets or the centre distance so both axes stay representable.",
                ));
            }
            // A parallel stage carries the two shafts on distinct XY axes, so
            // their seats may overlap along Z only while the shaft diameters
            // (each half the bore) clear each other at the actual centre.
            if bore > centre_q {
                return Err(constraint(
                    "mixed_train.shaft_collision",
                    &[at("center_distance_mm"), "bore".to_string()],
                    &format!(
                        "stages[{index}]: the input and output shaft diameters collide at the actual centre distance."
                    ),
                    "Increase the centre distance or reduce the bore so both shafts fit side by side.",
                ));
            }
            let signed = -rational(wheel) / rational(pinion);
            let wheel_rpm = &speed / &signed;
            let rates = vec![("pinion", speed.clone()), ("wheel", wheel_rpm.clone())];
            (output, wheel_rpm, signed, rates, angle)
        };
        let signed_out = sampled(&signed, &at("signed_ratio"))?;
        rows.push(json!({"stage": index + 1,
            "kind": kind,
            "input_rpm": sampled(&speed, &at("input_rpm"))?,
            "output_rpm": sampled(&stage_rpm, &at("output_rpm"))?,
            "ratio": sampled(&signed.abs(), &at("ratio"))?,
            "signed_ratio": signed_out,
            "origin_xy": origin,
            "output_xy": output_xy,
            "z_mm": sampled(&z, &at("z_mm"))?,
            "pressure_deg": if planetary { PLANETARY_PRESSURE_DEG } else { PARALLEL_PRESSURE_DEG },
            "rotation_rad": rotation,
            "rates_rpm": rates
                .into_iter()
                .map(|(k, v)| {
                    sampled(&v, &at("rates_rpm")).map(|value| (k.to_string(), json!(value)))
                })
                .collect::<Result<Map<String, Value>>>()?
        }));
        total = &total * &signed;
        let next_speed = stage_rpm.clone();
        levels.push(Level {
            z: z.clone(),
            origin,
            output: output_xy,
            z_min,
            z_max,
            input_end,
            output_start,
            output_rpm: stage_rpm,
            hollow,
        });
        speed = next_speed;
        origin = output_xy;
    }
    // Continuous shafts. The first input starts 5 mm outside the first
    // envelope; each intermediate runs from the preceding output seat start
    // to the next input seat end; the last output ends 5 mm beyond the final
    // envelope. An intermediate is attributed to its driving stage.
    let mut shafts = Vec::with_capacity(stages.len() + 1);
    let last = levels.len() - 1;
    let first = &levels[0];
    let z0 = &first.z + &first.z_min - rational(END_EXTENSION_MM);
    let z1 = &first.z + &first.input_end;
    shafts.push(shaft(
        1,
        "input",
        first.origin,
        (&z0, &z1),
        &bore_radius,
        &rational(0),
        &input_rpm,
    )?);
    for index in 1..=last {
        let from = &levels[index - 1];
        let to = &levels[index];
        let z0 = &from.z + &from.output_start;
        let z1 = &to.z + &to.input_end;
        // A hollow link leaves an inner radius of half the outer radius.
        let bore = if to.hollow {
            &bore_radius / &rational(2)
        } else {
            rational(0)
        };
        shafts.push(shaft(
            index,
            "intermediate",
            from.output,
            (&z0, &z1),
            &bore_radius,
            &bore,
            &from.output_rpm,
        )?);
    }
    let final_level = &levels[last];
    let z0 = &final_level.z + &final_level.output_start;
    let z1 = &final_level.z + &final_level.z_max + rational(END_EXTENSION_MM);
    shafts.push(shaft(
        stages.len(),
        "output",
        final_level.output,
        (&z0, &z1),
        &bore_radius,
        &rational(0),
        &final_level.output_rpm,
    )?);
    Ok(json!({"signed_ratio": sampled(&total, "signed_ratio")?,
        "stage_results": rows, "shafts": shafts}))
}

/// One continuous shaft row: `z_mm` is the low end and `width` the full span.
/// `span` carries the two exact endpoints as a tuple so the composed ends
/// stay auditable and cannot drift apart at the call site.
fn shaft(
    stage: usize,
    role: &str,
    center: [f64; 2],
    span: (&Rational, &Rational),
    radius: &Rational,
    bore: &Rational,
    rpm: &Rational,
) -> Result<Value> {
    let (z0, z1) = span;
    let width = z1 - z0;
    if !width.is_positive() {
        return Err(constraint(
            "mixed_train.shaft_span",
            &[format!("shafts[{stage}].{role}")],
            "Composed shaft span is not positive; check the seat intervals and stage spacing.",
            "Separate the input and output seats or increase the stage spacing.",
        ));
    }
    let low = sampled(z0, "shaft z_mm")?;
    let high = sampled(z1, "shaft z1_mm")?;
    let width = sampled(&width, "shaft width")?;
    // Consumers reconstruct the end from the emitted start and width.
    let end = low + width;
    if low == high || !end.is_finite() || end <= low {
        return Err(constraint(
            "mixed_train.shaft_endpoint",
            &[format!("shafts[{stage}].{role}")],
            "The composed shaft endpoints must be finite and distinct when reconstructed from the shaft start and width.",
            "Reduce the stage spacing so the shaft span stays representable.",
        ));
    }
    Ok(json!({"stage": stage, "role": role, "center_xy": center,
        "z_mm": low,
        "width": width,
        "radius_mm": sampled(radius, "shaft radius_mm")?,
        "bore_radius_mm": sampled(bore, "shaft bore_radius_mm")?,
        "rpm": sampled(rpm, "shaft rpm")?}))
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::json;

    fn merge(base: Value, extra: Value) -> Value {
        let mut a = base.as_object().unwrap().clone();
        a.extend(extra.as_object().unwrap().clone());
        json!(a)
    }

    /// Local seat envelope shared by the cascade tests: tooth plane 0..10 mm,
    /// input seat 1..4 mm, output seat 6..9 mm, all local to the stage datum.
    fn stage(kind: &str, extra: Value) -> Value {
        merge(
            json!({"kind":kind,"module":2.,"spacing":29.,
                "z_min":0.,"z_max":10.,"input_start":1.,"input_end":4.,
                "output_start":6.,"output_end":9.}),
            extra,
        )
    }

    fn planetary(extra: Value) -> Value {
        stage(
            "planetary",
            merge(json!({"sun":18,"planet":12,"planets":4}), extra),
        )
    }

    fn parallel(extra: Value) -> Value {
        stage("parallel", merge(json!({"pinion":54,"wheel":18}), extra))
    }

    fn example() -> Value {
        json!({"input_rpm":3000.,"bore":6.,"stages":[
            planetary(json!({})),
            planetary(json!({"link":"plain"})),
            // A reduction pair: pinion 18, wheel 54, module 1.5, 90° axis.
            // Its seats span the whole local tooth interval because a
            // parallel stage carries the two shafts on distinct XY axes.
            parallel(json!({"pinion":18,"wheel":54,"angle":90.,
                "center_distance_mm":54.,"module":1.5,"link":"plain",
                "input_start":0.,"input_end":10.,"output_start":0.,"output_end":10.})),
            planetary(json!({"link":"plain"})),
        ]})
    }

    #[test]
    fn mixed_train_rejects_collapsed_parallel_axes() {
        for angle in [0., 45.] {
            let args = json!({"input_rpm":100., "bore":0.5, "stages":[
                parallel(json!({"pinion":1, "wheel":1, "module":1e18, "angle":0.})),
                parallel(json!({"pinion":1, "wheel":1, "module":1., "angle":angle, "link":"plain"}))
            ]});
            let error = plan(&args).unwrap_err();
            assert!(error.contains("mixed_train.coordinates"), "{error}");
        }
    }

    #[test]
    fn mixed_train_rejects_shaft_end_collapsed_from_emitted_width() {
        let args = json!({"input_rpm":100., "bore":6., "stages":[
            planetary(json!({})),
            planetary(json!({"spacing":"1e18", "output_start":63, "output_end":64,
                             "z_max":65, "link":"plain"}))
        ]});
        let error = plan(&args).unwrap_err();
        assert!(error.contains("mixed_train.shaft_endpoint"), "{error}");
    }

    /// The approved example: P/P/pair/P with a genuine 18/54 reduction,
    /// 90° wheel axis at (0,54), 3000 → 900 → 270 → −90 → −27. The signed
    /// per-stage ratios are [10/3, 10/3, −3, 10/3] and the exact total is
    /// −1000/9, independent of the input speed.
    #[test]
    fn mixed_train_example_cascade() {
        let out = plan(&example()).unwrap();
        assert_eq!(out.as_object().unwrap().len(), 3);
        assert!(out["stage_results"].as_array().unwrap().len() == 4);
        let speeds: Vec<f64> = out["stage_results"]
            .as_array()
            .unwrap()
            .iter()
            .map(|q| q["output_rpm"].as_f64().unwrap())
            .collect();
        for (got, want) in speeds.iter().zip([900., 270., -90., -27.]) {
            assert!((got - want).abs() < 1e-9, "{got} != {want}");
        }
        assert!((out["signed_ratio"].as_f64().unwrap() + 1000. / 9.).abs() < 1e-12);
        let rows = out["stage_results"].as_array().unwrap();
        // Per-stage local signed ratios (input/output) and magnitudes.
        for ((row, signed), abs) in rows.iter().zip([10. / 3., 10. / 3., -3., 10. / 3.]).zip([
            10. / 3.,
            10. / 3.,
            3.,
            10. / 3.,
        ]) {
            assert!((row["signed_ratio"].as_f64().unwrap() - signed).abs() < 1e-12);
            assert!((row["ratio"].as_f64().unwrap() - abs).abs() < 1e-12);
        }
        assert_eq!(rows[0]["kind"], "planetary");
        assert_eq!(rows[2]["kind"], "parallel");
        assert_eq!(rows[0]["pressure_deg"], 25.);
        assert_eq!(rows[2]["pressure_deg"], 20.);
        // Fixed ring, sun input, carrier output: KHK §17.1 rates.
        let rates = &rows[0]["rates_rpm"];
        for (key, want) in [
            ("sun", 3000.),
            ("carrier", 900.),
            ("planet", -2250.),
            ("ring", 0.),
        ] {
            assert!(
                (rates[key].as_f64().unwrap() - want).abs() < 1e-9,
                "{key}: {} != {want}",
                rates[key]
            );
        }
        let pair = &rows[2]["rates_rpm"];
        assert!((pair["pinion"].as_f64().unwrap() - 270.).abs() < 1e-9);
        assert!((pair["wheel"].as_f64().unwrap() + 90.).abs() < 1e-9);
        // Wheel axis at (0,54) for 90°; downstream planetary axes follow it.
        let pair_row = &rows[2];
        assert!(pair_row["origin_xy"][0].as_f64().unwrap().abs() < 1e-9);
        assert!(pair_row["output_xy"][0].as_f64().unwrap().abs() < 1e-9);
        assert!((pair_row["output_xy"][1].as_f64().unwrap() - 54.).abs() < 1e-9);
        // The fourth stage input follows the shifted wheel axis at (0,54).
        assert!(rows[3]["origin_xy"][0].as_f64().unwrap().abs() < 1e-9);
        assert!((rows[3]["origin_xy"][1].as_f64().unwrap() - 54.).abs() < 1e-9);
        assert!((rows[3]["output_xy"][1].as_f64().unwrap() - 54.).abs() < 1e-9);
        // Datum planes: spacing dominates the envelope term here.
        for (i, row) in rows.iter().enumerate() {
            assert!((row["z_mm"].as_f64().unwrap() - 29. * i as f64).abs() < 1e-9);
        }
        // rotation_rad is the XY placement angle for a parallel stage and 0
        // for a planetary stage; it is unrelated to the speed ratio.
        for i in [0usize, 1, 3] {
            assert_eq!(rows[i]["rotation_rad"].as_f64().unwrap(), 0.);
        }
        assert!(
            (rows[2]["rotation_rad"].as_f64().unwrap() - std::f64::consts::FRAC_PI_2).abs() < 1e-12
        );
        // Shafts: first input, three intermediates, final output.
        let shafts = out["shafts"].as_array().unwrap();
        assert_eq!(shafts.len(), 5);
        assert_eq!(shafts[0]["role"], "input");
        assert_eq!(shafts[0]["stage"], 1);
        assert!((shafts[0]["z_mm"].as_f64().unwrap() + 5.).abs() < 1e-9);
        assert!((shafts[0]["width"].as_f64().unwrap() - 9.).abs() < 1e-9);
        assert!((shafts[0]["radius_mm"].as_f64().unwrap() - 3.).abs() < 1e-9);
        assert_eq!(shafts[0]["bore_radius_mm"], 0.);
        assert!((shafts[0]["rpm"].as_f64().unwrap() - 3000.).abs() < 1e-9);
        // Intermediate 1: stage 1 drives it; from output seat start (0+6)
        // to next input seat end (29+4).
        assert_eq!(shafts[1]["role"], "intermediate");
        assert_eq!(shafts[1]["stage"], 1);
        assert!((shafts[1]["z_mm"].as_f64().unwrap() - 6.).abs() < 1e-9);
        assert!((shafts[1]["width"].as_f64().unwrap() - 27.).abs() < 1e-9);
        assert!((shafts[1]["rpm"].as_f64().unwrap() - 900.).abs() < 1e-9);
        // Intermediate 2 carries stage 2 output into the pair stage.
        assert_eq!(shafts[2]["stage"], 2);
        assert!((shafts[2]["z_mm"].as_f64().unwrap() - 35.).abs() < 1e-9);
        assert!((shafts[2]["rpm"].as_f64().unwrap() - 270.).abs() < 1e-9);
        // Intermediate 3 follows the shifted pair output axis at (0,54).
        assert_eq!(shafts[3]["stage"], 3);
        assert!(shafts[3]["center_xy"][0].as_f64().unwrap().abs() < 1e-9);
        assert!((shafts[3]["center_xy"][1].as_f64().unwrap() - 54.).abs() < 1e-9);
        assert!((shafts[3]["rpm"].as_f64().unwrap() + 90.).abs() < 1e-9);
        // Final output ends 5 mm beyond the last envelope.
        assert_eq!(shafts[4]["role"], "output");
        assert_eq!(shafts[4]["stage"], 4);
        assert!((shafts[4]["z_mm"].as_f64().unwrap() - 93.).abs() < 1e-9);
        assert!((shafts[4]["width"].as_f64().unwrap() - 9.).abs() < 1e-9);
        assert!((shafts[4]["rpm"].as_f64().unwrap() + 27.).abs() < 1e-9);
        // The final output follows the shifted wheel axis at (0,54).
        assert!(shafts[4]["center_xy"][0].as_f64().unwrap().abs() < 1e-9);
        assert!((shafts[4]["center_xy"][1].as_f64().unwrap() - 54.).abs() < 1e-9);
    }

    /// Zero and reversed input: outputs follow the sign, ratios stay kinematic.
    #[test]
    fn mixed_train_zero_and_reverse_input() {
        let mut zero = example();
        zero["input_rpm"] = json!(0.);
        let out = plan(&zero).unwrap();
        for row in out["stage_results"].as_array().unwrap() {
            assert_eq!(row["input_rpm"].as_f64().unwrap(), 0.);
            assert_eq!(row["output_rpm"].as_f64().unwrap(), 0.);
        }
        for shaft in out["shafts"].as_array().unwrap() {
            assert_eq!(shaft["rpm"].as_f64().unwrap(), 0.);
        }
        // The total ratio is a kinematic product: −1000/9 even at zero speed.
        assert!((out["signed_ratio"].as_f64().unwrap() + 1000. / 9.).abs() < 1e-12);
        let mut reverse = example();
        reverse["input_rpm"] = json!(-3000.);
        let out = plan(&reverse).unwrap();
        let speeds: Vec<f64> = out["stage_results"]
            .as_array()
            .unwrap()
            .iter()
            .map(|q| q["output_rpm"].as_f64().unwrap())
            .collect();
        for (got, want) in speeds.iter().zip([-900., -270., 90., 27.]) {
            assert!((got - want).abs() < 1e-9, "{got} != {want}");
        }
        assert!((out["signed_ratio"].as_f64().unwrap() + 1000. / 9.).abs() < 1e-12);
        // A single stage composes with only the two terminal shafts.
        let one = json!({"input_rpm":1000.,"bore":5.,"stages":[planetary(json!({}))]});
        let out = plan(&one).unwrap();
        assert_eq!(out["stage_results"].as_array().unwrap().len(), 1);
        assert_eq!(out["shafts"].as_array().unwrap().len(), 2);
        assert!((out["stage_results"][0]["output_rpm"].as_f64().unwrap() - 300.).abs() < 1e-9);
        // Sun 18, ring 42: signed ratio (zs+zr)/zs = 10/3, output = 1000/(10/3).
        assert!(
            (out["stage_results"][0]["signed_ratio"].as_f64().unwrap() - 10. / 3.).abs() < 1e-12
        );
        assert!((out["signed_ratio"].as_f64().unwrap() - 10. / 3.).abs() < 1e-12);
        assert!((out["shafts"][0]["radius_mm"].as_f64().unwrap() - 2.5).abs() < 1e-9);
    }

    /// A hollow link leaves an inner radius of half the outer radius.
    #[test]
    fn mixed_train_hollow_link() {
        let mut a = example();
        a["stages"][1]["link"] = json!("hollow");
        let out = plan(&a).unwrap();
        let shafts = out["shafts"].as_array().unwrap();
        assert!((shafts[1]["bore_radius_mm"].as_f64().unwrap() - 1.5).abs() < 1e-9);
        for index in [0, 2, 3, 4] {
            assert_eq!(shafts[index]["bore_radius_mm"], 0.);
        }
    }

    /// All-parallel cascade: each wheel axis walks from the previous output.
    #[test]
    fn mixed_train_all_pair_stages() {
        let a = json!({"input_rpm":100.,"bore":4.,"stages":[
            stage("parallel", json!({"pinion":20,"wheel":40,"angle":0.,
                "center_distance_mm":60.})),
            stage("parallel", json!({"pinion":20,"wheel":40,"angle":90.,
                "center_distance_mm":60.,"link":"plain"})),
            stage("parallel", json!({"pinion":20,"wheel":40,"angle":180.,
                "center_distance_mm":60.,"link":"hollow"})),
        ]});
        let out = plan(&a).unwrap();
        let rows = out["stage_results"].as_array().unwrap();
        let xy = |row: &Value, key: &str| -> [f64; 2] {
            [row[key][0].as_f64().unwrap(), row[key][1].as_f64().unwrap()]
        };
        assert!(xy(&rows[0], "origin_xy")[0].abs() < 1e-9);
        assert!((xy(&rows[0], "output_xy")[0] - 60.).abs() < 1e-9);
        assert!((xy(&rows[1], "origin_xy")[0] - 60.).abs() < 1e-9);
        assert!((xy(&rows[1], "output_xy")[1] - 60.).abs() < 1e-9);
        assert!((xy(&rows[2], "origin_xy")[1] - 60.).abs() < 1e-9);
        assert!(xy(&rows[2], "output_xy")[0].abs() < 1e-9);
        assert!((xy(&rows[2], "output_xy")[1] - 60.).abs() < 1e-9);
        for row in rows {
            // Each 20/40 pair: signed ratio input/output = −wheel/pinion = −2.
            assert!((row["signed_ratio"].as_f64().unwrap() + 2.).abs() < 1e-12);
            assert!((row["ratio"].as_f64().unwrap() - 2.).abs() < 1e-12);
            assert!((row["pressure_deg"].as_f64().unwrap() - 20.).abs() < 1e-12);
        }
        // Outputs divide the incoming RPM: 100 → −50 → 25 → −12.5.
        assert!((rows[0]["output_rpm"].as_f64().unwrap() + 50.).abs() < 1e-9);
        assert!((rows[1]["output_rpm"].as_f64().unwrap() - 25.).abs() < 1e-9);
        assert!((rows[2]["output_rpm"].as_f64().unwrap() + 12.5).abs() < 1e-9);
        assert!((out["signed_ratio"].as_f64().unwrap() + 8.).abs() < 1e-9);
        let shafts = out["shafts"].as_array().unwrap();
        assert_eq!(shafts.len(), 4);
        assert!((xy_val(&shafts[1], "center_xy")[0] - 60.).abs() < 1e-9);
        assert!((xy_val(&shafts[2], "center_xy")[1] - 60.).abs() < 1e-9);
        assert!((xy_val(&shafts[3], "center_xy")[1] - 60.).abs() < 1e-9);
        // The hollow link (stage 3 input) has half inner radius.
        assert!((shafts[2]["bore_radius_mm"].as_f64().unwrap() - 1.).abs() < 1e-9);
        assert_eq!(shafts[1]["bore_radius_mm"], 0.);
    }

    fn xy_val(value: &Value, key: &str) -> [f64; 2] {
        [
            value[key][0].as_f64().unwrap(),
            value[key][1].as_f64().unwrap(),
        ]
    }

    /// A genuine 54/18 overdrive pair: the wheel turns three times faster in
    /// the opposite direction. Signed ratio −1/3, output = 100/−(1/3) = −300.
    #[test]
    fn mixed_train_overdrive_pair() {
        let a = json!({"input_rpm":100.,"bore":6.,"stages":[
            stage("parallel", json!({"pinion":54,"wheel":18,"module":2.,"angle":0.,
                "center_distance_mm":72.}))]});
        let out = plan(&a).unwrap();
        let row = &out["stage_results"][0];
        assert!((row["signed_ratio"].as_f64().unwrap() + 1. / 3.).abs() < 1e-12);
        assert!((row["ratio"].as_f64().unwrap() - 1. / 3.).abs() < 1e-12);
        assert!((row["output_rpm"].as_f64().unwrap() + 300.).abs() < 1e-9);
        assert!((out["signed_ratio"].as_f64().unwrap() + 1. / 3.).abs() < 1e-12);
    }

    /// A parallel stage keeps its seats inside the tooth interval, allows the
    /// two seats to overlap along Z (distinct XY axes) and accepts touching
    /// shafts; a supplied centre distance is the actual placement distance.
    #[test]
    fn mixed_train_parallel_seats_and_actual_centre() {
        // Touching shafts: bore diameter equals the centre distance, accepted.
        let touching = json!({"input_rpm":100.,"bore":54.,"stages":[
            stage("parallel", json!({"pinion":18,"wheel":54,"module":1.5,
                "angle":90.,"input_start":0.,"input_end":10.,
                "output_start":0.,"output_end":10.}))]});
        let out = plan(&touching).unwrap();
        assert_eq!(out["stage_results"].as_array().unwrap().len(), 1);
        // The actual centre distance 54.005 places the wheel axis at 54.005.
        let mut tight = example();
        tight["stages"][2]["center_distance_mm"] = json!(54.005);
        let out = plan(&tight).unwrap();
        let row = &out["stage_results"][2];
        assert!(row["origin_xy"][0].as_f64().unwrap().abs() < 1e-9);
        assert!((row["output_xy"][1].as_f64().unwrap() - 54.005).abs() < 1e-9);
    }

    /// Two finite 1e308 XY offsets must not silently sum to infinity.
    #[test]
    fn mixed_train_xy_overflow_rejected() {
        let a = json!({"input_rpm":100.,"bore":6.,"stages":[
            stage("parallel", json!({"pinion":1,"wheel":1,"module":1e308,"angle":0.})),
            stage("parallel", json!({"pinion":1,"wheel":1,"module":1e308,"angle":0.,
                "link":"plain"})),
        ]});
        let error = plan(&a).unwrap_err();
        assert!(error.contains("stages[1]"), "{error}");
    }

    /// With zero spacing the envelope term sets the datum: each stage starts
    /// 0.5 mm beyond the previous envelope end.
    #[test]
    fn mixed_train_datum_envelope_clearance() {
        let mut a = example();
        for stage in a["stages"].as_array_mut().unwrap() {
            stage["spacing"] = json!(0.);
        }
        let out = plan(&a).unwrap();
        for (i, row) in out["stage_results"].as_array().unwrap().iter().enumerate() {
            let want = 10.5 * i as f64;
            assert!(
                (row["z_mm"].as_f64().unwrap() - want).abs() < 1e-9,
                "stage {}: {}",
                i + 1,
                row["z_mm"]
            );
        }
    }

    /// Finite inputs must produce finite values; binary64 overflow is rejected.
    #[test]
    fn mixed_train_finite_values() {
        let mut big = example();
        big["input_rpm"] = json!("1e300");
        let out = plan(&big).unwrap();
        let final_row = &out["stage_results"][3];
        let value = final_row["output_rpm"].as_f64().unwrap();
        assert!(value.is_finite() && value < 0.);
        assert!((value + 9e297).abs() < 1e290);
        let mut overflow = example();
        overflow["input_rpm"] = json!("1e400");
        assert!(plan(&overflow).is_err());
        let mut nan = example();
        nan["stages"][0]["z_min"] = json!("NaN");
        assert!(plan(&nan).is_err());
    }

    /// Malformed or unsupported data is rejected with descriptive errors.
    #[test]
    fn mixed_train_invalid_data_rejected() {
        let cases: Vec<(String, Value)> = vec![
            ("no stages".into(), {
                let mut a = example();
                a["stages"] = json!([]);
                a
            }),
            ("five stages".into(), {
                let mut a = example();
                a["stages"]
                    .as_array_mut()
                    .unwrap()
                    .push(planetary(json!({"link":"plain"})));
                a
            }),
            ("missing module".into(), {
                let mut a = example();
                a["stages"][0].as_object_mut().unwrap().remove("module");
                a
            }),
            ("zero module".into(), {
                let mut a = example();
                a["stages"][0]["module"] = json!(0.);
                a
            }),
            ("malformed module".into(), {
                let mut a = example();
                a["stages"][0]["module"] = json!("abc");
                a
            }),
            ("fractional teeth".into(), {
                let mut a = example();
                a["stages"][0]["sun"] = json!(18.5);
                a
            }),
            ("zero teeth".into(), {
                let mut a = example();
                a["stages"][0]["planet"] = json!(0);
                a
            }),
            ("missing planets".into(), {
                let mut a = example();
                a["stages"][0].as_object_mut().unwrap().remove("planets");
                a
            }),
            ("unequal planet spacing".into(), {
                let mut a = example();
                a["stages"][0]["planets"] = json!(7);
                a
            }),
            ("unsupported kind".into(), {
                let mut a = example();
                a["stages"][0]["kind"] = json!("bevel");
                a
            }),
            ("link on first stage".into(), {
                let mut a = example();
                a["stages"][0]["link"] = json!("plain");
                a
            }),
            ("unsupported link".into(), {
                let mut a = example();
                a["stages"][1]["link"] = json!("keyed");
                a
            }),
            ("missing link".into(), {
                let mut a = example();
                a["stages"][1].as_object_mut().unwrap().remove("link");
                a
            }),
            ("negative spacing".into(), {
                let mut a = example();
                a["stages"][1]["spacing"] = json!(-1.);
                a
            }),
            ("empty tooth interval".into(), {
                let mut a = example();
                a["stages"][0]["z_min"] = json!(12.);
                a
            }),
            ("empty input seat".into(), {
                let mut a = example();
                a["stages"][0]["input_start"] = json!(4.);
                a
            }),
            ("empty output seat".into(), {
                let mut a = example();
                a["stages"][0]["output_end"] = json!(6.);
                a
            }),
            ("input seat above tooth interval".into(), {
                let mut a = example();
                a["stages"][0]["input_end"] = json!(12.);
                a
            }),
            ("output seat below tooth interval".into(), {
                let mut a = example();
                a["stages"][0]["output_start"] = json!(-1.);
                a
            }),
            ("reversed planetary seats".into(), {
                let mut a = example();
                a["stages"][0]["input_start"] = json!(6.);
                a["stages"][0]["input_end"] = json!(9.);
                a["stages"][0]["output_start"] = json!(1.);
                a["stages"][0]["output_end"] = json!(4.);
                a
            }),
            ("overlapping coaxial seats".into(), {
                let mut a = example();
                a["stages"][0]["input_end"] = json!(7.);
                a
            }),
            ("colliding parallel shafts".into(), {
                json!({"input_rpm":100.,"bore":120.,"stages":[
                    stage("parallel", json!({"pinion":18,"wheel":54,"module":1.5}))
                ]})
            }),
            ("mismatched centre distance".into(), {
                let mut a = example();
                a["stages"][2]["center_distance_mm"] = json!(55.);
                a
            }),
            ("missing input_rpm".into(), {
                let mut a = example();
                a.as_object_mut().unwrap().remove("input_rpm");
                a
            }),
            ("zero bore".into(), {
                let mut a = example();
                a["bore"] = json!(0.);
                a
            }),
            ("negative bore".into(), {
                let mut a = example();
                a["bore"] = json!(-6.);
                a
            }),
            ("binary64 overflow".into(), {
                let mut a = example();
                a["input_rpm"] = json!("1e400");
                a
            }),
            ("malformed angle".into(), {
                let mut a = example();
                a["stages"][2]["angle"] = json!("ninety");
                a
            }),
        ];
        for (name, a) in cases {
            assert!(plan(&a).is_err(), "accepted malformed data: {name}");
        }
        // The planet-spacing diagnostic names the offending stage fields.
        let mut a = example();
        a["stages"][0]["planets"] = json!(7);
        let error = plan(&a).unwrap_err();
        assert!(error.contains("mixed_train.planet_spacing"), "{error}");
        // A huge spacing makes the composed shaft endpoints indistinguishable
        // in binary64; the collapse is rejected, not silently sampled.
        let mut collapse = example();
        collapse["stages"][3]["spacing"] = json!(1e308);
        let error = plan(&collapse).unwrap_err();
        assert!(error.contains("shafts"), "{error}");
        // A bore radius below binary64 resolution is rejected, not zeroed.
        let mut tiny = example();
        tiny["bore"] = json!("1e-324");
        assert!(plan(&tiny).is_err());
        // A near-miss centre distance within 0.01 mm is accepted.
        let mut tight = example();
        tight["stages"][2]["center_distance_mm"] = json!(54.005);
        assert!(plan(&tight).is_ok());
    }

    /// Overflow is rejected through the real protocol dispatcher too.
    #[test]
    fn mixed_train_dispatcher_overflow_rejected() {
        let mut a = example();
        a["input_rpm"] = json!("1e400");
        let error = crate::protocol::request(&json!({
            "protocol":1,"operation":"mixed_train_plan","parameters":a
        }))
        .unwrap_err();
        assert!(error.contains("binary64"), "{error}");
    }

    /// Exact decimal strings and rational expressions keep full provenance.
    #[test]
    fn mixed_train_exact_sources() {
        let mut a = example();
        a["stages"][0]["sun"] = json!({"expression":["add","12","6"]});
        a["stages"][0]["module"] = json!("2");
        a["input_rpm"] = json!({"expression":["mul","3000","1"]});
        let out = plan(&a).unwrap();
        assert!((out["stage_results"][0]["output_rpm"].as_f64().unwrap() - 900.).abs() < 1e-9);
        assert!((out["signed_ratio"].as_f64().unwrap() + 1000. / 9.).abs() < 1e-12);
    }

    /// The operation is registered in the shared protocol and capabilities.
    #[test]
    fn mixed_train_protocol_dispatch() {
        let out = crate::protocol::request(&json!({
            "protocol":1,"operation":"mixed_train_plan","parameters":example()
        }))
        .unwrap();
        assert_eq!(out["stage_results"].as_array().unwrap().len(), 4);
        assert_eq!(out["shafts"].as_array().unwrap().len(), 5);
        let caps = crate::protocol::request(&json!({
            "protocol":1,"operation":"capabilities","parameters":{}
        }))
        .unwrap();
        assert!(
            caps["operations"]
                .as_array()
                .unwrap()
                .iter()
                .any(|op| op == "mixed_train_plan")
        );
    }
}
