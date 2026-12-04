CREATE TABLE ovens (
    code text PRIMARY KEY,
    label text NOT NULL,
    cleanup_floor_min integer NOT NULL CHECK (cleanup_floor_min BETWEEN 5 AND 45),
    insulated boolean NOT NULL
);
CREATE TABLE oven_shifts (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    oven_code text NOT NULL REFERENCES ovens,
    shift_code text NOT NULL UNIQUE,
    work_day date NOT NULL,
    start_min integer NOT NULL CHECK (start_min BETWEEN 0 AND 1439),
    end_min integer NOT NULL CHECK (end_min BETWEEN 1 AND 1440 AND end_min > start_min),
    steward text NOT NULL,
    UNIQUE(id,oven_code,work_day)
);
