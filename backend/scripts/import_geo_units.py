"""Import the versioned CC-BY-4.0 province/county reference data into Postgres."""
import json
import os
import uuid
from pathlib import Path

import psycopg

DATA_FILE = Path(__file__).resolve().parents[1] / "data" / "geo" / "iran_admin_divisions_cc_by_4.json"


def main() -> None:
    database_url = os.environ["DATABASE_URL"].replace("postgresql+psycopg://", "postgresql://")
    dataset = json.loads(DATA_FILE.read_text(encoding="utf-8"))
    units = dataset["units"]
    with psycopg.connect(database_url) as conn:
        ids_by_code: dict[str, uuid.UUID] = {}
        for level in ("province", "county"):
            for item in (row for row in units if row["unit_type"] == level):
                parent_id = ids_by_code.get(item["parent_code"])
                if level == "county" and parent_id is None:
                    raise RuntimeError(f"Missing province parent for {item['code']}")
                unit_id = uuid.uuid4()
                conn.execute(
                    """
                    INSERT INTO geo_units
                      (id, parent_id, unit_type, name, name_en, normalized_name, code,
                       source, source_license, centroid_latitude, centroid_longitude,
                       is_active, sort_order)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, TRUE, 0)
                    ON CONFLICT (code) DO UPDATE SET
                      parent_id = EXCLUDED.parent_id,
                      unit_type = EXCLUDED.unit_type,
                      name = EXCLUDED.name,
                      name_en = EXCLUDED.name_en,
                      normalized_name = EXCLUDED.normalized_name,
                      source = EXCLUDED.source,
                      source_license = EXCLUDED.source_license,
                      centroid_latitude = EXCLUDED.centroid_latitude,
                      centroid_longitude = EXCLUDED.centroid_longitude
                    """,
                    (unit_id, parent_id, level, item["name"], item["english_name"],
                     item["normalized_name"], item["code"], dataset["source"],
                     dataset["license"], item["latitude"], item["longitude"]),
                )
                actual_id = conn.execute(
                    "SELECT id FROM geo_units WHERE code = %s", (item["code"],)
                ).fetchone()[0]
                ids_by_code[item["code"]] = actual_id
        conn.commit()
    print(f"Imported/updated {len(units)} Iranian province and county records.")
    print("Source: Open Admin Data; licence: CC-BY-4.0; attribution is in the dataset file.")


if __name__ == "__main__":
    main()
