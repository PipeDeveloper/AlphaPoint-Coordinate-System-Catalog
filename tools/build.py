"""Construye los índices de distribución y contrasta cada WKT con el registro fijado."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import zipfile

import pyproj
from pyproj import CRS, database, datadir
from pyproj.crs import CoordinateOperation

ROOT = Path(__file__).resolve().parents[1]
REPO = "PipeDeveloper/AlphaPoint-Coordinate-System-Catalog"
SOURCE_COMMIT = "1df2be61c0e4732aa1326126113776b291ae7657"
DATASET = "v13.102"
SOURCE_DATE = "2026-08-27"
INPUT_CRS = "EPSG:4326"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def json_bytes(obj):
    return (json.dumps(obj, ensure_ascii=False, indent=2, allow_nan=False) + "\n").encode()


def descriptor(url, path, data):
    return {"url": url, "path": path, "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}


def zip_members(path, members):
    # STORE permite copiar el WKT en bloques, incluso en un ESP32 sin descompresor.
    with zipfile.ZipFile(path, "w") as archive:
        for name, content in sorted(members.items()):
            info = zipfile.ZipInfo(name, (1980, 1, 1, 0, 0, 0))
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            archive.writestr(info, content, compress_type=zipfile.ZIP_STORED)


def epsg_id(item):
    return f"{item['authority']}:{item['code']}"


def operation_record(code):
    op = CoordinateOperation.from_epsg(code)
    data = op.to_json_dict()
    area = op.area_of_use
    return {
        "id": f"EPSG:{code}", "name": op.name, "source_crs": epsg_id(data["source_crs"]["id"]),
        "target_crs": epsg_id(data["target_crs"]["id"]), "method": op.method_name,
        "accuracy_m": None if op.accuracy < 0 else op.accuracy,
        "area": area.name, "bbox_wsen": list(area.bounds),
        "grids": [{"name": g.short_name, "url": g.url or None, "included": False} for g in op.grids],
        "registry_url": f"https://www.opengis.net/def/coordinateOperation/EPSG/0/{code}",
    }


def system_record(code, raw, members):
    crs = CRS.from_epsg(code)
    auth = crs.to_authority()
    require(crs.is_projected and auth == ("EPSG", str(code)), f"CRS inválido: {code}")
    wkt = (crs.to_wkt("WKT2_2019", pretty=True) + "\n").encode()
    parsed = CRS.from_wkt(wkt.decode())
    require(wkt.startswith(b"PROJCRS[") and parsed.equals(crs) and parsed.to_authority() == auth,
            f"WKT incoherente: {code}")
    path = f"definitions/EPSG/{code}.prj"
    members[path] = wkt
    zone = crs.utm_zone
    return {
        "id": f"EPSG:{code}", "authority": "EPSG", "code": str(code), "name": crs.name,
        "base_crs": ":".join(crs.geodetic_crs.to_authority()),
        "utm_zone": int(zone[:-1]) if zone else None, "hemisphere": zone[-1] if zone else None,
        "area": crs.area_of_use.name, "bbox_wsen": list(crs.area_of_use.bounds),
        "deprecated": crs.is_deprecated, "source": "epsg", "source_version": DATASET,
        "registry_url": f"https://www.opengis.net/def/crs/EPSG/0/{code}",
        "prj": descriptor(f"{raw}/{path}", path, wkt),
    }


def operation_profile(base, operations):
    candidates = []
    for op in operations:
        pair = op["source_crs"], op["target_crs"]
        if pair in ((INPUT_CRS, base), (base, INPUT_CRS)):
            candidates.append({"id": op["id"], "direction": "forward" if pair[0] == INPUT_CRS else "inverse"})
    return {
        "base_crs": base, "datum_operation_required": base != INPUT_CRS,
        "grid_requirement": "none" if base == INPUT_CRS else "depends_on_operation",
        "reviewed_candidates": candidates,
    }


def build(out, version, countries):
    require(re.fullmatch(r"(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)", version), "Versión inválida")
    tag = f"v{version}"
    releases = f"https://github.com/{REPO}/releases/download/{tag}"
    raw = f"https://raw.githubusercontent.com/{REPO}/{tag}"
    header = {"schema_version": 1, "catalog_version": version}
    out.mkdir(parents=True, exist_ok=True)

    def asset(name, data):
        (out / name).write_bytes(data)
        return descriptor(f"{releases}/{name}", name, data)

    notice = (ROOT / "NOTICE.txt").read_bytes()
    source = {
        "authority": "EPSG", "dataset": "EPSG Geodetic Parameter Dataset", "owner": "IOGP",
        "version": DATASET, "date": SOURCE_DATE, "terms_url": "https://epsg.org/terms-of-use.html",
        "upstream": f"https://github.com/OSGeo/PROJ/tree/{SOURCE_COMMIT}/data/sql",
        "database_release": "PROJ 9.9.0", "exporter": f"pyproj {pyproj.__version__} / PROJ {pyproj.proj_version_str}",
    }
    world = {"NOTICE.txt": notice}
    manifest = {**header, "release_tag": tag, "format": "WKT2:2019", "checksum": "sha256",
                "sources": {"epsg": source}, "countries": []}
    seen = set()
    for country in sorted(countries, key=lambda item: item["iso2"]):
        iso = country["iso2"]
        require(re.fullmatch("[A-Z]{2}", iso) and iso not in seen, f"País duplicado o inválido: {iso}")
        seen.add(iso)
        codes = country["codes"]
        require(codes and len(codes) == len(set(codes)), f"Lista de códigos inválida: {iso}")
        members = {"NOTICE.txt": notice}
        systems = [system_record(code, raw, members) for code in sorted(codes)]
        operations = [operation_record(code) for code in country["operations"]]
        bases = sorted({item["base_crs"] for item in systems})
        ops_name = f"operations-{iso}.json"
        ops_index = {**header, "country": iso, "reference_input_crs": INPUT_CRS, "source": source,
                     "profiles": [operation_profile(base, operations) for base in bases], "operations": operations}
        members[ops_name] = json_bytes(ops_index)
        ops_file = asset(ops_name, members[ops_name])
        index_name = f"{iso}.json"
        index = {**header, "country": iso, "name": country["name"], "sources": {"epsg": source},
                 "operations": ops_file, "systems": systems}
        members[index_name] = json_bytes(index)
        index_file = asset(index_name, members[index_name])
        package_name = f"{iso}.zip"
        package = out / package_name
        zip_members(package, members)
        manifest["countries"].append(
            {"iso2": iso, "name": country["name"], "coverage": country["coverage"], "system_count": len(systems),
             "index": index_file, "package": descriptor(f"{releases}/{package_name}", package_name, package.read_bytes())})
        for path, data in members.items():
            require(path not in world or world[path] == data, f"Colisión entre países: {path}")
            world[path] = data
    require(seen, "Se requiere al menos un país")
    for path, data in world.items():
        if path.startswith("definitions/"):
            target = out / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
    zip_members(out / "world.zip", world)
    manifest["world"] = descriptor(f"{releases}/world.zip", "world.zip", (out / "world.zip").read_bytes())
    (out / "catalogo.json").write_bytes(json_bytes(manifest))
    (out / "NOTICE.txt").write_bytes(notice)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "dist")
    parser.add_argument("--source-db", type=Path, default=ROOT / ".build/proj")
    parser.add_argument("--sync", action="store_true", help="Actualizar las definiciones e índice versionados")
    args = parser.parse_args()
    require((args.source_db / "proj.db").is_file(), "Reconstruya la base con tools/prepare-source.sh")
    datadir.set_data_dir(str(args.source_db.resolve()))
    require(database.get_database_metadata("EPSG.VERSION") == DATASET and
            database.get_database_metadata("EPSG.DATE") == SOURCE_DATE, "Versión EPSG distinta de la fijada")
    require(pyproj.__version__ == "3.8.0" and pyproj.proj_version_str == "9.8.1", "Exportador distinto del fijado")
    build(args.output, (ROOT / "VERSION").read_text().strip(),
          json.loads((ROOT / "sources/countries.json").read_text()))
    if args.sync:
        shutil.copyfile(args.output / "catalogo.json", ROOT / "catalogo.json")
        shutil.copytree(args.output / "definitions", ROOT / "definitions", dirs_exist_ok=True)
    print(f"Catálogo generado en {args.output}")


if __name__ == "__main__":
    main()
