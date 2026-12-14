-- BrickWise database schema.
--
-- Safe to run more than once: it only creates what is missing and never
-- drops, truncates or rewrites existing tables or rows.
-- Apply it with:  flask --app run init-db

CREATE TABLE IF NOT EXISTS shortlist_items (
    id           BIGSERIAL PRIMARY KEY,
    -- Random anonymous visitor ID from the signed session cookie (no account, no personal data).
    visitor_id   UUID        NOT NULL,
    -- Listing ID from data/properties.json, e.g. 'P023'. The app checks it exists before saving;
    -- the JSON is not in the database, so there is no foreign key.
    property_id  TEXT        NOT NULL CHECK (char_length(property_id) BETWEEN 1 AND 32),
    notes        TEXT        NOT NULL DEFAULT '' CHECK (char_length(notes) <= 2000),
    created_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
    -- One row per visitor and listing: saving twice cannot create a duplicate.
    CONSTRAINT shortlist_items_visitor_property_key UNIQUE (visitor_id, property_id)
);
-- The unique constraint's index starts with visitor_id, so "all rows for one visitor" is fast
-- without a separate index.
