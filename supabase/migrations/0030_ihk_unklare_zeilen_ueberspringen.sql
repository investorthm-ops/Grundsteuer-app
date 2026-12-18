-- 0030_ihk_unklare_zeilen_ueberspringen.sql
-- IHK-Importlauf vom 18.12.2026 (Hebesatzmonitor Hessen 2026): 59 Zeilen auf 'skipped' setzen,
-- deren Grundsteuer B nicht durch eine zweite Quelle bestaetigt ist.
-- Abgleich gegen Bund der Steuerzahler Hessen, Grundsteuer B 2026 alphabetisch, Fassung Oktober 2026
-- (15a_Grundsteuer_B_2026_alphabetisch_neu.pdf): 362 Zeilen stimmen ueberein, 53 weichen ab,
-- 6 waren dort nicht eindeutig zuzuordnen. Beispiel: Friedberg IHK 360, BdSt 596.
-- Wirkung: Die Freigabe im Adminbereich uebernimmt danach nur noch die 362 bestaetigten Zeilen.
-- Gemeindedaten (municipalities) werden nicht veraendert.
-- Nur Zeilen, die noch nicht freigegeben sind (status warning/conflict), damit idempotent.

update public.import_rows
set
  status = 'skipped',
  warnings = coalesce(warnings, '[]'::jsonb)
    || '["Nicht freigegeben: Grundsteuer B weicht von BdSt Hessen (Okt. 2026) ab oder ist dort nicht zuzuordnen. Vor Uebernahme Satzung der Gemeinde pruefen."]'::jsonb
where status in ('warning', 'conflict')
  and import_run_id = (
    select id from public.import_runs
    where source_name = 'IHK Gießen-Friedberg, Hebesätze 2026'
      and created_at >= '2026-12-18 19:59:00+00'
      and created_at <  '2026-12-18 20:00:00+00'
  )
  and name in (
    'Bad Soden am Taunus',
    'Birstein',
    'Butzbach',
    'Büttelborn',
    'Cornberg',
    'Cölbe',
    'Driedorf',
    'Ebsdorfergrund',
    'Eichenzell',
    'Erbach',
    'Eschwege',
    'Fischbachtal',
    'Florstadt',
    'Friedberg (Hessen)',
    'Fränkisch-Crumbach',
    'Fuldatal',
    'Glashütten',
    'Großalmerode',
    'Großkrotzenburg',
    'Haina (Kloster)',
    'Hainburg',
    'Hessisch Lichtenau',
    'Heuchelheim a. d. Lahn',
    'Hofgeismar',
    'Hosenfeld',
    'Hungen',
    'Jesberg',
    'Lahntal',
    'Langen (Hessen)',
    'Lautertal (Vogelsberg)',
    'Lindenfels',
    'Maintal',
    'Meinhard',
    'Mörfelden-Walldorf',
    'Nauheim',
    'Neckarsteinach',
    'Nentershausen',
    'Neu-Eichenberg',
    'Neustadt (Hessen)',
    'Nidda',
    'Rauschenberg',
    'Reichelsheim (Odenwald)',
    'Ronneburg',
    'Ronshausen',
    'Runkel',
    'Schauenburg',
    'Stadtallendorf',
    'Tann (Rhön)',
    'Villmar',
    'Waldbrunn (Westerwald)',
    'Waldkappel',
    'Waldsolms',
    'Wanfried',
    'Wehretal',
    'Weißenborn',
    'Wettenberg',
    'Wildeck',
    'Wohratal',
    'Wächtersbach'
  );
