CREATE EXTENSION IF NOT EXISTS pgcrypto;
CREATE EXTENSION IF NOT EXISTS postgis;

CREATE TABLE IF NOT EXISTS users (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    phone VARCHAR(20) NOT NULL UNIQUE,
    full_name VARCHAR(160),
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS categories (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    title VARCHAR(120) NOT NULL,
    slug VARCHAR(140) NOT NULL UNIQUE,
    description TEXT,
    parent_id UUID REFERENCES categories(id),
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    sort_order INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS provider_profiles (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL UNIQUE REFERENCES users(id),
    headline VARCHAR(180),
    bio TEXT,
    is_verified BOOLEAN NOT NULL DEFAULT FALSE,
    is_accepting_orders BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS services (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    provider_id UUID NOT NULL REFERENCES provider_profiles(id),
    category_id UUID NOT NULL REFERENCES categories(id),
    title VARCHAR(180) NOT NULL,
    description TEXT,
    pricing_mode VARCHAR(24) NOT NULL DEFAULT 'quote'
        CHECK (pricing_mode IN ('fixed', 'quote', 'hourly', 'project')),
    base_price_rial BIGINT CHECK (base_price_rial IS NULL OR base_price_rial >= 0),
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS orders (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    customer_id UUID NOT NULL REFERENCES users(id),
    category_id UUID NOT NULL REFERENCES categories(id),
    service_id UUID REFERENCES services(id),
    title VARCHAR(180) NOT NULL,
    description TEXT,
    status VARCHAR(24) NOT NULL DEFAULT 'open'
        CHECK (status IN ('draft', 'open', 'quoted', 'accepted', 'in_progress', 'completed', 'cancelled', 'disputed')),
    scheduled_at TIMESTAMPTZ,
    agreed_price_rial BIGINT CHECK (agreed_price_rial IS NULL OR agreed_price_rial >= 0),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS quotes (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    order_id UUID NOT NULL REFERENCES orders(id) ON DELETE CASCADE,
    provider_id UUID NOT NULL REFERENCES provider_profiles(id),
    price_rial BIGINT NOT NULL CHECK (price_rial >= 0),
    message TEXT,
    estimated_duration_hours INTEGER CHECK (estimated_duration_hours IS NULL OR estimated_duration_hours > 0),
    status VARCHAR(24) NOT NULL DEFAULT 'pending'
        CHECK (status IN ('pending', 'accepted', 'rejected', 'withdrawn', 'expired')),
    valid_until TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (order_id, provider_id)
);

CREATE TABLE IF NOT EXISTS service_locations (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    service_id UUID NOT NULL REFERENCES services(id) ON DELETE CASCADE,
    label VARCHAR(160),
    location GEOGRAPHY(POINT, 4326) NOT NULL,
    radius_meters INTEGER NOT NULL DEFAULT 10000 CHECK (radius_meters > 0)
);

CREATE INDEX IF NOT EXISTS idx_services_provider ON services(provider_id);
CREATE INDEX IF NOT EXISTS idx_services_category ON services(category_id);
CREATE INDEX IF NOT EXISTS idx_service_locations_geo ON service_locations USING GIST(location);
CREATE INDEX IF NOT EXISTS idx_orders_customer_status ON orders(customer_id, status);
CREATE INDEX IF NOT EXISTS idx_orders_category_status ON orders(category_id, status);
CREATE INDEX IF NOT EXISTS idx_quotes_order_status ON quotes(order_id, status);
CREATE INDEX IF NOT EXISTS idx_quotes_provider ON quotes(provider_id);

INSERT INTO categories (title, slug, sort_order)
VALUES
    ('خانه و تعمیرات', 'home-repair', 10),
    ('نظافت و پذیرایی', 'cleaning', 20),
    ('آموزش', 'education', 30),
    ('حمل‌ونقل و اسباب‌کشی', 'moving', 40),
    ('دیجیتال و فناوری', 'digital', 50)
ON CONFLICT (slug) DO NOTHING;
