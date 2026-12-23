-- Ejecutar una sola vez sobre la base de datos de Tickety.
-- Dialecto: MySQL/MariaDB.

ALTER TABLE orders
    ADD COLUMN stripe_payment_intent_id VARCHAR(255) NULL UNIQUE AFTER payment_method,
    ADD COLUMN stripe_payment_status VARCHAR(50) NULL AFTER stripe_payment_intent_id;
