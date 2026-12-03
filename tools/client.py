"""Cliente de referencia. Consulta el catálogo y comprueba los bytes antes de guardarlos."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import tempfile
import unicodedata
from urllib.request import urlopen

STABLE = "https://github.com/PipeDeveloper/AlphaPoint-Coordinate-System-Catalog/releases/latest/download/catalogo.json"


def normalized(value):
    decomposed = unicodedata.normalize("NFKD", value.casefold())
    return " ".join(re.findall(r"[a-z0-9]+", "".join(c for c in decomposed if not unicodedata.combining(c))))


def checked(ref, read):
    data = read(ref["url"], ref["path"])
    if len(data) != ref["bytes"] or hashlib.sha256(data).hexdigest() != ref["sha256"]:
        raise ValueError(f"Descarga incompleta o alterada: {ref['path']}")
    return data


def online(url, _path):
    with urlopen(url, timeout=45) as response:
        return response.read()


def index_header(data, version=None):
    node = json.loads(data)
    if node["schema_version"] != 1 or (version and node["catalog_version"] != version):
        raise ValueError("Versión de esquema o catálogo incompatible")
    return node


def search(root, read, country="", name="", code="", utm=""):
    zone = re.fullmatch(r"([1-9]|[1-5][0-9]|60)([NS])?", utm.upper()) if utm else None
    if utm and not zone:
        raise ValueError("Se esperaba un huso entre 1 y 60 con hemisferio opcional, por ejemplo 19S")
    for entry in root["countries"]:
        if country and normalized(country) not in (normalized(entry["iso2"]), normalized(entry["name"])):
            continue
        idx = index_header(checked(entry["index"], read), root["catalog_version"])
        for crs in idx["systems"]:
            if code and code.upper().strip() not in (crs["code"], crs["id"]):
                continue
            if name and not all(word in normalized(crs["name"]) for word in normalized(name).split()):
                continue
            if zone and (crs["utm_zone"] != int(zone[1]) or (zone[2] and crs["hemisphere"] != zone[2])):
                continue
            yield entry["iso2"], crs


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--local", type=Path, help="Usar un directorio dist ya generado")
    p.add_argument("--country", default="")
    p.add_argument("--name", default="")
    p.add_argument("--code", default="")
    p.add_argument("--utm", default="")
    p.add_argument("--save-prj", type=Path, help="Guardar un resultado único")
    args = p.parse_args()
    read = (lambda url, path: (args.local / path).read_bytes()) if args.local else online
    root = index_header(read(STABLE, "catalogo.json"))
    matches = list(search(root, read, args.country, args.name, args.code, args.utm))
    for country, crs in matches:
        print(country, crs["id"], crs["name"], sep=" | ")
    if args.save_prj:
        if len({crs["id"] for _, crs in matches}) != 1:
            p.error("--save-prj requiere un único sistema")
        data = checked(matches[0][1]["prj"], read)
        with tempfile.NamedTemporaryFile(dir=args.save_prj.parent, delete=False) as tmp:
            tmp.write(data)
        try:
            os.replace(tmp.name, args.save_prj)
        finally:
            Path(tmp.name).unlink(missing_ok=True)


if __name__ == "__main__":
    main()
