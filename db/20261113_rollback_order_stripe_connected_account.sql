-- Opcional: ejecutar solo para deshacer la migración anterior.
-- Dialecto: MySQL/MariaDB.

ALTER TABLE orders
    DROP COLUMN stripe_connected_account_id;
