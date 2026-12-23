"""Render an original 3D fixture with a displaced boss for visual comparison."""
from pathlib import Path

import numpy as np
from PIL import Image

OUT = Path(__file__).parent / "generated"
SIZE = (720, 480)
SCALE = 118
VIEW = np.array([4.5, -6.5, 5.2])
VIEW /= np.linalg.norm(VIEW)
RIGHT = np.cross([0, 0, 1], VIEW)
RIGHT /= np.linalg.norm(RIGHT)
UP = np.cross(VIEW, RIGHT)
LIGHT = np.array([-0.5, -0.8, 1.0])
LIGHT /= np.linalg.norm(LIGHT)
CENTER = np.array([0, 0, 0.5])


def box(center, size, color):
    x, y, z = np.asarray(size) / 2
    points = np.array([[-x,-y,-z], [x,-y,-z], [x,y,-z], [-x,y,-z],
                       [-x,-y,z], [x,-y,z], [x,y,z], [-x,y,z]]) + center
    indices = ([0,3,2,1], [4,5,6,7], [0,1,5,4], [1,2,6,5],
               [2,3,7,6], [3,0,4,7])
    return [(points[list(face)], color) for face in indices]


def cylinder(center, radius, height, color, sides=32):
    angle = np.arange(sides) * (2 * np.pi / sides)
    ring = np.column_stack((radius*np.cos(angle), radius*np.sin(angle), np.zeros(sides)))
    lower = ring + center
    upper = lower + np.array([0, 0, height])
    faces = [(upper, color), (lower[::-1], color)]
    for i in range(sides):
        j = (i + 1) % sides
        faces.append((np.array([lower[i], lower[j], upper[j], upper[i]]), color))
    return faces


def mesh(offset):
    steel = (126, 145, 161)
    dark = (81, 101, 117)
    gold = (181, 149, 98)
    faces = box([0,0,.12],[3.6,2.4,.24],steel)
    faces += box([-.40,.23,.49],[1.80,1.30,.50],steel)
    faces += box([-.60,.23,.83],[1.0,.95,.18],dark)
    faces += cylinder([-.60,.23,.91],.32,.42,steel)
    faces += cylinder([.98+offset,-.13,.24],.40,.64,steel)
    faces += cylinder([.98+offset,-.13,.88],.25,.13,gold)
    for x in (-1.52,1.52):
        for y in (-.94,.94):
            faces += cylinder([x,y,.24],.11,.12,dark,12)
    return faces


def render(offset):
    width, height = SIZE
    background = np.array([28, 37, 46], dtype=np.float64)
    image = np.broadcast_to(background, (height, width, 3)).copy()
    depth = np.full((height, width), -np.inf)
    for face, color in mesh(offset):
        normal = np.cross(face[1]-face[0], face[2]-face[0])
        normal /= np.linalg.norm(normal)
        if normal @ VIEW <= 0:
            continue
        tint = np.asarray(color) * (.44 + .56 * max(0, normal @ LIGHT))
        projected = (face-CENTER) @ np.column_stack((RIGHT,-UP))
        projected = projected*SCALE + np.array([width/2,height/2])
        screen_z = face @ VIEW
        for index in range(1,len(face)-1):
            ids = [0,index,index+1]
            triangle = projected[ids]
            a,b,c = triangle
            left,top = np.maximum(np.floor(triangle.min(axis=0)).astype(int),0)
            right,bottom = np.minimum(np.ceil(triangle.max(axis=0)).astype(int),[width-1,height-1])
            if right<left or bottom<top:
                continue
            xx, yy = np.meshgrid(np.arange(left,right+1)+.5,np.arange(top,bottom+1)+.5)
            den = (b[1]-c[1])*(a[0]-c[0])+(c[0]-b[0])*(a[1]-c[1])
            if abs(den)<1e-8:
                continue
            u = ((b[1]-c[1])*(xx-c[0])+(c[0]-b[0])*(yy-c[1]))/den
            v = ((c[1]-a[1])*(xx-c[0])+(a[0]-c[0])*(yy-c[1]))/den
            w = 1-u-v
            z = u*screen_z[ids[0]] + v*screen_z[ids[1]] + w*screen_z[ids[2]]
            depth_crop = depth[top:bottom+1,left:right+1]
            visible = (u>=0)&(v>=0)&(w>=0)&(z>depth_crop)
            depth_crop[visible] = z[visible]
            image[top:bottom+1,left:right+1][visible] = tint
    return Image.fromarray(np.round(image).clip(0,255).astype(np.uint8))


def main():
    OUT.mkdir(exist_ok=True)
    render(0).save(OUT / "geometry-target.png")
    render(.31).save(OUT / "geometry-candidate.png")


if __name__ == "__main__":
    main()
