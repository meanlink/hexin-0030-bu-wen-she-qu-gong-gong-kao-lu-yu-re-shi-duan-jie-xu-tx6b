CREATE TABLE calibration_cycles (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    run_code text NOT NULL UNIQUE,
    oven_code text NOT NULL REFERENCES ovens,
    observed_day date NOT NULL,
    ambient_c integer NOT NULL CHECK (ambient_c BETWEEN -5 AND 45),
    residual_c integer NOT NULL CHECK (residual_c BETWEEN 20 AND 250 AND residual_c >= ambient_c),
    target_c integer NOT NULL CHECK (target_c BETWEEN 100 AND 260),
    load_trays integer NOT NULL CHECK (load_trays BETWEEN 1 AND 10),
    waiting_min integer NOT NULL CHECK (waiting_min BETWEEN 0 AND 180),
    preheat_min integer NOT NULL CHECK (preheat_min BETWEEN 1 AND 90)
);
CREATE INDEX calibration_by_oven_time ON calibration_cycles(oven_code,observed_day,id);
