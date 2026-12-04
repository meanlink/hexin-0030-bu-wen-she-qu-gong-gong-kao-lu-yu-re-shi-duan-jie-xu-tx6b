CREATE TABLE bake_bookings (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    reference text NOT NULL UNIQUE,
    oven_code text NOT NULL REFERENCES ovens,
    shift_id bigint NOT NULL,
    work_day date NOT NULL,
    start_min integer NOT NULL CHECK (start_min BETWEEN 0 AND 1439),
    end_min integer NOT NULL CHECK (end_min BETWEEN 1 AND 1440 AND end_min > start_min),
    target_c integer NOT NULL CHECK (target_c BETWEEN 100 AND 260),
    load_trays integer NOT NULL CHECK (load_trays BETWEEN 1 AND 10),
    cleanup_min integer NOT NULL CHECK (cleanup_min BETWEEN 5 AND 45),
    recipe text NOT NULL,
    state text NOT NULL DEFAULT 'reserved' CHECK (state IN ('reserved','completed','cancelled')),
    created_by bigint NOT NULL REFERENCES users,
    FOREIGN KEY (shift_id,oven_code,work_day) REFERENCES oven_shifts(id,oven_code,work_day),
    UNIQUE (id,oven_code,work_day)
);
CREATE INDEX bakes_by_oven_schedule ON bake_bookings(oven_code,work_day,start_min) WHERE state <> 'cancelled';

CREATE TABLE oven_readings (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    bake_id bigint NOT NULL REFERENCES bake_bookings,
    observed_min integer NOT NULL CHECK (observed_min BETWEEN 0 AND 1439),
    residual_c integer NOT NULL CHECK (residual_c BETWEEN 20 AND 250),
    ambient_c integer NOT NULL CHECK (ambient_c BETWEEN -5 AND 45 AND ambient_c <= residual_c),
    recorded_by bigint NOT NULL REFERENCES users,
    UNIQUE(bake_id,observed_min),
    UNIQUE(id,bake_id)
);
