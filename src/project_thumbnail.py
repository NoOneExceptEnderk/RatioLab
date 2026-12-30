# SPDX-FileCopyrightText: 2026 NoOneExceptEnderk
# SPDX-License-Identifier: GPL-3.0-only
"""Small orthographic preview of the saved design, independent of the live GL area."""
from io import BytesIO
from itertools import product
from math import sqrt

import cairo

from preview3d import build_scene


def _project(x, y, z):
    return (2*x+y)/sqrt(5), (2*x-4*y-5*z)/sqrt(45), (-x+2*y-2*z)/3


def render_preview(design):
    scene = build_scene(design, layout_explosion=False)
    surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, 960, 640)
    cr = cairo.Context(surface)
    cr.scale(2, 2)
    cr.set_source_rgb(.098, .137, .18)
    cr.paint()
    xs, ys, _ = zip(*(_project(*p) for p in product(*zip(*scene.bounds))))
    scale = min(448/(max(xs)-min(xs)), 292/(max(ys)-min(ys)))
    cr.translate(240, 160)
    cr.scale(scale, scale)
    cr.translate(-(min(xs)+max(xs))/2, -(min(ys)+max(ys))/2)
    cr.set_fill_rule(cairo.FILL_RULE_EVEN_ODD)
    cr.set_antialias(cairo.ANTIALIAS_NONE)
    vertices = scene.vertices

    def point(index):
        i = 6*index
        return _project(vertices[i], vertices[i+1], vertices[i+2])

    # Paint the camera-facing triangles back to front. Keep each cap's
    # triangle fan together: parity removes holes just as in the GL preview.
    faces = []
    for part in scene.parts:
        start, count = part.side
        for i in range(start, start+count, 3):
            nx, ny, nz = vertices[6*i+3:6*i+6]
            if -nx+2*ny-2*nz >= 0:
                continue
            light = .55 + .45*max(0, (-nx-ny+2*nz)/sqrt(6))
            depth = sum(point(j)[2] for j in (i, i+1, i+2))/3
            faces.append((depth, i, 3, part.color, light))
        for cap in part.caps:
            i, count = cap.fan
            if count:
                depth = sum(point(j)[2] for j in range(i, i+count))/count
                faces.append((depth, i, count, part.color, 1.))
    for _, start, count, color, light in sorted(faces, reverse=True):
        cr.set_source_rgb(*(v*light for v in color))
        for i in range(start, start+count, 3):
            cr.move_to(*point(i)[:2])
            cr.line_to(*point(i+1)[:2])
            cr.line_to(*point(i+2)[:2])
            cr.close_path()
        cr.fill()
    thumbnail = cairo.ImageSurface(cairo.FORMAT_RGB24, 480, 320)
    cr = cairo.Context(thumbnail)
    cr.scale(.5, .5)
    cr.set_source_surface(surface)
    cr.paint()
    out = BytesIO()
    thumbnail.write_to_png(out)
    return out.getvalue()
