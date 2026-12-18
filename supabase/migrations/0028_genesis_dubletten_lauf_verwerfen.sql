-- 0028_genesis_dubletten_lauf_verwerfen.sql
-- Verwirft den GENESIS-Hessen-Lauf vom 18.12.2026 (26 Zeilen, alle action='create').
-- Grund: Die Zeilen wuerden die in 0025 geloeschten Namenszusatz-Dubletten
-- (z. B. "Marburg, Universitaetsstadt" neben "Marburg") wieder anlegen.
-- Entstanden vor dem Matching-Fix aus PR #59.
-- Wirkung identisch zum Knopf "Verwerfen" in /admin/importe (POST /api/imports/[id]/discard).
-- Nur noch nicht freigegebene Laeufe (status='validated'), damit idempotent.

update public.import_runs
set status = 'discarded'
where source_name = 'Regionalstatistik GENESIS Hessen 2024'
  and status = 'validated'
  and created_at >= '2026-12-18 20:00:00+00'
  and created_at <  '2026-12-18 20:02:00+00';
