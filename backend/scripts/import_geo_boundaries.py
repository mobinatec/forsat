"""Import polygon boundaries from a licensed GeoJSON source into PostGIS.

Required environment: DATABASE_URL, GEOJSON_PATH, GEO_SOURCE, GEO_LICENSE.
Optional: GEO_CODE_FIELD (default: pcode), GEO_CODE_MAP_PATH (JSON source-code -> geo_units.code).
"""
import json
import os
from pathlib import Path

import psycopg


def main() -> None:
    database_url = os.environ["DATABASE_URL"].replace("postgresql+psycopg://", "postgresql://")
    geojson = json.loads(Path(os.environ["GEOJSON_PATH"]).read_text(encoding="utf-8"))
    source = os.environ["GEO_SOURCE"]
    license_name = os.environ["GEO_LICENSE"]
    code_field = os.environ.get("GEO_CODE_FIELD", "pcode")
    mapping_path = os.environ.get("GEO_CODE_MAP_PATH")
    code_map = json.loads(Path(mapping_path).read_text(encoding="utf-8")) if mapping_path else {}
    features = geojson.get("features", [])
    imported = 0
    missing = []
    with psycopg.connect(database_url) as conn:
        for feature in features:
            properties = feature.get("properties") or {}
            geometry = feature.get("geometry")
            source_code = properties.get(code_field)
            code = code_map.get(str(source_code), str(source_code) if source_code is not None else None)
            if not code or not geometry:
                missing.append(source_code)
                continue
            unit = conn.execute("SELECT id FROM geo_units WHERE code = %s", (code,)).fetchone()
            if unit is None:
                missing.append(code)
                continue
            conn.execute(
                """
                INSERT INTO geo_unit_boundaries (geo_unit_id, boundary, source, source_license)
                VALUES (
                  %s,
                  ST_Multi(ST_CollectionExtract(
                    ST_MakeValid(ST_SetSRID(ST_GeomFromGeoJSON(%s), 4326)), 3
                  ))::geometry(MULTIPOLYGON, 4326),
                  %s, %s
                )
                ON CONFLICT (geo_unit_id) DO UPDATE SET
                  boundary = EXCLUDED.boundary,
                  source = EXCLUDED.source,
                  source_license = EXCLUDED.source_license,
                  updated_at = now()
                """,
                (unit[0], json.dumps(geometry, ensure_ascii=False), source, license_name),
            )
            imported += 1
        conn.commit()
    print(f"Imported/updated {imported} polygon boundaries from {source} ({license_name}).")
    if missing:
        print(f"Skipped {len(missing)} features without a matching geo unit code; first values: {missing[:20]}")


if __name__ == "__main__":
    main()
