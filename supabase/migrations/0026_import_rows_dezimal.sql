-- 0026_import_rows_dezimal.sql
-- Staging-Tabelle import_rows auf Dezimal umstellen.
-- Grund: Migration 0018 hat nur municipalities auf double precision umgestellt.
-- import_rows (Staging der Scraper/Importe) blieb auf integer. Dadurch lehnt die DB
-- jeden Scraper-Lauf ab: invalid input syntax for type integer: "0.0"
-- (Python liefert Hebesaetze als Dezimalzahl, z. B. 490.0 oder 854.69).
-- Gleiche Typwahl wie in 0018 (double precision, nicht numeric).
-- Die bestehenden CHECK-Bereiche (0..2000 bzw. 0..3000) bleiben unveraendert.

alter table public.import_rows
  alter column hebesatz_a             type double precision using hebesatz_a::double precision,
  alter column hebesatz_b             type double precision using hebesatz_b::double precision,
  alter column hebesatz_gewerbe       type double precision using hebesatz_gewerbe::double precision,
  alter column hebesatz_b_wohnen      type double precision using hebesatz_b_wohnen::double precision,
  alter column hebesatz_b_nichtwohnen type double precision using hebesatz_b_nichtwohnen::double precision,
  alter column vorjahr_b              type double precision using vorjahr_b::double precision,
  alter column delta_b                type double precision using delta_b::double precision;
