# AlphaPoint-Coordinate-System-Catalog

Catálogo de sistemas de coordenadas proyectados para el firmware ESP32 y la colectora Android de Alpha Point. Cada sistema tiene una definición horizontal individual en WKT2:2019. La versión 0.1.0 cubre un piloto de Chile. El paquete mundial reúne todos los países publicados en cada versión.

**URL de configuración para ambas aplicaciones**

```text
https://github.com/PipeDeveloper/AlphaPoint-Coordinate-System-Catalog/releases/latest/download/catalogo.json
```

El [catalogo.json](catalogo.json) del repositorio es un ejemplo completo generado con datos reales. La URL de configuración sigue la última publicación estable. Los recursos que figuran en el índice apuntan a su etiqueta específica. El desarrollo en `main` puede ir por delante de la publicación.

## Cobertura de Chile

| Marco | Husos UTM sur | Códigos EPSG por huso, en el orden indicado |
| --- | --- | --- |
| WGS 84 | 12, 18, 19 | 32712, 32718, 32719 |
| PSAD56 | 18, 19 | 24878, 24879 |
| SIRGAS-Chile 2002 | 18, 19 | 5362, 5361 |
| SIRGAS-Chile 2016 | 18, 19 | 9154, 9155 |
| SIRGAS-Chile 2021 | 12, 18, 19 | 20042, 20048, 20049 |
| SIRGAS-Chile 2025 | 12, 18, 19 | 11474, 11475, 11476 |

Ejemplo individual para Chile continental: [SIRGAS-Chile 2021 / UTM zone 19S](definitions/EPSG/20049.prj). La categoría de país indica dónde buscar. El área EPSG y `bbox_wsen` delimitan el uso geográfico de cada definición. Para WGS 84, esa extensión puede abarcar otros países.

## Contrato para firmware y Android

1. Hacer GET a la URL de configuración por HTTPS con seguimiento de redirecciones. El punto de confianza inicial es la URL HTTPS configurada. GitHub puede redirigir a un servidor de archivos con una URL temporal. Conservar la URL estable en la configuración.
2. Aceptar `schema_version: 1`. Comparar `catalog_version` como tres enteros (mayor, menor y parche). Si una descarga falla o aparece un esquema desconocido, conservar la versión local. `release_tag` identifica la publicación exacta y `sources` identifica las versiones de los datos geodésicos.
3. Buscar el país por `countries[].iso2` (ISO 3166-1 alfa-2) o `name`. Descargar su `index.url` y verificarlo antes de leerlo. Los índices secundarios deben coincidir en `schema_version`, `catalog_version` y país. Para buscar sin país, recorrer los índices nacionales por separado y deduplicar por `id`.
4. En `systems[]`, filtrar por palabras de `name` sin distinguir mayúsculas ni tildes, por `id` completo o `code` exacto (cadena), o por `utm_zone` (entero 1–60) y `hemisphere` (`N` o `S`). Ambos campos UTM pueden ser nulos en otras proyecciones. Se pueden combinar filtros.
5. Descargar un sistema con `systems[].prj.url`, el país con `countries[].package.url` o toda la publicación con `world.url`. Todos esos descriptores y los de los índices secundarios tienen `url`, `path`, `bytes` y `sha256`. `path` es la ruta relativa local. `sha256` se expresa con 64 caracteres hexadecimales en minúsculas y se calcula sobre los bytes exactos del archivo, incluidos sus saltos de línea. Para un ZIP se verifica el archivo completo antes de extraerlo.
6. Escribir en un archivo temporal y calcular SHA-256 por bloques. Verificar el tamaño efectivo y el hash antes de activar la copia. La validación de identidad del servidor corresponde a HTTPS. El SHA-256 detecta descargas alteradas respecto del índice. El ESP32 puede conservar hasta 20 sistemas elegidos para uso sin conexión. El índice de países permite consultar el piloto sin usar SD ni guardar un ZIP en flash.

Cada ZIP contiene su índice de país, sus operaciones, las rutas `definitions/EPSG/*.prj` y `NOTICE.txt`. El mundial agrupa esa estructura y deduplica los archivos comunes. Se utiliza ZIP STORE para facilitar la lectura por bloques. El manifiesto raíz se distribuye por separado para que pueda incluir el hash del ZIP mundial. Con un solo país, los dos ZIP son idénticos.

## Transformaciones y grillas

El WKT describe el sistema proyectado, su sistema geográfico base, elipsoide, proyección, ejes y unidad. La ficha `operations` de cada país apunta al archivo de operaciones. `profiles[]` relaciona `systems[].base_crs` con el sistema de entrada de referencia EPSG:4326. Un cliente con otro marco debe seleccionar una operación para su propio par de sistemas. La versión del catálogo y la época de las coordenadas son datos independientes.

- `datum_operation_required` se refiere a la diferencia entre el marco de entrada indicado y el sistema geográfico base del destino. La conversión cartográfica a UTM se aplica también cuando este indicador es falso.
- `reviewed_candidates` enumera candidatos revisados para ese par en el país. Una lista vacía con operación requerida deja la selección pendiente. La aplicación debe pedir una operación válida para el área, la época y la precisión del trabajo antes de transformar.
- `operations[]` registra identificador de autoridad, origen, destino, método, extensión y precisión EPSG en metros. `direction: inverse` indica que el candidato se usa en sentido inverso al descrito por EPSG. `grids` pertenece a la operación concreta. Una lista vacía significa que esa operación prescinde de grillas. `depends_on_operation` deja el requisito abierto hasta seleccionar una operación.
- Para WGS 84 → PSAD56, los candidatos inversos EPSG:6971, 6972 y 6973 tienen áreas diferentes y precisión publicada de 17 m. Para PSAD56 → SIRGAS-Chile 2021, EPSG:10135, 10136 y 10137 tienen precisión de 5 m. El índice incluye la operación geocéntrica EPSG:11477 entre SIRGAS-Chile 2025 e IGS20 para clientes con los marcos, dimensiones y época requeridos. Consulte el registro de la operación antes de aplicarla.
- El piloto distribuye CRS horizontales 2D. La conversión de altura elipsoidal a ortométrica requiere un modelo vertical gestionado por separado.

## Procedencia y generación

La fuente es el EPSG Geodetic Parameter Dataset **v13.102** de IOGP, distribuido con PROJ 9.9.0. El constructor fija el commit de origen y el exportador. El índice registra la autoridad, el código y la procedencia por sistema. Las referencias de ArcGIS Pro y CSD aportadas sirvieron para contrastar cobertura, nombres y organización. Los parámetros publicados provienen del registro EPSG. Véanse las [condiciones de uso y atribuciones](NOTICE.txt).

Para reproducir en Linux con Python 3.12, CMake, git y sqlite3 disponibles:

```bash
python -m pip install --only-binary=:all: -r requirements.txt
git clone --branch 9.9.0 --depth 1 https://github.com/OSGeo/PROJ.git .build/upstream
bash tools/prepare-source.sh .build/upstream
python tools/build.py
python tools/validate.py
python tools/client.py --local dist --country Chile --name SIRGAS --utm 19S
python tools/client.py --local dist --code EPSG:20049 --save-prj 20049.prj
```

Para consultar la publicación por HTTPS, omitir `--local dist`. Para incorporar países o sistemas, editar `sources/countries.json` y ejecutar `python tools/build.py --sync`. Revisar las definiciones retiradas, actualizar `VERSION` cuando corresponda y validar antes de subir el commit.

## Publicación

Los pushes de trabajo y los pull requests ejecutan validación con permiso de lectura. Para publicar desde un commit de `main`, crear la referencia explícita `publicar/vX.Y.Z` en ese commit, crear la etiqueta `vX.Y.Z` o ejecutar manualmente el workflow desde `main` con la versión exacta. El nombre solicitado debe corresponder a `VERSION`.

Actions reconstruye la base EPSG, exporta y relee cada WKT, compara el índice y los archivos versionados, verifica los ZIP y comprueba la búsqueda. El trabajo de publicación recibe los mismos bytes validados, prepara un borrador con todos los adjuntos y lo publica. Finalmente descarga la URL estable y verifica los paquetes y un WKT de muestra por país sin utilizar un token.
