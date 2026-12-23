-- Ejecutar una sola vez sobre la base de datos de Tickety.
-- Dialecto: MySQL/MariaDB.

ALTER TABLE orders
    ADD COLUMN stripe_connected_account_id VARCHAR(255) NULL
    AFTER stripe_payment_status;
