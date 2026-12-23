-- Opcional: ejecutar solo para deshacer la migración anterior.
-- Dialecto: MySQL/MariaDB.

ALTER TABLE events
    DROP COLUMN description,
    DROP COLUMN end_date;
