CREATE TABLE credit_recharge_orders (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    out_trade_no TEXT NOT NULL UNIQUE,
    amount_cents INTEGER NOT NULL CHECK (amount_cents > 0),
    credits INTEGER NOT NULL CHECK (credits > 0),
    credits_per_yuan INTEGER NOT NULL CHECK (credits_per_yuan > 0),
    status TEXT NOT NULL CHECK (status IN ('pending', 'paid', 'closed')),
    provider TEXT NOT NULL DEFAULT 'alipay' CHECK (provider = 'alipay'),
    payment_url TEXT NOT NULL,
    provider_trade_no TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    paid_at TEXT
);

CREATE INDEX idx_credit_recharge_orders_user ON credit_recharge_orders(user_id, created_at DESC);
