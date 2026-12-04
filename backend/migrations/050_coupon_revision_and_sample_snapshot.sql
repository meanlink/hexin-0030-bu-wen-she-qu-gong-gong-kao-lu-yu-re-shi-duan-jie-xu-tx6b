-- 校准券更正/撤销与交班估时样本快照、重算世代守护。
-- 1) 校准券保留撤销状态：撤销后不再进入选样，但记录与签字快照仍可核对。
ALTER TABLE calibration_cycles
    ADD COLUMN status text NOT NULL DEFAULT 'active'
        CHECK (status IN ('active', 'revoked')),
    ADD COLUMN updated_at timestamptz,
    ADD COLUMN corrected_by bigint REFERENCES users(id),
    ADD COLUMN revoked_at timestamptz,
    ADD COLUMN revoked_by bigint REFERENCES users(id);

ALTER TABLE calibration_cycles
    ADD CONSTRAINT calibration_revoke_audit CHECK (
        (status = 'revoked') = (revoked_at IS NOT NULL AND revoked_by IS NOT NULL)
    );

CREATE INDEX calibration_active_by_oven_time
    ON calibration_cycles(oven_code, observed_day DESC, id DESC)
    WHERE status = 'active';

-- 2) 交班单记录最近一次选样的指纹与逐券快照；签字时冻结一份永不被重算覆盖的快照。
ALTER TABLE shift_handoffs
    ADD COLUMN sample_digest text,
    ADD COLUMN sample_snapshot jsonb,
    ADD COLUMN sample_count integer CHECK (sample_count IS NULL OR sample_count BETWEEN 0 AND 300),
    ADD COLUMN signed_sample_digest text,
    ADD COLUMN signed_sample_snapshot jsonb,
    ADD COLUMN estimate_generation bigint NOT NULL DEFAULT 1 CHECK (estimate_generation >= 1),
    ADD COLUMN recompute_count integer NOT NULL DEFAULT 0 CHECK (recompute_count >= 0),
    ADD COLUMN last_recompute_at timestamptz;

-- 历史已签单尽量补齐签字快照（全新评测库中不会有旧数据）。
UPDATE shift_handoffs
SET signed_sample_digest = COALESCE(signed_sample_digest, sample_digest, model_digest),
    signed_sample_snapshot = COALESCE(signed_sample_snapshot, sample_snapshot)
WHERE state = 'signed' AND signed_sample_snapshot IS NULL;
