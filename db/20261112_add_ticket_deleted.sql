-- Ejecutar una sola vez sobre la base de datos de Tickety.
-- Dialecto: MySQL/MariaDB.

ALTER TABLE tickets
    ADD COLUMN deleted TINYINT(1) NOT NULL DEFAULT 0 AFTER status;

-- Los tickets existentes siguen siendo visibles.
UPDATE tickets
SET deleted = 0
WHERE deleted IS NULL;
