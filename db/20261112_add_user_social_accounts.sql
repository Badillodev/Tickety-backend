-- Ejecutar una sola vez sobre la base de datos de Tickety.
-- Dialecto: MySQL/MariaDB.

ALTER TABLE users
    ADD COLUMN facebook VARCHAR(255) NULL,
    ADD COLUMN instagram VARCHAR(255) NULL;
