-- Ejecutar una sola vez sobre la base de datos de Tickety.
-- Dialecto: MySQL/MariaDB.

ALTER TABLE events
    ADD COLUMN end_date DATETIME NULL AFTER event_date,
    ADD COLUMN description LONGTEXT NULL AFTER end_date;

-- Los eventos existentes terminan en la misma fecha/hora que su inicio.
UPDATE events
SET end_date = event_date
WHERE end_date IS NULL;
