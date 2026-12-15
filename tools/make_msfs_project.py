"""Turn the exported terminal glTF into a Microsoft Flight Simulator 2024 scenery project.

  python tools/make_msfs_project.py

Reads terminal/out/gltf/ (three LODs and their textures) and writes msfs/, a project that the simulator's
Project Editor (DevMode > File > Open project > msfs/reproscenes-pbg-terminal.xml > Build All) or
fspackagetool.exe can build:

  msfs/reproscenes-pbg-terminal.xml                      project
  msfs/PackageDefinitions/reproscenes-pbg-terminal.xml   package definition
  msfs/PackageSources/ModelLib/pbg-terminal/             model XML (GUID, LOD switch sizes) and LOD glTF files
  msfs/PackageSources/ModelLib/texture/                  textures, each with its material slot file
  msfs/PackageSources/Scenery/pbg-terminal/scenery/      placement of the model and exclusion of the stock
                                                         buildings on the same ground

The glTF files are copied with only their file references changed. Everything is regenerated on each run.
"""
import json
import shutil
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "terminal" / "out" / "gltf"
OUT = ROOT / "msfs"
PACKAGE, NAME, MODEL = "reproscenes-pbg-terminal", "pbg-terminal", "pbg-terminal"
VERSION = (ROOT / "VERSION").read_text(encoding="utf-8").strip()   # single source of the package version
NS = uuid.UUID("3c0e3f52-6d0a-5a57-9d9e-7b1f4f0a2c11")
# Model origin and heading, from terminal/GATES.md: the origin is the ground point under the middle of the
# building; the model's -Z axis (landside) points 337.472 degrees true, which is a placement heading of
# 157.472 for a model whose +X is east and -Z is north at heading 180.
LAT, LON, HEADING = 44.6690124, -73.4720557, 157.472
# Percent of screen height above which each LOD but the last is used.
MIN_SIZE = (22, 5)
SLOTS = (("_albedo", "MTL_BITMAP_DECAL0"), ("_normal", "MTL_BITMAP_NORMAL"), ("_orm", "MTL_BITMAP_METAL_ROUGH_AO"),
         ("_emissive", "MTL_BITMAP_EMISSIVE"), ("_detail_mottle", "MTL_BITMAP_ADD_DECAL0"))


def guid(text):
    return "{" + str(uuid.uuid5(NS, text)).upper() + "}"


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")


for stale in (OUT / 'PackageSources', OUT / 'PackageDefinitions'):   # build output folders are kept
    if stale.exists():
        shutil.rmtree(stale)
model_dir = OUT / "PackageSources" / "ModelLib" / MODEL
texture_dir = OUT / "PackageSources" / "ModelLib" / "texture"
model_dir.mkdir(parents=True)
texture_dir.mkdir(parents=True, exist_ok=True)

lods = sorted(SRC.glob("*_LOD?.gltf"))
used, report = set(), []
for index, source in enumerate(lods):
    data = json.loads(source.read_text(encoding="utf-8"))
    stem = f"{MODEL}_LOD{index:02d}"
    for buffer in data["buffers"]:
        shutil.copyfile(source.parent / buffer["uri"], model_dir / f"{stem}.bin")
        buffer["uri"] = f"{stem}.bin"
    for image in data.get("images", []):
        image["uri"] = Path(image["uri"]).name          # textures live in the shared ModelLib/texture folder
        image.pop("name", None)
        used.add(image["uri"])
    triangles = sum(data["accessors"][p["indices"]]["count"] // 3 for m in data["meshes"] for p in m["primitives"])
    report.append(f"LOD{index}: {triangles} triangles")
    write(model_dir / f"{stem}.gltf", json.dumps(data, indent=1) + "\n")

for name in sorted(used):
    source = SRC / "textures" / name
    shutil.copyfile(source, texture_dir / name)
    slot = next((s for key, s in SLOTS if key in Path(name).stem), None)   # "_1k" copies carry the same slot
    if slot is None:
        raise SystemExit(f"no material slot known for texture {name}")
    write(texture_dir / f"{name}.xml", f"<BitmapConfiguration><BitmapSlot>{slot}</BitmapSlot></BitmapConfiguration>\n")

rows = [f'    <LOD ModelFile="{MODEL}_LOD{i:02d}.gltf"' + (f' minSize="{MIN_SIZE[i]}"' if i < len(lods) - 1 else "") + " />" for i in range(len(lods))]
write(model_dir / f"{MODEL}.xml", "<?xml version='1.0' encoding='utf-8'?>\n" + f'<ModelInfo version="1.1" guid="{guid(MODEL)}">\n  <LODS>\n' + "\n".join(rows) + "\n  </LODS>\n</ModelInfo>\n")

# The switchable light fixtures are a companion scenery SimObject at the same origin and heading: behaviour
# code (rules by time of day, clock and precipitation) runs on SimObjects and not on ModelLib models.
LIGHTS = "kpbg_terminal_lights"
lights_src = ROOT / "terminal" / "out" / "simobject" / LIGHTS
LIGHTS_PLACEMENT, LIGHTS_GROUP = "", ""
if lights_src.is_dir():
    shutil.copytree(lights_src, OUT / "PackageSources" / "SimObjects" / "Landmarks" / LIGHTS)
    LIGHTS_PLACEMENT = (f'  <SceneryObject displayName="KPBG terminal switchable lights" instanceId="{guid(LIGHTS + "/placed")}" lat="{LAT:.7f}" lon="{LON:.7f}" alt="0" '
                        f'altitudeIsAgl="TRUE" snapToGround="TRUE" snapToNormal="FALSE" pitch="0" bank="0" heading="{HEADING:.3f}" imageComplexity="VERY_SPARSE">\n'
                        f'    <SimObject containerTitle="{LIGHTS}" />\n  </SceneryObject>\n')
    LIGHTS_GROUP = (f'    <AssetGroup Name="{LIGHTS}">\n      <Type Version="1">SimObject</Type>\n      <Flags>\n        <FSXCompatibility>false</FSXCompatibility>\n'
                    f'      </Flags>\n      <AssetDir>PackageSources\\SimObjects\\Landmarks\\{LIGHTS}\\</AssetDir>\n'
                    f'      <OutputDir>SimObjects\\Landmarks\\{LIGHTS}\\</OutputDir>\n    </AssetGroup>\n')

# Stock buildings on the terminal's ground are excluded so that the model does not stand inside them: library
# and generic objects by a rectangle, buildings generated from the aerial image by a polygon.
dlat, dlon = 0.00075, 0.00115                           # about 83 m north-south and 91 m east-west of the origin
s, n, w, e = LAT - dlat, LAT + dlat, LON - dlon, LON + dlon
scenery = f"""<?xml version="1.0" encoding="utf-8"?>
<FSData version="9.0">
  <SceneryObject displayName="KPBG passenger terminal" instanceId="{guid(MODEL + '/placed')}" lat="{LAT:.7f}" lon="{LON:.7f}" alt="0" altitudeIsAgl="TRUE" snapToGround="TRUE" snapToNormal="FALSE" pitch="0" bank="0" heading="{HEADING:.3f}" imageComplexity="VERY_SPARSE">
    <LibraryObject name="{guid(MODEL)}" scale="1" />
  </SceneryObject>
{LIGHTS_PLACEMENT}  <ExclusionRectangle displayName="KPBG stock terminal objects" latitudeMinimum="{s:.7f}" latitudeMaximum="{n:.7f}" longitudeMinimum="{w:.7f}" longitudeMaximum="{e:.7f}" excludeGenericBuildingObjects="TRUE" excludeLibraryObjects="TRUE" />
  <Polygon displayName="KPBG stock terminal generated buildings" altitude="0">
    <Attribute name="UniqueGUID" guid="{{359C73E8-06BE-4FB2-ABCB-EC942F7761D0}}" type="GUID" value="{guid(MODEL + '/exclusion')}"/>
    <Attribute name="ExcludeDetectedBuildings" guid="{{5C1A2387-1F07-47DF-A569-962CF6258E55}}" type="UINT8" value="1"/>
    <Attribute name="ExcludeMSBuildings" guid="{{F78A3074-8AD5-4B8B-92C4-C1C948BB7AA5}}" type="UINT8" value="1"/>
    <Attribute name="ExcludeOSMBuildings" guid="{{F3C2635D-9F2F-458F-8663-90B3837BED09}}" type="UINT8" value="1"/>
    <Vertex lat="{n:.7f}" lon="{w:.7f}"/>
    <Vertex lat="{n:.7f}" lon="{e:.7f}"/>
    <Vertex lat="{s:.7f}" lon="{e:.7f}"/>
    <Vertex lat="{s:.7f}" lon="{w:.7f}"/>
  </Polygon>
</FSData>
"""
rel = f"Scenery\\{NAME}\\scenery\\"
write(OUT / "PackageSources" / "Scenery" / NAME / "scenery" / "objects.xml", scenery)
write(OUT / f"{PACKAGE}.xml", f"""<?xml version="1.0" encoding="utf-8"?>
<Project Version="2" Name="{PACKAGE}" FolderName="Packages" MetadataFolderName="PackagesMetadata">
\t<OutputDirectory>.</OutputDirectory>
\t<TemporaryOutputDirectory>_PackageInt</TemporaryOutputDirectory>
\t<Packages>
\t\t<Package>PackageDefinitions\\{PACKAGE}.xml</Package>
\t</Packages>
\t<PublishingGroups/>
</Project>
""")
write(OUT / "PackageDefinitions" / f"{PACKAGE}.xml", f"""<?xml version="1.0" encoding="utf-8"?>
<AssetPackage Version="{VERSION}">
  <ItemSettings>
    <ContentType>SCENERY</ContentType>
    <Title>KPBG passenger terminal</Title>
    <Manufacturer>reproscenes</Manufacturer>
    <Creator>Repro</Creator>
  </ItemSettings>
  <Flags>
    <VisibleInStore>false</VisibleInStore>
    <CanBeReferenced>false</CanBeReferenced>
  </Flags>
  <PackageOrderHint>CUSTOM_LOCAL_SCENERY</PackageOrderHint>
  <AssetGroups>
    <AssetGroup Name="{PACKAGE}-modellib">
      <Type Version="1">ModelLib</Type>
      <Flags>
        <FSXCompatibility>false</FSXCompatibility>
      </Flags>
      <AssetDir>PackageSources\\ModelLib\\</AssetDir>
      <OutputDir>{rel}</OutputDir>
    </AssetGroup>
    <AssetGroup Name="{PACKAGE}-scene">
      <Type Version="0">BGL</Type>
      <Flags>
        <FSXCompatibility>false</FSXCompatibility>
      </Flags>
      <AssetDir>PackageSources\\{rel}</AssetDir>
      <OutputDir>{rel}</OutputDir>
    </AssetGroup>
{LIGHTS_GROUP}  </AssetGroups>
</AssetPackage>
""")
print("; ".join(report), f"; {len(used)} textures; project {OUT / (PACKAGE + '.xml')}")
