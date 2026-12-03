"""Verificación independiente de manifiestos, distribución, búsquedas y descargas públicas."""
import argparse
import io
import json
from pathlib import Path
import zipfile

from client import STABLE, checked, index_header, online, search

ROOT = Path(__file__).resolve().parents[1]


def require(value, message):
    if not value:
        raise ValueError(message)


def archive_files(blob):
    with zipfile.ZipFile(io.BytesIO(blob)) as archive:
        names = archive.namelist()
        require(len(names) == len(set(names)) and archive.testzip() is None, "ZIP dañado o con rutas duplicadas")
        return {name: archive.read(name) for name in names}


def validate(dist, public):
    local = lambda url, path: (dist / path).read_bytes()
    read = online if public else local
    root_bytes = read(STABLE, "catalogo.json")
    require(root_bytes == (ROOT / "catalogo.json").read_bytes(), "El índice difiere de la versión preparada")
    root = index_header(root_bytes)
    version = (ROOT / "VERSION").read_text().strip()
    require(root["catalog_version"] == version and root["release_tag"] == "v" + version, "Versión incoherente")
    prefix = STABLE.split("/latest/")[0] + "/download/" + root["release_tag"] + "/"
    raw = "https://raw.githubusercontent.com/PipeDeveloper/AlphaPoint-Coordinate-System-Catalog/" + root["release_tag"] + "/"

    def fetch(ref, base):
        require(ref["url"] == base + ref["path"], "Ruta o URL incorrecta: " + ref["path"])
        return checked(ref, read)

    countries = json.loads((ROOT / "sources/countries.json").read_text())
    expected = {entry["iso2"]: set(entry["codes"]) for entry in countries}
    require(len(root["countries"]) == len(expected) and
            {c["iso2"] for c in root["countries"]} == set(expected), "Cobertura incongruente")
    world = {}
    total = 0
    for entry in root["countries"]:
        iso = entry["iso2"]
        idx = fetch(entry["index"], prefix)
        country = index_header(idx, version)
        systems = country["systems"]
        require(country["country"] == iso and entry["system_count"] == len(systems) == len(expected[iso]) and
                {int(crs["code"]) for crs in systems} == expected[iso], "Sistemas del país incoherentes")
        ops_bytes = fetch(country["operations"], prefix)
        ops = index_header(ops_bytes, version)
        profiles = {p["base_crs"]: p for p in ops["profiles"]}
        operations = {op["id"]: op for op in ops["operations"]}
        require(ops["country"] == iso and ops["reference_input_crs"] == "EPSG:4326", "Operaciones de otro índice")
        members = {entry["index"]["path"]: idx, country["operations"]["path"]: ops_bytes,
                   "NOTICE.txt": (ROOT / "NOTICE.txt").read_bytes()}
        for crs in systems:
            profile = profiles[crs["base_crs"]]
            require(profile["datum_operation_required"] == (crs["base_crs"] != "EPSG:4326"), "Perfil de datum incorrecto")
            for candidate in profile["reviewed_candidates"]:
                op = operations[candidate["id"]]
                pair = [op["source_crs"], op["target_crs"]]
                if candidate["direction"] == "inverse":
                    pair.reverse()
                require(pair == ["EPSG:4326", crs["base_crs"]], "Sentido de operación incorrecto")
            source = country["sources"][crs["source"]]
            require(crs["authority"] == source["authority"] and crs["source_version"] == source["version"]
                    and source == root["sources"][crs["source"]], "Procedencia incoherente")
            ref = crs["prj"]
            path = f"definitions/{crs['authority']}/{crs['code']}.prj"
            require(path == ref["path"] and crs["id"] == f"{crs['authority']}:{crs['code']}", "Ruta de WKT incorrecta")
            # En línea basta un PRJ por país. Todos se verifican en los ZIP.
            blob = fetch(ref, raw) if not public or crs is systems[0] or crs["code"] == "20049" else checked(ref, local)
            require(blob == (ROOT / path).read_bytes() and blob.startswith(b"PROJCRS["), "WKT distinto del versionado")
            members[path] = blob
        require(archive_files(fetch(entry["package"], prefix)) == members, f"Contenido incorrecto en {iso}.zip")
        world.update(members)
        total += len(systems)
    require(archive_files(fetch(root["world"], prefix)) == world, "Contenido mundial incorrecto")
    require({x.relative_to(ROOT).as_posix() for x in (ROOT / "definitions").rglob("*.prj")}
            == {path for path in world if path.endswith(".prj")}, "Definiciones huérfanas")
    if "CL" in expected and 20049 in expected["CL"]:
        result = list(search(root, local, country="Chile", code="epsg:20049", name="SIRGAS Chile 2021", utm="19S"))
        require(len(result) == 1 and result[0][1]["code"] == "20049", "Falló la búsqueda combinada")
        require(not list(search(root, local, country="CL", code="20049", utm="18S")), "Filtro de huso incorrecto")
    print(f"{'HTTPS público' if public else 'Local'}: esquema 1, versión {version}, {len(expected)} país(es), {total} fichas verificadas")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dist", type=Path, default=ROOT / "dist")
    parser.add_argument("--public", action="store_true", help="Consultar latest por HTTPS, sin sesión ni token")
    args = parser.parse_args()
    validate(args.dist, args.public)
