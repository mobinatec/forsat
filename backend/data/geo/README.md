# Iran administrative geography reference data

The bundled seed file contains **31 provinces and 429 counties** (460 records total), with Persian and English names, source identifiers, parent links and approximate centroids.

Source: [Open Admin Data – Iran](https://github.com/open-admin-data/iran-administrative-divisions)  
Licence: **CC-BY-4.0**. Attribution: “Data from Open Admin Data (https://openadmindata.org/ir/), licensed CC-BY-4.0.”  
Retrieved: 2026-12-11. The source project reports its data update as 2026-09-08.

Import after applying Alembic migrations:

```bash
cd backend
DATABASE_URL='postgresql+psycopg://...' python scripts/import_geo_units.py
```

## Coverage and limitations

This seed is **not** a complete gazetteer of every district, city, village, Tehran municipal region or neighborhood. It must not be presented as complete. The database schema supports those additional unit types and polygon boundaries, but those records require a separately sourced and licensed dataset and validation against current official Iranian administrative records.

Do not infer a city, village or neighborhood from a county centroid. Do not treat centroids as precise service addresses. Customer addresses and GPS coordinates are separate data, and provider live location is retained only with explicit consent and a 15-minute expiry.
