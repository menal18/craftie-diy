CREATE TABLE IF NOT EXISTS custom_order_status_history (
    id INT NOT NULL AUTO_INCREMENT,
    custom_order_id INT NOT NULL,
    previous_status VARCHAR(30) NULL,
    new_status VARCHAR(30) NOT NULL,
    updated_by_admin_id INT NULL,
    updated_by_user_id INT NULL,
    admin_note TEXT NULL,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    KEY ix_custom_order_status_history_order_created
        (custom_order_id, created_at),
    CONSTRAINT fk_custom_order_status_history_order
        FOREIGN KEY (custom_order_id)
        REFERENCES custom_orders(id)
        ON DELETE CASCADE,
    CONSTRAINT fk_custom_order_status_history_admin
        FOREIGN KEY (updated_by_admin_id)
        REFERENCES users(id)
        ON DELETE SET NULL,
    CONSTRAINT fk_custom_order_status_history_user
        FOREIGN KEY (updated_by_user_id)
        REFERENCES users(id)
        ON DELETE SET NULL
) ENGINE=InnoDB;

INSERT INTO custom_order_status_history (
    custom_order_id,
    previous_status,
    new_status,
    updated_by_admin_id,
    updated_by_user_id,
    admin_note,
    created_at
)
SELECT
    custom_orders.id,
    NULL,
    custom_orders.status,
    NULL,
    NULL,
    NULL,
    COALESCE(custom_orders.updated_at, custom_orders.created_at, CURRENT_TIMESTAMP)
FROM custom_orders
WHERE NOT EXISTS (
    SELECT 1
    FROM custom_order_status_history
    WHERE custom_order_status_history.custom_order_id = custom_orders.id
);
