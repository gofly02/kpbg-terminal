"""Build the KPBG windowless MSFS boarding bridge as a standalone SimObject.
Run after terminal.py, passing the airport's kpbg_steel_jetway source directory.
Dimensions and mechanical travel are ASSUMED. Local +X is heading minus 90 degrees.
"""
from pathlib import Path
import json
import sys
from collections import defaultdict
from math import cos, sin, tau

import numpy as np
from PIL import Image

root = Path(sys.argv[1])
out = root / 'model'
out.mkdir(parents=True, exist_ok=True)
(root/'texture').mkdir(exist_ok=True)
texture = root / 'texture' / 'kpbg_bridge.png'
atlas = Path(__file__).parent / 'out/gltf/textures/kpbg_walls_albedo.png'
Image.open(atlas).crop((3072, 1024, 4096, 2048)).save(texture)
texture.with_suffix('.png.xml').write_text(
    '<BitmapConfiguration><BitmapSlot>MTL_BITMAP_DECAL0</BitmapSlot></BitmapConfiguration>')
cfg = root / 'sim.cfg'
cfg.write_text("""[Version]
Major=1
Minor=0

[fltsim.0]
title=KPBG_Steel_Jetway
model=
texture=

[General]
category=StaticObject
DistanceToNotAnimate=2000

[Surface]
IgnoreObjectsCollision=1
""")
(out / 'model.cfg').write_text('[models]\nnormal=KPBG_Steel.xml\n')

materials = []
for name, color, metal in [('Ribbed', (1,1,1), .46), ('Trim', (.63,.65,.63), .35),
                           ('Steel', (.12,.135,.15), .6), ('Rubber', (.019,.022,.024), 0),
                           ('Safety', (.98,.49,.028), .1)]:
    pbr = dict(baseColorFactor=[*color,1], metallicFactor=metal, roughnessFactor=.48)
    if name == 'Ribbed':
        pbr['baseColorTexture'] = dict(index=0)
    materials.append(dict(name=name, pbrMetallicRoughness=pbr))


def build(lod):
    nodes, meshes, views, attrs = [], [], [], []
    data = bytearray()
    groups = defaultdict(lambda: defaultdict(list))

    def node(name, parent=None, x=0, y=0, z=0):
        i = len(nodes)
        nodes.append(dict(name=name, translation=[x,y,z]))
        if parent is not None:
            nodes[parent].setdefault('children', []).append(i)
        return i

    def box(n, m, x, y, z, a, b, c):
        pts = np.array([[x+i*a/2, y+j*b/2, z+k*c/2]
                        for i in (-1,1) for j in (-1,1) for k in (-1,1)])
        for face in [(0,2,6,4),(5,7,3,1),(1,3,2,0),(4,6,7,5),(0,4,5,1),(3,7,6,2)]:
            groups[n][m].append(pts[list(face)])

    def drum(n, m, x, y, z, r, height, axle=False):
        count = (32,16,8)[lod]
        for j in range(count):
            def pt(k, h, radius=r):
                a = tau*k/count
                u,v = radius*cos(a),radius*sin(a)
                return (x+u,y+v,z+h) if axle else (x+u,y+h,z-v)
            h = height/2
            groups[n][m].append([pt(j,-h),pt(j+1,-h),pt(j+1,h),pt(j,h)])
            for sign in (-1,1):
                groups[n][m].append([pt(j,sign*h),pt(j+sign,sign*h),pt(0,sign*h,0)])

    base = node('Foundation')
    drum(base,2,0,2.29,0,.38,4.78)
    drum(base,0,0,6.05,0,1.98,2.90)
    for y in (4.62,7.48):
        drum(base,1,0,y,0,2.035,.14)
    turn = node('Pivot',base,y=4.88)
    tilt = node('Elevation',turn)
    # Four nesting shells, each moving section keeps over 0.6 m overlap at full travel.
    beam = tilt
    for k in range(4):
        if k:
            beam = node('Slide'+str(k),beam,x=2.45)
        width = 2.34+.12*k
        height = 2.50+.10*k
        box(beam,0,4.55,1.1,0,9.1,height,width)
        if lod < 2:
            for sign in (-1,1):
                box(beam,1,4.55,1.1+sign*height/2,0,9.12,.095,width+.065)
            box(beam,1,9.02,1.1,0,.14,height+.12,width+.10)
            if not lod:
                for i in range(1,10):
                    box(beam,1,i,1.13+height/2,0,.045,.065,width)
    tip = node('HeadCentre',beam,x=9.1)
    cab = node('Cab',tip)
    drum(cab,0,0,1.15,0,1.67,2.82)
    for y in (-.24,2.55):
        drum(cab,1,0,y,0,1.72,.12)
    box(cab,1,0,1.12,-1.94,2.52,2.62,1.82)
    # ASSUMED A320 crown profile. Keep the IK target at the sill. The upper
    # lip reaches farther than the lower bumper as the fuselage curves away.
    profile = [(-.09,3.55),(.55,3.58),(1.1,3.76),(1.55,4.05),
               (1.88,4.39),(2.08,4.73),(2.19,4.67),(2.44,3.04)]
    def strip(y, depth):
        return np.array([[x,y,z] for x in (-1.26,1.26) for z in (-depth,-2.82)])
    rings = [strip(*pair) for pair in profile]
    for bottom, top in zip(rings,rings[1:]):
        for a,b in [(0,2),(2,3),(3,1),(1,0)]:
            groups[cab][3].append([bottom[a],top[a],top[b],bottom[b]])
    groups[cab][3].extend([rings[0][[0,2,3,1]],rings[-1][[0,1,3,2]]])
    if lod == 0:
        for i in range(5):
            for (y,d),(yy,dd) in zip(profile,profile[1:]):
                def pleat(h, reach):
                    z = -2.85 - (reach-2.90)*(i+1)/5
                    return np.array([[x,h,t] for x in (-1.30,1.30) for t in (z-.026,z+.026)])
                bottom,top = pleat(y,d),pleat(yy,dd)
                for a,b in [(0,2),(2,3),(3,1),(1,0)]:
                    groups[cab][3].append([bottom[a],top[a],top[b],bottom[b]])
    box(cab,2,0,-.06,-3.2,2.53,.13,.64)
    if lod < 2:
        for side in (-1,1):
            box(cab,4,side*1.16,.04,-3.51,.12,.22,.04)
    node('DoorContact',cab,z=-3.52)
    carrier = node('Lift',beam,x=6.86)
    box(carrier,2,0,-.54,0,1.45,.41,3.04)
    for z in (-1.10,1.10):
        drum(carrier,1,0,-1.6,z,.20,2.10)
    jack = node('Hydraulics',carrier,y=-4.35)
    box(jack,2,0,.20,0,.66,.37,3.10)
    for z in (-1.1,1.1):
        drum(jack,2,0,1.19,z,.14,2.36)
        for offset in (-.2,.2):
            drum(jack,3,0,0,z+offset,.53,.33,True)
        drum(jack,1,0,0,z,.257,.79,True)
    node('Ground',jack,y=-.53)

    def accessor(values, kind, indices=False):
        arr = np.array(values,dtype='<u2' if indices else '<f4')
        while len(data)%4:
            data.append(0)
        views.append(dict(buffer=0,byteOffset=len(data),byteLength=arr.nbytes,
                          target=34963 if indices else 34962))
        data.extend(arr.tobytes())
        attrs.append(dict(bufferView=len(views)-1,componentType=5123 if indices else 5126,
                          count=len(arr),type=kind,min=arr.min(axis=0).reshape(-1).tolist(),
                          max=arr.max(axis=0).reshape(-1).tolist()))
        return len(attrs)-1

    total = 0
    for n, by_material in groups.items():
        prims = []
        for m, faces in by_material.items():
            pos, norm, uv, ix = [], [], [], []
            for face in faces:
                f = np.array(face)
                normal = np.cross(f[1]-f[0],f[2]-f[0])
                normal /= np.linalg.norm(normal)
                for k in range(2,len(f)):
                    ix.extend([len(pos),len(pos)+k-1,len(pos)+k])
                pos.extend(f)
                norm.extend([normal]*len(f))
                axis = np.argmax(abs(normal))
                uv.extend([(v[2 if axis == 0 else 0]/4.5, (.5-v[2 if axis == 1 else 1]/2.82)) for v in f])
            total += len(ix)//3
            prims.append(dict(material=m,indices=accessor(ix,'SCALAR',True),attributes=dict(
                POSITION=accessor(pos,'VEC3'), NORMAL=accessor(norm,'VEC3'), TEXCOORD_0=accessor(uv,'VEC2'))))
        nodes[n]['mesh'] = len(meshes)
        meshes.append(dict(name=nodes[n]['name'],primitives=prims))
    stem = 'Steel_LOD0'+str(lod)
    model = dict(asset=dict(version='2.0'),scene=0,scenes=[dict(nodes=[0])],nodes=nodes,
                 meshes=meshes,materials=materials,images=[dict(uri=texture.name)],textures=[dict(source=0)],
                 buffers=[dict(uri=stem+'.bin',byteLength=len(data))],bufferViews=views,accessors=attrs)
    (out/(stem+'.gltf')).write_text(json.dumps(model))
    (out/(stem+'.bin')).write_bytes(data)
    print(stem,total,'triangles')


for level in range(3):
    build(level)

xml = ['<ModelInfo version="1.1" guid="{45EDE158-34FC-40E0-88E7-671CDD66B914}">','<LODS>']
for i,size in enumerate((25,8,0)):
    xml.append(f'<LOD minSize="{size}" ModelFile="Steel_LOD0{i}.gltf"/>')
xml.append('</LODS>')
for name,start,end,speed in [('MainHandle','Pivot','HeadCentre',.48),
                             ('SecondaryHandle','Cab','DoorContact',.4),
                             ('WheelsGroundLock','Lift','Ground',10)]:
    xml.append(f'<IKChain Name="IK_{name}"><Start>{start}</Start><End>{end}</End>'
               f'<TranslationSpeed>{speed}</TranslationSpeed><RotationSpeed>25</RotationSpeed></IKChain>')
for name, limits in [('Pivot','<Heading/>'),('Elevation','<Bank min="-13" max="8"/>'),
                     *[('Slide'+str(i),'<X min="1.4" max="8.42"/>') for i in range(1,4)],
                     ('HeadCentre',''),('Cab','<Heading/><Bank/><Pitch/>'),('DoorContact',''),
                     ('Lift','<Bank/>'),('Hydraulics','<Y min="-6.5" max="-1.7"/>'),('Ground','')]:
    xml.append(f'<IKConstraint><Node>{name}</Node>{limits}</IKConstraint>')
xml.append('</ModelInfo>')
(out/'KPBG_Steel.xml').write_text('\n'.join(xml))
